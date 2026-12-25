"""Cihazları düzenli yoklar, durumlarını ve kesintileri tutar."""

import sqlite3
import threading
import time
import traceback
from concurrent.futures import ThreadPoolExecutor

from .cihazlar import coz
from .ping import ping_at

CALISIYOR, CALISMIYOR, BEKLENIYOR, IP_YOK = "calisiyor", "calismiyor", "bekleniyor", "ip_yok"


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


class CihazDurumu:
    def __init__(self, son_kesinti):
        self.durum = BEKLENIYOR
        self.sure_ms = None
        self.cevapsiz = 0
        self.ilk_cevapsiz = None
        self.son_kesinti = son_kesinti


class Izleyici:
    def __init__(self, liste_yolu, kayit, aralik=15, esik=3, ping=ping_at, saat=time.time):
        self.liste_yolu = liste_yolu
        self.kayit = kayit
        self.aralik = aralik  # İki tur arasındaki saniye
        self.esik = esik      # Kaç cevapsız ping "çalışmıyor" sayılır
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
            return
        d.cevapsiz += 1
        d.sure_ms = None
        if d.ilk_cevapsiz is None:
            d.ilk_cevapsiz = simdi
        if d.cevapsiz >= self.esik and d.durum != CALISMIYOR:
            d.durum = CALISMIYOR
            if not suren:
                self.kayit.baslat(cihaz, d.ilk_cevapsiz)
                d.son_kesinti = (d.ilk_cevapsiz, None)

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
            while True:
                basla = time.monotonic()
                try:
                    self.tur(havuz)
                except Exception:
                    # Tek bir turun hatası izlemeyi durdurmasın; sayfa verinin eskidiğini gösterir.
                    traceback.print_exc()
                time.sleep(max(1, self.aralik - (time.monotonic() - basla)))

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
