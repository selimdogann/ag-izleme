"""python -m izleme ekranı, python -m izleme ayarlar ayar programını açar."""

import sys

if "ayarlar" in sys.argv[1:]:
    from .ayar_penceresi import calistir
else:
    from .ekran import calistir

calistir()
