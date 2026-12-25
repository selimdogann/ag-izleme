"""İzlemeyi ve web sunucusunu birlikte başlatır, durdurur."""

import csv
import io
import os
import platform
import shutil
import socket
import subprocess
import sys
import threading
import time
import webbrowser
from pathlib import Path

from . import gunluk
from .izleyici import CALISIYOR, CALISMIYOR, IP_YOK, Izleyici, KesintiKaydi
from .sunucu import sunucu_kur

KAYNAK = Path(__file__).resolve().parent.parent  # Programla gelen dosyalar
# Kullanıcının dosyaları (cihaz listesi, ayarlar, kayıtlar): exe ise exe'nin yanı.
KLASOR = Path(sys.executable).resolve().parent if getattr(sys, "frozen", False) else KAYNAK


class PortDolu(Exception):
    pass


def yerel_ip():
    """Bu bilgisayarın ağdaki adresini bulur. UDP connect paket göndermez."""
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
        try:
            s.connect(("192.0.2.1", 9))
            return s.getsockname()[0]
        except OSError:
            return None


class Uygulama:
    def __init__(self, klasor=KLASOR, yalniz_bu_bilgisayar=False):
        self.klasor = klasor
        self.yalniz = yalniz_bu_bilgisayar
        self.liste = klasor / "cihazlar.csv"
        self.ayar_dosyasi = klasor / "ayarlar.json"
        self.izleyici = self.sunucu = self.is_parcasi = None
        self.adres = self.departman = None

    @property
    def calisiyor(self):
        return self.izleyici is not None

    def listeyi_hazirla(self):
        if not self.liste.exists():
            shutil.copyfile(KAYNAK / "cihazlar.ornek.csv", self.liste)

    def baslat(self, ayar, bildir=lambda olay: None):
        self.durdur()
        self.listeyi_hazirla()
        kayit = KesintiKaydi(self.klasor / "kesintiler.db")
        izleyici = Izleyici(self.liste, kayit, aralik=ayar["aralik"],
                            bildirim_dk=ayar["esik_dk"], bildir=bildir)
        try:
            sunucu = sunucu_kur(izleyici, "127.0.0.1" if self.yalniz else "0.0.0.0", ayar["port"])
        except OSError as hata:
            kayit.kapat()
            raise PortDolu(f"{ayar['port']} portu kullanılıyor. Program zaten açık olabilir; "
                           "değilse başka bir port yazın.") from hata
        gunluk.ac(self.klasor / "logs" / "izleme.log", ayar["log_mb"])
        gunluk.log.info("İzleme başladı. Aralık %s sn, bildirim eşiği %s dk.", ayar["aralik"], ayar["esik_dk"])
        self.izleyici, self.sunucu = izleyici, sunucu
        self.is_parcasi = threading.Thread(target=izleyici.surekli_calis, daemon=True)
        self.is_parcasi.start()
        threading.Thread(target=sunucu.serve_forever, daemon=True).start()
        self.adres = f"http://localhost:{ayar['port']}"
        ip = None if self.yalniz else yerel_ip()
        self.departman = f"http://{ip}:{ayar['port']}" if ip else None

    def durdur(self):
        if not self.calisiyor:
            return
        self.izleyici.dur.set()
        self.sunucu.shutdown()
        self.sunucu.server_close()
        self.is_parcasi.join(10)
        self.izleyici.kayit.kapat()
        gunluk.log.info("İzleme durdu.")
        gunluk.kapat()
        self.izleyici = self.sunucu = self.is_parcasi = None

    def durum(self):
        """Pencerede gösterilecek (başlık, renk) bilgisi. Renk: iyi, kotu, bekle."""
        cihazlar = [c for b in self.izleyici.ozet()["binalar"] for c in b["cihazlar"] if c["durum"] != IP_YOK]
        kapali = sum(c["durum"] == CALISMIYOR for c in cihazlar)
        if not cihazlar:
            return "Henüz IP girilmedi", "bekle"
        if kapali > 1 and kapali == len(cihazlar):
            return "Hiçbir cihaz cevap vermiyor", "kotu"
        if kapali:
            return f"{kapali} cihaz çalışmıyor", "kotu"
        if all(c["durum"] == CALISIYOR for c in cihazlar):
            return "Bütün cihazlar çalışıyor", "iyi"
        return "Kontrol ediliyor", "bekle"

    def rapor_yaz(self):
        """Bütün kesintileri Excel'in açabileceği bir dosyaya yazar."""
        bicim = lambda z: time.strftime("%d.%m.%Y %H:%M:%S", time.localtime(z))
        metin = io.StringIO()
        yazici = csv.writer(metin, delimiter=";", lineterminator="\r\n")
        yazici.writerow(["Bina", "Cihaz", "IP", "Başladı", "Bitti", "Süre (dakika)"])
        for bina, cihaz, ip, basladi, bitti in self.izleyici.kayit.hepsi():
            sure = ((bitti or time.time()) - basladi) / 60
            yazici.writerow([bina, cihaz, ip, bicim(basladi), bicim(bitti) if bitti else "Sürüyor", round(sure)])
        yol = self.klasor / "kesinti-raporu.csv"
        yol.write_bytes(metin.getvalue().encode("utf-8-sig"))
        return yol


def dosya_ac(yol):
    if os.name == "nt":
        os.startfile(yol)
    else:
        subprocess.Popen(["open" if platform.system() == "Darwin" else "xdg-open", str(yol)])


def panel_ac(adres):
    """Paneli adres çubuğu olmayan kendi penceresinde açar; olmazsa tarayıcıda açar."""
    kokler = [os.environ.get(k) for k in ("ProgramFiles(x86)", "ProgramFiles", "LocalAppData")]
    adaylar = [Path(k) / p for p in ("Microsoft/Edge/Application/msedge.exe", "Google/Chrome/Application/chrome.exe")
               for k in kokler if k]
    adaylar.append(Path("/Applications/Google Chrome.app/Contents/MacOS/Google Chrome"))
    for program in adaylar:
        if program.exists():
            try:
                subprocess.Popen([str(program), f"--app={adres}"],
                                 stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
                return
            except OSError:
                continue
    webbrowser.open(adres)
