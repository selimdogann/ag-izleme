"""Bu bilgisayarda kaydedilen kesintileri Excel'in açabileceği bir dosyaya yazar."""

import csv
import io
import time

from .izleyici import KesintiKaydi


def rapor_yaz(yerel):
    kayit_yolu = yerel / "kesintiler.db"
    if not kayit_yolu.exists():
        raise FileNotFoundError(kayit_yolu)
    kayit = KesintiKaydi(kayit_yolu)
    kesintiler = kayit.hepsi()
    kayit.kapat()
    if not kesintiler:
        raise FileNotFoundError(kayit_yolu)
    bicim = lambda z: time.strftime("%d.%m.%Y %H:%M:%S", time.localtime(z))
    metin = io.StringIO()
    yazici = csv.writer(metin, delimiter=";", lineterminator="\r\n")
    yazici.writerow(["Birim", "Cihaz", "IP", "Başladı", "Bitti", "Süre (dakika)"])
    for bina, cihaz, ip, basladi, bitti in kesintiler:
        sure = ((bitti or time.time()) - basladi) / 60
        yazici.writerow([bina, cihaz, ip, bicim(basladi), bicim(bitti) if bitti else "Sürüyor", round(sure)])
    yol = yerel / "kesinti-raporu.csv"
    yol.write_bytes(metin.getvalue().encode("utf-8-sig"))
    return yol
