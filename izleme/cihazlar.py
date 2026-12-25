"""cihazlar.csv dosyasını okur ve yazar."""

import csv
import io
import ipaddress
import os
import shutil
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


def ip_mi(metin):
    try:
        ipaddress.IPv4Address(metin)
        return True
    except ValueError:
        return False


def coz(ham):
    """Dosya içeriğini (cihazlar, uyarılar) ikilisine çevirir.

    Hatalı satır programı durdurmaz; sayfada uyarı olarak görünür.
    """
    metin = metne_cevir(ham)
    ilk_satir = metin.partition("\n")[0]
    ayrac = ";" if ";" in ilk_satir else ","
    okuyucu = csv.reader(io.StringIO(metin), delimiter=ayrac)
    satirlar = [(okuyucu.line_num, [h.strip() for h in satir]) for satir in okuyucu]

    basliklar = [b.lower() for b in satirlar[0][1]] if satirlar else []
    if "bina" in basliklar and "ip" in basliklar:
        satirlar = satirlar[1:]
    elif any(ip_mi(b) for b in basliklar):
        basliklar = ["bina", "cihaz", "ip"]  # Başlık yazılmamış, liste hemen başlıyor
    else:
        return [], ["cihazlar.csv: ilk satır bina;cihaz;ip olmalı."]

    cihazlar, uyarilar, gorulen = [], [], set()
    for no, satir in satirlar:
        alan = dict(zip(basliklar, satir))
        bina, ad, ip = alan.get("bina", ""), alan.get("cihaz", ""), alan.get("ip", "")
        if not (bina or ad or ip):
            continue
        if not ip and ip_mi(ad):
            ad, ip = "", ad  # IP ikinci sütuna yazılmış
        yer = f"cihazlar.csv {no}. satır"
        if not bina:
            uyarilar.append(f"{yer}: bina adı boş.")
            continue
        if ip:
            if not ip_mi(ip):
                uyarilar.append(f"{yer}: IP adresi geçersiz ({ip}).")
                ip = ""  # Bina panelden kaybolmasın, "IP girilmedi" görünsün
            elif ip in gorulen:
                uyarilar.append(f"{yer}: {ip} listede ikinci kez yazılmış.")
            gorulen.add(ip)
        cihazlar.append(Cihaz(bina, ad, ip))
    return cihazlar, uyarilar


def kaydet(yol, cihazlar):
    """Listeyi yazar. Bir önceki hali cihazlar.yedek.csv olarak kalır."""
    metin = io.StringIO()
    yazici = csv.writer(metin, delimiter=";", lineterminator="\r\n")
    yazici.writerow(["bina", "cihaz", "ip"])
    yazici.writerows(cihazlar)
    gecici = yol.with_name("cihazlar.gecici.csv")
    gecici.write_bytes(metin.getvalue().encode("utf-8-sig"))
    if yol.exists():
        shutil.copyfile(yol, yol.with_name("cihazlar.yedek.csv"))
    os.replace(gecici, yol)  # Yarım yazılmış liste kalmasın


def dogrula(satirlar):
    """Pencerede yazılan (birim, cihaz, ip) satırlarını (cihazlar, hatalar) ikilisine çevirir."""
    cihazlar, hatalar, sahibi = [], [], {}
    for bina, ad, ip in satirlar:
        bina, ad = (" ".join(m.split()) for m in (bina, ad))
        ip = "".join(ip.split()).replace(",", ".")
        if not (bina or ad or ip):
            continue
        if not bina:
            hatalar.append(f"{ip or ad} için birim adını yazın.")
        elif ip and not ip_mi(ip):
            hatalar.append(f"{bina}: IP adresi 192.0.2.10 biçiminde olmalı.")
        elif ip in sahibi:
            hatalar.append(f"{bina}: bu IP {sahibi[ip]} için yazılmış.")
        if ip:
            sahibi.setdefault(ip, bina)
        cihazlar.append(Cihaz(bina, ad, ip))
    return cihazlar, hatalar
