"""Programın kullandığı klasörler."""

import hashlib
import os
import sys
from pathlib import Path

EXE = getattr(sys, "frozen", False)
# Ortak klasör: exe'lerin ve config.ini'nin durduğu yer.
KLASOR = Path(os.path.abspath(sys.executable)).parent if EXE else Path(__file__).resolve().parent.parent


def yerel_klasor(klasor=KLASOR):
    """Log ve kesinti kayıtlarının yeri. Ortak klasöre yazılmaz: birimler onu salt okunur görür."""
    kok = Path(os.environ.get("LOCALAPPDATA") or Path.home() / ".local" / "share")
    ad = hashlib.sha256(str(klasor).lower().encode("utf-8")).hexdigest()[:10]  # Her klasörün kaydı ayrı
    return kok / "AgIzleme" / ad
