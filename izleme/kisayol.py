"""Masaüstüne kısayol koyar. Ek kitaplık ve PowerShell kullanmadan doğrudan Windows'a sorar."""

import ctypes
import os
import sys
import uuid
from pathlib import Path

from .yollar import EXE, KLASOR

AD = "Ağ İzleme.lnk"


def _guid(metin):
    return (ctypes.c_byte * 16).from_buffer_copy(uuid.UUID(metin).bytes_le)


def masaustu():
    """Masaüstü OneDrive'a taşınmış olabilir; gerçek yerini Windows söyler."""
    yol = ctypes.create_unicode_buffer(260)
    ctypes.oledll.shell32.SHGetFolderPathW(None, 0x10, None, 0, yol)
    return Path(yol.value)


def _yontem(nesne, sira, *turler):
    """COM nesnesinin tablosundaki yöntemi verir. Hata dönerse OSError yükselir."""
    tablo = ctypes.cast(nesne, ctypes.POINTER(ctypes.POINTER(ctypes.c_void_p))).contents
    return lambda *degerler: ctypes.WINFUNCTYPE(ctypes.HRESULT, ctypes.c_void_p, *turler)(tablo[sira])(nesne, *degerler)


def yaz(yol, hedef):
    """IShellLinkW ile .lnk dosyası oluşturur."""
    ole = ctypes.oledll.ole32
    ole.CoInitialize(None)
    try:
        bag, dosya = ctypes.c_void_p(), ctypes.c_void_p()
        ole.CoCreateInstance(_guid("00021401-0000-0000-C000-000000000046"), None, 1,
                             _guid("000214F9-0000-0000-C000-000000000046"), ctypes.byref(bag))
        try:
            _yontem(bag, 20, ctypes.c_wchar_p)(str(hedef))         # SetPath
            _yontem(bag, 9, ctypes.c_wchar_p)(str(hedef.parent))   # SetWorkingDirectory
            _yontem(bag, 0, ctypes.c_void_p, ctypes.c_void_p)(     # QueryInterface: IPersistFile
                ctypes.addressof(_guid_dosya), ctypes.addressof(dosya))
            try:
                _yontem(dosya, 6, ctypes.c_wchar_p, ctypes.c_int)(str(yol), 1)  # Save
            finally:
                _birak(dosya)
        finally:
            _birak(bag)
    finally:
        ole.CoUninitialize()


_guid_dosya = _guid("0000010b-0000-0000-C000-000000000046")


def _birak(nesne):
    tablo = ctypes.cast(nesne, ctypes.POINTER(ctypes.POINTER(ctypes.c_void_p))).contents
    ctypes.WINFUNCTYPE(ctypes.c_ulong, ctypes.c_void_p)(tablo[2])(nesne)  # Release


class Kisayol:
    """Kısayol bu klasör için eklendi mi? Klasör taşınırsa düğme yeniden görünür."""

    def __init__(self, yerel, hedef=Path(sys.executable) if EXE else None):
        self.iz = yerel / "kisayol.txt"
        self.hedef = hedef if os.name == "nt" else None

    def eklenebilir(self):
        try:
            return bool(self.hedef) and not (self.iz.exists() and (masaustu() / AD).exists())
        except OSError:
            return False

    def ekle(self):
        yaz(masaustu() / AD, self.hedef)
        self.iz.write_text(str(KLASOR), encoding="utf-8")
