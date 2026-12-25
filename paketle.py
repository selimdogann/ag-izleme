"""Taşınacak ZIP'i hazırlar: program ve bu bilgisayardaki cihaz listesi.

Çalıştırma: python3 paketle.py
ZIP gerçek IP adreslerini içerir; paket/ klasörü depoya girmez.
"""

import zipfile
from pathlib import Path

from izleme.cihazlar import coz

KLASOR = Path(__file__).resolve().parent


def paketle(klasor=KLASOR):
    liste = klasor / "cihazlar.csv"
    cihazlar, uyarilar = coz(liste.read_bytes())
    dosyalar = [klasor / ad for ad in ("baslat.bat", "README.md", "cihazlar.ornek.csv", "cihazlar.csv")]
    dosyalar += [d for d in sorted((klasor / "izleme").rglob("*")) if d.is_file() and "__pycache__" not in d.parts and d.name != ".DS_Store"]
    hedef = klasor / "paket" / "ag-izleme.zip"
    hedef.parent.mkdir(exist_ok=True)
    with zipfile.ZipFile(hedef, "w", zipfile.ZIP_DEFLATED) as z:
        for d in dosyalar:
            z.write(d, Path("ag-izleme") / d.relative_to(klasor))
    return hedef, sum(bool(c.ip) for c in cihazlar), uyarilar


if __name__ == "__main__":
    yol, sayi, uyarilar = paketle()
    print(f"{yol}\n{sayi} cihazın IP adresi içinde. Yalnız güvendiğiniz kişilerle paylaşın.")
    print(*uyarilar, sep="\n")
