"""Log dosyası: kesintiler, kayıp ping'ler ve hatalar. Toplam boyut sınırı aşılmaz."""

import logging
from logging.handlers import RotatingFileHandler

log = logging.getLogger("izleme")
log.setLevel(logging.INFO)
log.propagate = False


def kirp(yol, sinir):
    """Sınır küçültüldüyse eski dosyanın yalnız son kısmını bırakır."""
    if yol.exists() and yol.stat().st_size > sinir:
        with yol.open("rb") as dosya:
            dosya.seek(-sinir, 2)
            dosya.readline()  # Yarım kalan ilk satırı atla
            son = dosya.read()
        yol.write_bytes(son)


def ac(yol, sinir_mb):
    """İki dosya kullanılır (izleme.log, izleme.log.1); her biri sınırın yarısıdır."""
    kapat()
    yol.parent.mkdir(exist_ok=True)
    yarim = sinir_mb * 1024 * 1024 // 2
    for dosya in (yol, yol.with_name(yol.name + ".1")):
        kirp(dosya, yarim)
    yazici = RotatingFileHandler(yol, maxBytes=yarim, backupCount=1, encoding="utf-8")
    yazici.setFormatter(logging.Formatter("%(asctime)s  %(message)s", "%Y-%m-%d %H:%M:%S"))
    log.addHandler(yazici)


def kapat():
    for yazici in list(log.handlers):
        log.removeHandler(yazici)
        yazici.close()
