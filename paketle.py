"""Taşınacak ZIP'i hazırlar: hazır exe ve bu bilgisayardaki cihaz listesi.

Çalıştırma: python3 paketle.py EXE_KLASORU
EXE_KLASORU, GitHub'daki son testin ürettiği "AgIzleme" dosyasının açılmış halidir.
ZIP gerçek IP adreslerini içerir; paket/ klasörü depoya girmez.
"""

import sys
import zipfile
from pathlib import Path

from izleme.cihazlar import coz

KLASOR = Path(__file__).resolve().parent


def paketle(exe_klasoru, liste, hedef):
    if not (exe_klasoru / "AgIzleme.exe").is_file():
        sys.exit(f"{exe_klasoru} içinde AgIzleme.exe yok.")
    cihazlar, uyarilar = coz(liste.read_bytes())
    hedef.parent.mkdir(exist_ok=True)
    with zipfile.ZipFile(hedef, "w", zipfile.ZIP_DEFLATED) as z:
        for d in sorted(exe_klasoru.rglob("*")):
            if d.is_file():
                z.write(d, Path("AgIzleme") / d.relative_to(exe_klasoru))
        z.write(liste, "AgIzleme/cihazlar.csv")
    return sum(bool(c.ip) for c in cihazlar), uyarilar


if __name__ == "__main__":
    if len(sys.argv) != 2:
        sys.exit(__doc__)
    hedef = KLASOR / "paket" / "AgIzleme.zip"
    sayi, uyarilar = paketle(Path(sys.argv[1]), KLASOR / "cihazlar.csv", hedef)
    print(f"{hedef}\n{sayi} cihazın IP adresi içinde. Yalnız güvendiğiniz kişilerle paylaşın.")
    print(*uyarilar, sep="\n")
