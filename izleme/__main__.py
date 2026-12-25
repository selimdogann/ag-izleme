"""Programı başlatır: python -m izleme"""

import argparse
import sys
import time

from . import ayarlar
from .izleyici import gorunen_ad
from .uygulama import PortDolu, Uygulama


def konsolda_sor(ayar):
    """Pencere açılamıyorsa aynı soruları komut satırında sorar. Boş cevap mevcut değeri korur."""
    for s in ayarlar.SORULAR:
        if s.ad in ("popup", "panel_ac"):  # Bunlar yalnız pencereyle çalışır
            continue
        while True:
            if isinstance(s.varsayilan, bool):
                cevap = input(f"{s.metin} (evet/hayır) [{'evet' if ayar[s.ad] else 'hayır'}]: ").strip().lower()
                if cevap in ("", "e", "evet", "h", "hayır", "hayir"):
                    if cevap:
                        ayar[s.ad] = cevap.startswith("e")
                    break
                print("  evet ya da hayır yazın.")
            else:
                cevap = input(f"{s.metin}{f' ({s.birim})' if s.birim else ''} [{ayar[s.ad]}]: ").strip()
                yeni, hatalar = ayarlar.dogrula({**ayar, s.ad: cevap or ayar[s.ad]})
                if not hatalar:
                    ayar = yeni
                    break
                print("  " + hatalar[0])
    return ayar


def konsolda_calis(uygulama, ayar, sor):
    if sor:
        ayar = konsolda_sor(ayar)
        ayarlar.yaz(uygulama.ayar_dosyasi, ayar)

    def bildir(olay):
        if olay.bitti is None:
            print(f"{time.strftime('%H:%M:%S')}  {gorunen_ad(olay.cihaz)} cevap vermiyor", "\a" if ayar["ses"] else "", flush=True)
        elif ayar["duzelince"]:
            print(f"{time.strftime('%H:%M:%S')}  {gorunen_ad(olay.cihaz)} yeniden çalışıyor", flush=True)

    try:
        uygulama.baslat(ayar, bildir)
    except PortDolu as hata:
        sys.exit(str(hata))
    print(f"Bu bilgisayar : {uygulama.adres}")
    if uygulama.departman:
        print(f"Departman     : {uygulama.departman}")
    print("Durdurmak için Ctrl+C. Bu pencere kapanırsa izleme de durur.", flush=True)
    try:
        while True:
            time.sleep(3600)
    except KeyboardInterrupt:
        uygulama.durdur()


def main():
    secenek = argparse.ArgumentParser(prog="izleme", description="Ağ izleme paneli")
    secenek.add_argument("--port", type=int, help="bu açılış için port")
    secenek.add_argument("--aralik", type=int, help="bu açılış için ping aralığı (saniye)")
    secenek.add_argument("--sormadan", action="store_true", help="kayıtlı ayarlarla hemen başlar")
    secenek.add_argument("--penceresiz", action="store_true", help="program penceresi yerine komut satırını kullanır")
    secenek.add_argument("--yalniz-bu-bilgisayar", action="store_true",
                         help="sayfayı ağdaki diğer bilgisayarlara kapatır")
    s = secenek.parse_args()

    uygulama = Uygulama(yalniz_bu_bilgisayar=s.yalniz_bu_bilgisayar)
    ayar = ayarlar.oku(uygulama.ayar_dosyasi)
    ayar, hatalar = ayarlar.dogrula({**ayar, **{ad: d for ad, d in (("port", s.port), ("aralik", s.aralik)) if d is not None}})
    if hatalar:
        sys.exit("\n".join(hatalar))
    hemen = s.sormadan or ayar["sormadan"]

    if not s.penceresiz:
        try:
            from . import pencere
        except ImportError:
            print("Pencere kitaplığı (tkinter) yok, komut satırıyla devam ediliyor.")
        else:
            pencere.calistir(uygulama, ayar, hemen)
            return
    konsolda_calis(uygulama, ayar, sor=not hemen and sys.stdin is not None and sys.stdin.isatty())


if __name__ == "__main__":
    main()
