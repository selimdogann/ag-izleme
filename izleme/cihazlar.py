"""cihazlar.csv dosyasını okur."""

import csv
import io
import ipaddress
from typing import NamedTuple


class Cihaz(NamedTuple):
    bina: str
    ad: str
    ip: str  # Boşsa IP henüz girilmemiştir.


def metne_cevir(ham):
    """Excel dosyayı UTF-8 yerine Türkçe Windows kodlamasıyla kaydedebilir."""
    try:
        return ham.decode("utf-8-sig")
    except UnicodeDecodeError:
        return ham.decode("cp1254", errors="replace")


def coz(ham):
    """Dosya içeriğini (cihazlar, uyarılar) ikilisine çevirir.

    Hatalı satır programı durdurmaz; atlanır ve sayfada uyarı olarak görünür.
    """
    metin = metne_cevir(ham)
    ilk_satir = metin.partition("\n")[0]
    ayrac = ";" if ";" in ilk_satir else ","
    satirlar = csv.reader(io.StringIO(metin), delimiter=ayrac)

    basliklar = [b.strip().lower() for b in next(satirlar, [])]
    if "bina" not in basliklar or "ip" not in basliklar:
        return [], ["cihazlar.csv: ilk satır bina;cihaz;ip olmalı."]

    cihazlar, uyarilar, gorulen = [], [], set()
    for satir in satirlar:
        alan = dict(zip(basliklar, (h.strip() for h in satir)))
        bina, ad, ip = alan.get("bina", ""), alan.get("cihaz", ""), alan.get("ip", "")
        if not (bina or ad or ip):
            continue
        yer = f"cihazlar.csv {satirlar.line_num}. satır"
        if not bina:
            uyarilar.append(f"{yer}: bina adı boş.")
            continue
        if ip:
            try:
                ip = str(ipaddress.IPv4Address(ip))
            except ValueError:
                uyarilar.append(f"{yer}: IP adresi geçersiz ({ip}).")
                continue
            if ip in gorulen:
                uyarilar.append(f"{yer}: {ip} listede ikinci kez yazılmış.")
                continue
            gorulen.add(ip)
        cihazlar.append(Cihaz(bina, ad, ip))
    return cihazlar, uyarilar
