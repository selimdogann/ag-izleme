"""Cihazları düzenli yoklar, durumlarını ve kesintileri tutar."""

import sqlite3
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from typing import NamedTuple, Optional

from .cihazlar import Cihaz, ip_mi
from .config import VARSAYILAN
from .gunluk import log
from .ping import ping_at

CALISIYOR, CALISMIYOR, BEKLENIYOR = "calisiyor", "calismiyor", "bekleniyor"


class Olay(NamedTuple):
    """Kullanıcıya bildirilecek olay. bitti boşsa arıza, doluysa düzelme."""

    cihaz: Cihaz
    basladi: float
    bitti: Optional[float] = None


def gorunen_ad(cihaz):
    return f"{cihaz.bina}, {cihaz.ad}" if cihaz.ad else cihaz.bina


class KesintiKaydi:
    """Kesintileri SQLite dosyasında saklar; program kapansa da silinmez."""

    def __init__(self, yol):
        self.db = sqlite3.connect(str(yol), check_same_thread=False)
        self.db.execute(
            "CREATE TABLE IF NOT EXISTS kesintiler ("
            "id INTEGER PRIMARY KEY, ip TEXT NOT NULL, bina TEXT, cihaz TEXT,"
            "basladi REAL NOT NULL, bitti REAL)"
        )
        self.db.execute("CREATE INDEX IF NOT EXISTS ip_sirasi ON kesintiler (ip, id)")
        self.db.commit()

    def son(self, ip):
        """Son kesintiyi (basladi, bitti) olarak verir; sürüyorsa bitti None'dır."""
        return self.db.execute(
            "SELECT basladi, bitti FROM kesintiler WHERE ip = ? ORDER BY id DESC LIMIT 1", (ip,)
        ).fetchone()

    def baslat(self, cihaz, zaman):
        with self.db:
            self.db.execute(
                "INSERT INTO kesintiler (ip, bina, cihaz, basladi) VALUES (?, ?, ?, ?)",
                (cihaz.ip, cihaz.bina, cihaz.ad, zaman),
            )

    def bitir(self, ip, zaman):
        with self.db:
            self.db.execute(
                "UPDATE kesintiler SET bitti = ? WHERE ip = ? AND bitti IS NULL", (zaman, ip)
            )

    def hepsi(self):
        """Rapor için bütün kesintiler, yeniden eskiye."""
        return self.db.execute(
            "SELECT bina, cihaz, ip, basladi, bitti FROM kesintiler ORDER BY basladi DESC"
        ).fetchall()

    def kapat(self):
        self.db.close()


class CihazDurumu:
    def __init__(self, son_kesinti):
        self.durum = BEKLENIYOR
        self.sure_ms = None
        self.cevapsiz = 0
        self.ilk_cevapsiz = None
        self.son_kesinti = son_kesinti
        self.bildirildi = False


class Izleyici:
    def __init__(self, kayit, ping=ping_at, saat=time.time, bildir=lambda olay: None):
        self.kayit = kayit
        self.ping = ping
        self.saat = saat
        self.bildir = bildir
        self.ayar = dict(VARSAYILAN)
        self.cihazlar, self.durumlar = [], {}
        self.uyari = self.yeni_config = None
        self.config_var = False
        self.ping_hatasi = self.son_tur = None
        self.kilit = threading.Lock()  # Web sunucusu yarım güncellenmiş veri okumasın
        self.dur, self.uyan = threading.Event(), threading.Event()

    # --- Ayarlar ---

    def config_ver(self, config):
        """Yeni ayarları bırakır; izleme bir sonraki turu beklemeden bunlarla başlar."""
        with self.kilit:
            self.yeni_config = config
        self.uyan.set()

    def config_uygula(self):
        with self.kilit:
            config, self.yeni_config = self.yeni_config, None
            if config is None:
                return
            cihazlar = [c for c in config.cihazlar if c.izle and ip_mi(c.ip)]
            eski = self.durumlar
            self.durumlar = {c.ip: eski.get(c.ip) or CihazDurumu(self.kayit.son(c.ip)) for c in cihazlar}
            self.cihazlar, self.ayar = cihazlar, config.ayar
            self.config_var = True
            self.uyari = "Ayar dosyasında hata var, eksik cihaz olabilir. Bilgi İşlem'e haber verin." if config.uyarilar else None

    def durdur(self):
        self.dur.set()
        self.uyan.set()

    # --- Yoklama ---

    def isle(self, cihaz, sonuc, simdi):
        """Bir ping sonucunu cihazın durumuna yansıtır."""
        d = self.durumlar[cihaz.ip]
        suren = d.son_kesinti is not None and d.son_kesinti[1] is None
        if sonuc.cevap_var:
            d.durum, d.sure_ms, d.cevapsiz, d.ilk_cevapsiz = CALISIYOR, sonuc.sure_ms, 0, None
            if suren:
                self.kayit.bitir(cihaz.ip, simdi)
                d.son_kesinti = (d.son_kesinti[0], simdi)
                log.info("%s (%s) yeniden çalışıyor.", gorunen_ad(cihaz), cihaz.ip)
                if d.bildirildi:
                    self.bildir(Olay(cihaz, *d.son_kesinti))
            d.bildirildi = False
            return
        d.cevapsiz += 1
        d.sure_ms = None
        if d.ilk_cevapsiz is None:
            d.ilk_cevapsiz = simdi
        if d.cevapsiz < self.ayar["cevapsiz"]:
            log.info("%s (%s) %s. ping'e cevap vermedi.", gorunen_ad(cihaz), cihaz.ip, d.cevapsiz)
        elif d.durum != CALISMIYOR:
            d.durum = CALISMIYOR
            log.info("%s (%s) çalışmıyor.", gorunen_ad(cihaz), cihaz.ip)
            if not suren:
                self.kayit.baslat(cihaz, d.ilk_cevapsiz)
                d.son_kesinti = (d.ilk_cevapsiz, None)
        if (d.durum == CALISMIYOR and not d.bildirildi
                and simdi - d.son_kesinti[0] >= self.ayar["esik_dk"] * 60):
            d.bildirildi = True
            self.bildir(Olay(cihaz, d.son_kesinti[0]))

    def tur(self, havuz):
        """Bütün cihazlara aynı anda bir kez ping atar."""
        self.config_uygula()
        # Aynı IP iki satırda yazılmışsa tek ping atılır, sonucu iki satır da gösterir.
        izlenen = {c.ip: c for c in self.cihazlar}.values()
        isler = [(c, havuz.submit(self.ping, c.ip)) for c in izlenen]
        ping_hatasi = None
        for cihaz, gorev in isler:
            try:
                sonuc = gorev.result()
            except OSError as hata:
                # Ping programı çalışmadı: bu, cihazın kapalı olduğunu göstermez.
                ping_hatasi = f"Ping çalıştırılamadı: {hata.strerror}. Durumlar güncel değil."
                continue
            with self.kilit:
                self.isle(cihaz, sonuc, self.saat())
        with self.kilit:
            self.ping_hatasi = ping_hatasi
            if ping_hatasi is None:
                self.son_tur = self.saat()

    def surekli_calis(self):
        with ThreadPoolExecutor(max_workers=32) as havuz:
            while True:
                self.uyan.clear()
                if self.dur.is_set():
                    return
                basla = time.monotonic()
                try:
                    self.tur(havuz)
                except Exception:
                    # Tek bir turun hatası izlemeyi durdurmasın; sayfa verinin eskidiğini gösterir.
                    log.exception("Ping turu tamamlanamadı.")
                self.uyan.wait(max(1, self.ayar["aralik"] - (time.monotonic() - basla)))

    # --- Web sayfasına verilen özet ---

    def ozet(self):
        with self.kilit:
            binalar = {}
            for c in self.cihazlar:
                d = self.durumlar[c.ip]
                binalar.setdefault(c.bina, []).append({
                    "ad": c.ad, "ip": c.ip, "durum": d.durum, "sure_ms": d.sure_ms, "son_kesinti": d.son_kesinti,
                })
            return {
                "simdi": self.saat(),
                "son_tur": self.son_tur,
                "aralik": self.ayar["aralik"],
                "config_var": self.config_var,
                "uyarilar": [u for u in (self.uyari, self.ping_hatasi) if u],
                "binalar": [{"ad": ad, "cihazlar": liste} for ad, liste in binalar.items()],
            }
