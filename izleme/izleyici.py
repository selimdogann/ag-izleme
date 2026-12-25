"""Cihazları düzenli yoklar, durumlarını ve kesintileri tutar."""

import sqlite3
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from typing import NamedTuple, Optional

from .cihazlar import Cihaz, coz
from .gunluk import log
from .ping import ping_at

CALISIYOR, CALISMIYOR, BEKLENIYOR, IP_YOK = "calisiyor", "calismiyor", "bekleniyor", "ip_yok"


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
        self.yol = str(yol)
        self.db = sqlite3.connect(self.yol, check_same_thread=False)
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
        """Rapor için bütün kesintiler, yeniden eskiye. İzlemeyi bekletmesin diye ayrı bağlantı açar."""
        db = sqlite3.connect(self.yol)
        try:
            return db.execute(
                "SELECT bina, cihaz, ip, basladi, bitti FROM kesintiler ORDER BY basladi DESC"
            ).fetchall()
        finally:
            db.close()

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
    def __init__(self, liste_yolu, kayit, aralik=15, esik=3, ping=ping_at, saat=time.time,
                 bildirim_dk=0, bildir=lambda olay: None):
        self.liste_yolu = liste_yolu
        self.kayit = kayit
        self.aralik = aralik  # İki tur arasındaki saniye
        self.esik = esik      # Kaç cevapsız ping "çalışmıyor" sayılır
        self.bildirim_dk = bildirim_dk  # Arıza bu kadar dakika sürünce haber verilir
        self.bildir = bildir
        self.dur = threading.Event()
        self.ping = ping
        self.saat = saat
        self.kilit = threading.Lock()  # Web sunucusu yarım güncellenmiş veri okumasın
        self.cihazlar, self.uyarilar, self.durumlar = [], [], {}
        self.dosya_izi = None
        self.liste_hatasi = self.ping_hatasi = None
        self.son_tur = None

    # --- Cihaz listesi ---

    def listeyi_yenile(self):
        """Dosya değiştiyse yeniden okur; programı yeniden başlatmak gerekmez."""
        try:
            bilgi = self.liste_yolu.stat()
            iz = (bilgi.st_mtime_ns, bilgi.st_size)
            if iz == self.dosya_izi:
                self.liste_hatasi = None
                return
            cihazlar, uyarilar = coz(self.liste_yolu.read_bytes())
        except OSError as hata:
            # Dosya o an Excel'de kilitli olabilir: eski liste ile devam et.
            self.liste_hatasi = f"cihazlar.csv okunamadı: {hata.strerror}."
            return
        with self.kilit:
            eski = self.durumlar
            self.durumlar = {
                c.ip: eski.get(c.ip) or CihazDurumu(self.kayit.son(c.ip)) for c in cihazlar if c.ip
            }
            self.cihazlar, self.uyarilar = cihazlar, uyarilar
            self.dosya_izi, self.liste_hatasi = iz, None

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
        if d.cevapsiz < self.esik:
            log.info("%s (%s) %s. ping'e cevap vermedi.", gorunen_ad(cihaz), cihaz.ip, d.cevapsiz)
        elif d.durum != CALISMIYOR:
            d.durum = CALISMIYOR
            log.info("%s (%s) çalışmıyor.", gorunen_ad(cihaz), cihaz.ip)
            if not suren:
                self.kayit.baslat(cihaz, d.ilk_cevapsiz)
                d.son_kesinti = (d.ilk_cevapsiz, None)
        if (d.durum == CALISMIYOR and not d.bildirildi
                and simdi - d.son_kesinti[0] >= self.bildirim_dk * 60):
            d.bildirildi = True
            self.bildir(Olay(cihaz, d.son_kesinti[0]))

    def tur(self, havuz):
        """Bütün cihazlara aynı anda bir kez ping atar."""
        self.listeyi_yenile()
        # Aynı IP iki satırda yazılmışsa tek ping atılır, sonucu iki kart da gösterir.
        izlenen = {c.ip: c for c in self.cihazlar if c.ip}.values()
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
            while not self.dur.is_set():
                basla = time.monotonic()
                try:
                    self.tur(havuz)
                except Exception:
                    # Tek bir turun hatası izlemeyi durdurmasın; sayfa verinin eskidiğini gösterir.
                    log.exception("Ping turu tamamlanamadı.")
                self.dur.wait(max(1, self.aralik - (time.monotonic() - basla)))

    # --- Web sayfasına verilen özet ---

    def ozet(self):
        with self.kilit:
            binalar = {}
            for c in self.cihazlar:
                d = self.durumlar.get(c.ip)
                binalar.setdefault(c.bina, []).append({
                    "ad": c.ad,
                    "ip": c.ip,
                    "durum": d.durum if d else IP_YOK,
                    "sure_ms": d.sure_ms if d else None,
                    "son_kesinti": d.son_kesinti if d else None,
                })
            return {
                "simdi": self.saat(),
                "son_tur": self.son_tur,
                "aralik": self.aralik,
                "uyarilar": [u for u in (self.liste_hatasi, self.ping_hatasi) if u] + self.uyarilar,
                "binalar": [{"ad": ad, "cihazlar": liste} for ad, liste in binalar.items()],
            }
