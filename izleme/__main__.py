"""Programı başlatır: python -m izleme"""

import argparse
import shutil
import socket
import sys
import threading
from pathlib import Path

from .izleyici import Izleyici, KesintiKaydi
from .sunucu import sunucu_kur

KLASOR = Path(__file__).resolve().parent.parent


def yerel_ip():
    """Bu bilgisayarın ağdaki adresini bulur. UDP connect paket göndermez."""
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
        try:
            s.connect(("192.0.2.1", 9))
            return s.getsockname()[0]
        except OSError:
            return None


def main():
    secenek = argparse.ArgumentParser(prog="izleme", description="Ağ izleme paneli")
    secenek.add_argument("--port", type=int, default=8080)
    secenek.add_argument("--aralik", type=int, default=15, help="iki ping turu arası saniye")
    secenek.add_argument("--yalniz-bu-bilgisayar", action="store_true",
                         help="sayfayı ağdaki diğer bilgisayarlara kapatır")
    ayar = secenek.parse_args()

    liste = KLASOR / "cihazlar.csv"
    if not liste.exists():
        shutil.copyfile(KLASOR / "cihazlar.ornek.csv", liste)
        print("cihazlar.csv oluşturuldu. IP adreslerini bu dosyaya yazın.")

    izleyici = Izleyici(liste, KesintiKaydi(KLASOR / "kesintiler.db"), aralik=ayar.aralik)
    try:
        sunucu = sunucu_kur(izleyici, "127.0.0.1" if ayar.yalniz_bu_bilgisayar else "0.0.0.0", ayar.port)
    except OSError:
        sys.exit(f"{ayar.port} portu dolu. Program zaten açık olabilir; değilse --port ile başka port verin.")

    threading.Thread(target=izleyici.surekli_calis, daemon=True).start()
    print(f"Bu bilgisayar : http://localhost:{ayar.port}")
    ip = None if ayar.yalniz_bu_bilgisayar else yerel_ip()
    if ip:
        print(f"Departman     : http://{ip}:{ayar.port}")
    print("Durdurmak için Ctrl+C. Bu pencere kapanırsa izleme de durur.", flush=True)
    try:
        sunucu.serve_forever()
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()
