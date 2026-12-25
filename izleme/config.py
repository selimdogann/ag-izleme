"""config.ini: bütün ayarlar ve izlenecek cihazlar. Yalnız Ayarlar programı yazar."""

import csv
import io
import json
import os
import shutil
import time
from datetime import datetime
from typing import NamedTuple

from .cihazlar import Cihaz, coz, ip_mi, metne_cevir

DOSYA = "config.ini"
YEDEK_KLASORU, YEDEK_ADI, YEDEK_SAYISI = "yedekler", "%Y-%m-%d %H-%M-%S-%f", 10
BIRIMLER = ["Sunucu", "Acil", "Yeni Poliklinik A Blok", "Yeni Poliklinik B Blok", "Ameliyathane",
            "Eski Poliklinik", "Eğitim Bloğu", "Morfoloji", "Dekanlık"]


class Soru(NamedTuple):
    ad: str
    anahtar: str         # config.ini içindeki adı
    metin: str
    kisa: str            # Yedek listesindeki kısa adı
    varsayilan: object   # Sayı ise sayı sorulur, True/False ise Evet/Hayır
    birim: str = ""
    en_az: int = 0
    en_cok: int = 0


SORULAR = [
    Soru("aralik", "ping_araligi_saniye", "Kaç saniyede bir ping atılsın", "ping aralığı", 15, "saniye", 5, 3600),
    Soru("cevapsiz", "ariza_icin_cevapsiz_ping", "Kaç cevapsız ping arıza sayılsın", "cevapsız ping sayısı", 3, "ping", 1, 100),
    Soru("esik_dk", "bildirim_esigi_dakika", "Arıza kaç dakika sürünce haber verilsin", "haber verme süresi", 2, "dakika", 0, 1440),
    Soru("popup", "popup_bildirimi", "Pop-up bildirimleri", "pop-up", True),
    Soru("ses", "sesli_uyari", "Sesli uyarı", "ses", True),
    Soru("duzelince", "duzelince_haber_ver", "Cihaz düzelince haber ver", "düzelme haberi", True),
    Soru("log_mb", "log_siniri_megabayt", "Log dosyası sınırı", "log sınırı", 10, "megabayt", 1, 1000),
]
VARSAYILAN = {s.ad: s.varsayilan for s in SORULAR}


class Config(NamedTuple):
    ayar: dict
    cihazlar: list
    uyarilar: list


def ayar_dogrula(girilen):
    """Girilen değerleri (ayarlar, hatalar) ikilisine çevirir. Hatalı değerin yerine varsayılan kalır."""
    ayar, hatalar = dict(VARSAYILAN), []
    for s in SORULAR:
        deger = girilen.get(s.ad, s.varsayilan)
        if isinstance(s.varsayilan, bool):
            if not isinstance(deger, bool):
                secim = {"evet": True, "hayır": False, "hayir": False}.get(str(deger).strip().lower())
                if secim is None:
                    hatalar.append(f"{s.metin}: evet ya da hayır yazın.")
                    continue
                deger = secim
            ayar[s.ad] = deger
            continue
        try:
            sayi = int(str(deger).strip())
        except ValueError:
            sayi = None
        if sayi is None or not s.en_az <= sayi <= s.en_cok:
            hatalar.append(f"{s.metin}: {s.en_az} ile {s.en_cok} arasında bir tam sayı yazın.")
        else:
            ayar[s.ad] = sayi
    return ayar, hatalar


def cozumle(ham):
    """Dosya içeriğini Config'e çevirir. Hatalı satır programı durdurmaz, uyarılara yazılır."""
    girilen, cihazlar, uyarilar, bolum = {}, [], [], ""
    adlar = {s.anahtar: s.ad for s in SORULAR}
    for no, satir in enumerate(metne_cevir(ham).splitlines(), 1):
        satir = satir.strip()
        if not satir or satir.startswith("#"):
            continue
        if satir.startswith("[") and satir.endswith("]"):
            bolum = satir[1:-1].strip().lower()
        elif bolum == "ayarlar":
            anahtar, _, deger = satir.partition("=")
            ad = adlar.get(anahtar.strip().lower())
            if ad:
                girilen[ad] = deger.strip()
            else:
                uyarilar.append(f"{no}. satır: {anahtar.strip()} diye bir ayar yok.")
        elif bolum == "cihazlar":
            alan = [h.strip() for h in next(csv.reader([satir], delimiter=";", skipinitialspace=True))] + [""] * 4
            bina, ad, ip, izle = alan[:4]
            if ip_mi(ad) and not ip_mi(ip):
                ad, ip, izle = "", ad, ip  # Cihaz adı atlanmış, IP ikinci sırada
            if not bina:
                uyarilar.append(f"{no}. satır: birim adı boş.")
                continue
            if ip and not ip_mi(ip):
                uyarilar.append(f"{no}. satır: IP adresi geçersiz ({ip}).")
            cihazlar.append(Cihaz(bina, ad, ip, izle.lower() not in ("hayır", "hayir")))
    ayar, hatalar = ayar_dogrula(girilen)
    return Config(ayar, cihazlar, hatalar + uyarilar)


def oku(yol):
    return cozumle(yol.read_bytes())


def metne_dok(ayar, cihazlar):
    evet = lambda d: "evet" if d else "hayır"
    satirlar = ["# Ağ İzleme ayarları. Ayarlar.exe bu dosyayı yazar; Not Defteri ile de değiştirilebilir.",
                "", "[Ayarlar]"]
    for s in SORULAR:
        deger = ayar[s.ad]
        satirlar.append(f"{s.anahtar} = {evet(deger) if isinstance(s.varsayilan, bool) else deger}")
    satirlar += ["", "[Cihazlar]", "# birim; cihaz (isteğe bağlı); IP adresi; izlensin mi (evet/hayır)"]
    for c in cihazlar:
        kutu = io.StringIO()
        # Adı # ya da [ ile başlayan birim, açıklama ya da bölüm satırı sanılmasın.
        tirnak = csv.QUOTE_ALL if c.bina[:1] in "#[" else csv.QUOTE_MINIMAL
        csv.writer(kutu, delimiter=";", lineterminator="", quoting=tirnak).writerow([c.bina, c.ad, c.ip, evet(c.izle)])
        satirlar.append(kutu.getvalue())
    return "\r\n".join(satirlar) + "\r\n"


def yaz(yol, ayar, cihazlar):
    _degistir(yol, metne_dok(ayar, cihazlar).encode("utf-8-sig"))


def _degistir(yol, ham):
    """Dosyayı tek hamlede değiştirir, önceki halini yedekler."""
    if yol.exists():
        if yol.read_bytes() == ham:
            return
        yedekle(yol)
    gecici = yol.with_name("config.gecici.ini")
    gecici.write_bytes(ham)
    for deneme in range(20):
        try:
            os.replace(gecici, yol)
            return
        except PermissionError:  # Açık ekranlardan biri dosyayı o an okuyor olabilir
            if deneme == 19:
                raise
            time.sleep(0.1)


# --- Yedekler ---

def yedekler(yol):
    """[(kaydedildiği zaman, dosya)], yeniden eskiye."""
    liste = []
    for dosya in yol.with_name(YEDEK_KLASORU).glob("*.ini"):
        try:
            liste.append((datetime.strptime(dosya.stem, YEDEK_ADI), dosya))
        except ValueError:
            continue  # Klasöre elle konmuş başka bir dosya
    return sorted(liste, reverse=True)


def yedekle(yol):
    """Şimdiki dosyayı kaydedildiği zamanın adıyla saklar, en yeni YEDEK_SAYISI tanesini tutar."""
    zaman = datetime.fromtimestamp(yol.stat().st_mtime)
    klasor = yol.with_name(YEDEK_KLASORU)
    klasor.mkdir(exist_ok=True)
    shutil.copyfile(yol, klasor / f"{zaman.strftime(YEDEK_ADI)}.ini")
    for _, eski in yedekler(yol)[YEDEK_SAYISI:]:
        eski.unlink()


def geri_yukle(yol, yedek):
    """Yedeği geçerli ayar yapar. O anki ayar da yedeklenir, böylece bu işlem de geri alınabilir."""
    _degistir(yol, yedek.read_bytes())


def farklar(eski, simdi):
    """İki config arasında değişen birimlerin ve ayarların adları."""
    def birimler(c):
        sonuc = {}
        for x in c.cihazlar:
            sonuc.setdefault(x.bina, []).append(x[1:])
        return sonuc
    a, b = birimler(eski), birimler(simdi)
    return ([ad for ad in dict.fromkeys([*b, *a]) if a.get(ad) != b.get(ad)]
            + [s.kisa for s in SORULAR if eski.ayar[s.ad] != simdi.ayar[s.ad]])


def baslangic(klasor):
    """config.ini yoksa: önceki sürümün listesi ve ayarları, o da yoksa IP'siz birim listesi."""
    ayar, cihazlar, uyarilar = dict(VARSAYILAN), [], []
    try:
        cihazlar, uyarilar = coz((klasor / "cihazlar.csv").read_bytes())
        eski = json.loads((klasor / "ayarlar.json").read_text(encoding="utf-8"))
        ayar = ayar_dogrula(eski)[0]
    except (OSError, ValueError, AttributeError):
        pass
    return Config(ayar, cihazlar or [Cihaz(b, "", "") for b in BIRIMLER], uyarilar)
