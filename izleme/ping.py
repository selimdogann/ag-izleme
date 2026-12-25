"""Tek bir cihaza ping atar ve cevabı yorumlar."""

import os
import platform
import re
import subprocess
from typing import NamedTuple, Optional

SISTEM = platform.system()


class PingSonucu(NamedTuple):
    cevap_var: bool
    sure_ms: Optional[float] = None


def komut(ip, zaman_asimi_ms):
    """İşletim sistemine uygun ping komutunu hazırlar."""
    if SISTEM == "Windows":
        # Tam yol verilir: program ağdaki klasörden açıldıysa Windows ping'i önce orada arar,
        # ağ kesilince de beklemeye düşer.
        ping = os.path.join(os.environ.get("SystemRoot", r"C:\Windows"), "System32", "PING.EXE")
        return [ping, "-n", "1", "-w", str(zaman_asimi_ms), ip]
    if SISTEM == "Darwin":
        return ["ping", "-n", "-c", "1", "-W", str(zaman_asimi_ms), ip]
    return ["ping", "-n", "-c", "1", "-W", str(max(1, round(zaman_asimi_ms / 1000))), ip]


def yorumla(cikis_kodu, cikti):
    """Ping çıktısından cevap gelip gelmediğini bulur.

    Windows, "hedefe erişilemiyor" cevabında da başarı kodu (0) döndürebilir.
    Bu yüzden koda ek olarak yalnız gerçek cevapta bulunan "TTL=" aranır.
    Çıktı bayt olarak okunur; böylece Windows'un dili sonucu etkilemez.
    """
    if cikis_kodu != 0 or b"ttl=" not in cikti.lower():
        return PingSonucu(False)
    sure = re.search(rb"[=<]\s*(\d+(?:[.,]\d+)?)\s*ms", cikti)
    return PingSonucu(True, float(sure.group(1).replace(b",", b".")) if sure else None)


def ping_at(ip, zaman_asimi_ms=1000):
    """Ping atar. Ping programı hiç çalıştırılamazsa OSError yükselir."""
    try:
        sonuc = subprocess.run(
            komut(ip, zaman_asimi_ms),
            stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL,
            timeout=zaman_asimi_ms / 1000 + 5,
            # Windows'ta her ping için siyah pencere açılmasını engeller.
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )
    except subprocess.TimeoutExpired:
        return PingSonucu(False)
    return yorumla(sonuc.returncode, sonuc.stdout)
