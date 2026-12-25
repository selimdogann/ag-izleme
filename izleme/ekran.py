"""Birimin gördüğü program: config.ini'yi okur, ping atar, ekranı açar. Hiçbir şey sormaz."""

import os
import subprocess
import threading
import time
import urllib.error
import urllib.request
import webbrowser
from pathlib import Path

from . import config, gunluk
from .gunluk import log
from .izleyici import Izleyici, KesintiKaydi
from .kisayol import Kisayol
from .sunucu import sunucu_kur
from .yollar import KLASOR, yerel_klasor

CONFIG_SN = 5  # config.ini'nin değişip değişmediğine bu aralıkla bakılır


class Kilit:
    """Aynı ekranın bu bilgisayarda iki kez çalışmasını önler. Program çökse de Windows kilidi bırakır."""

    def __init__(self, yol):
        self.dosya = open(yol, "a+b")

    def al(self):
        try:
            if os.name == "nt":
                import msvcrt
                self.dosya.seek(0)
                msvcrt.locking(self.dosya.fileno(), msvcrt.LK_NBLCK, 1)
            else:
                import fcntl
                fcntl.flock(self.dosya, fcntl.LOCK_EX | fcntl.LOCK_NB)
            return True
        except OSError:
            return False

    def birak(self):
        self.dosya.close()


class Pencere:
    """Paneli adres çubuğu olmayan kendi penceresinde açar; Edge ya da Chrome yoksa tarayıcıda açar."""

    def __init__(self, adres, profil):
        self.adres, self.profil = adres, profil
        self.surec, self.tarayicida, self.acildi = None, False, time.monotonic()
        self.kisa_surdu = False

    def ac(self):
        kokler = [os.environ.get(k) for k in ("ProgramFiles(x86)", "ProgramFiles", "LocalAppData")]
        adaylar = [Path(k) / p for p in ("Microsoft/Edge/Application/msedge.exe", "Google/Chrome/Application/chrome.exe")
                   for k in kokler if k]
        adaylar.append(Path("/Applications/Google Chrome.app/Contents/MacOS/Google Chrome"))
        for program in adaylar:
            if not program.exists():
                continue
            try:
                # Ayrı profil: pencere kapanınca süreç de biter, program bunu görüp kapanır.
                self.surec = subprocess.Popen(
                    [str(program), f"--app={self.adres}", f"--user-data-dir={self.profil}", "--no-first-run",
                     "--no-default-browser-check", "--disable-background-mode", "--window-size=1280,820",
                     "--disable-background-timer-throttling", "--disable-features=Translate,IntensiveWakeUpThrottling"],
                    stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
                return
            except OSError:
                log.exception("%s açılamadı.", program)
        self.tarayicida_ac()

    def tarayicida_ac(self):
        self.tarayicida, self.acildi = True, time.monotonic()
        webbrowser.open(self.adres)

    def kapandi_mi(self, son_istek):
        """Pencere süreci bitmiş ve sayfa artık veri istemiyorsa kapanmıştır."""
        simdi = time.monotonic()
        if self.surec:
            if self.surec.poll() is None:
                return False
            # Edge kendini başka bir süreçle yeniden başlatabilir; ilk süreç hemen biterse sayfaya bakılır.
            self.kisa_surdu = simdi - self.acildi < 30
            self.surec = None
        if son_istek is None and not self.tarayicida:
            if simdi - self.acildi > 10:
                log.info("Pencere açılamadı, tarayıcı deneniyor.")
                self.tarayicida_ac()
            return False
        # Simge durumundaki sayfa daha seyrek veri ister.
        sabir = 180 if self.tarayicida or self.kisa_surdu else 12
        return simdi - max(son_istek or 0, self.acildi) > sabir


class Ekran:
    def __init__(self, klasor=KLASOR, yerel=None, bildir=lambda olay: None):
        self.config_yolu = klasor / config.DOSYA
        self.yerel = yerel or yerel_klasor(klasor)
        self.izleyici = Izleyici(None, bildir=bildir)
        self.iz = self.sunucu = None
        self.log_mb = None

    def config_bak(self):
        """config.ini değiştiyse okur. Ortak klasöre ulaşılamazsa son ayarlarla devam edilir."""
        try:
            bilgi = self.config_yolu.stat()
            iz = (bilgi.st_mtime_ns, bilgi.st_size)
            if iz == self.iz:
                return
            yeni = config.oku(self.config_yolu)
        except OSError as hata:
            if self.iz != "yok":
                log.info("%s okunamadı: %s", config.DOSYA, hata.strerror)
                self.iz = "yok"
            return
        self.iz = iz
        if yeni.ayar["log_mb"] != self.log_mb:
            self.log_mb = yeni.ayar["log_mb"]
            gunluk.ac(self.yerel / "logs" / "izleme.log", self.log_mb)
        log.info("Ayarlar okundu: %s cihaz, %s saniyede bir.", len(yeni.cihazlar), yeni.ayar["aralik"])
        for uyari in yeni.uyarilar:
            log.info("%s: %s", config.DOSYA, uyari)
        self.izleyici.config_ver(yeni)

    def config_izle(self):
        # Ayrı iş parçası: ağ kesilince ortak klasör dakikalarca cevap vermeyebilir, ping'ler beklemesin.
        while not self.izleyici.dur.wait(CONFIG_SN):
            try:
                self.config_bak()
            except Exception:
                log.exception("Ayarlar yenilenemedi.")

    def baslat(self):
        (self.yerel / "logs").mkdir(parents=True, exist_ok=True)
        gunluk.ac(self.yerel / "logs" / "izleme.log", config.VARSAYILAN["log_mb"])
        self.log_mb = config.VARSAYILAN["log_mb"]
        self.izleyici.kayit = KesintiKaydi(self.yerel / "kesintiler.db")
        self.config_bak()
        self.izleyici.config_uygula()
        self.sunucu = sunucu_kur(self.izleyici, Kisayol(self.yerel))
        self.adres = f"http://127.0.0.1:{self.sunucu.server_address[1]}"
        self.tur = threading.Thread(target=self.izleyici.surekli_calis, daemon=True)
        for is_ in (self.tur, threading.Thread(target=self.config_izle, daemon=True),
                    threading.Thread(target=self.sunucu.serve_forever, daemon=True)):
            is_.start()
        (self.yerel / "adres.txt").write_text(self.adres, encoding="utf-8")

    def durdur(self):
        self.izleyici.durdur()
        self.sunucu.shutdown()
        self.sunucu.server_close()
        self.tur.join(10)
        self.izleyici.kayit.kapat()
        log.info("Ekran kapandı.")
        gunluk.kapat()


def acik_ekrani_goster(yerel):
    """Program zaten çalışıyor: yalnız penceresini yeniden açar."""
    for _ in range(15):
        try:
            adres = (yerel / "adres.txt").read_text(encoding="utf-8")
            urllib.request.urlopen(adres + "/", timeout=2).close()
        except (OSError, ValueError):
            time.sleep(1)  # Öteki kopya henüz açılıyor olabilir
            continue
        Pencere(adres, yerel / "pencere").ac()
        return


def calistir(klasor=KLASOR):
    yerel = yerel_klasor(klasor)
    yerel.mkdir(parents=True, exist_ok=True)
    os.chdir(yerel)  # Çalışma klasörü ağda kalırsa ağ kesilince ping başlatılamaz
    kilit = Kilit(yerel / "kilit")
    if not kilit.al():
        acik_ekrani_goster(yerel)
        return

    try:
        from .bildirim import Bildirim
    except ImportError:
        Bildirim = None  # Pencere kitaplığı yalnız kaynak koddan çalışırken eksik olabilir
    ekran = Ekran(klasor, yerel)
    bildirim = Bildirim(ekran.izleyici) if Bildirim else None
    ekran.baslat()
    pencere = Pencere(ekran.adres, yerel / "pencere")
    pencere.ac()
    kapandi = lambda: pencere.kapandi_mi(ekran.sunucu.son_istek)
    try:
        if bildirim:
            bildirim.calis(kapandi)
        else:
            while not kapandi():
                time.sleep(1)
    except KeyboardInterrupt:
        pass
    ekran.durdur()
    kilit.birak()
