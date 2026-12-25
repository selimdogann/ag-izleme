"""Açılışta sorulan ayarlar: sorular, sınırlar, kaydetme."""

import json
from typing import NamedTuple


class Soru(NamedTuple):
    ad: str
    metin: str
    varsayilan: object   # Sayı ise sayı sorulur, True/False ise Evet/Hayır
    birim: str = ""
    en_az: int = 0
    en_cok: int = 0


SORULAR = [
    Soru("aralik", "Ping aralığı", 15, "saniye", 5, 3600),
    Soru("log_mb", "Log dosyası sınırı", 10, "megabayt", 1, 1000),
    Soru("esik_dk", "Arıza bildirim eşiği", 2, "dakika", 0, 1440),
    Soru("popup", "Pop-up bildirimleri", True),
    Soru("ses", "Sesli uyarı", True),
    Soru("duzelince", "Cihaz düzelince haber ver", True),
    Soru("panel_ac", "Panel kendiliğinden açılsın", True),
    Soru("sormadan", "Sonraki açılışta sormadan başla", False),
    Soru("port", "Port", 8080, "", 1024, 65535),
]
VARSAYILAN = {s.ad: s.varsayilan for s in SORULAR}


def dogrula(girilen):
    """Girilen değerleri (ayarlar, hatalar) ikilisine çevirir."""
    ayar, hatalar = {}, []
    for s in SORULAR:
        deger = girilen.get(s.ad, s.varsayilan)
        if isinstance(s.varsayilan, bool):
            ayar[s.ad] = bool(deger)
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


def oku(yol):
    """Kayıtlı ayarları okur; dosya yoksa ya da bozuksa varsayılanlara döner."""
    try:
        kayitli = json.loads(yol.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return dict(VARSAYILAN)
    if not isinstance(kayitli, dict):
        return dict(VARSAYILAN)
    ayar, _ = dogrula(kayitli)
    return {**VARSAYILAN, **ayar}


def yaz(yol, ayar):
    yol.write_text(json.dumps(ayar, ensure_ascii=False, indent=2), encoding="utf-8")
