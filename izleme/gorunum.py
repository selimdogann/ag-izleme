"""Program pencerelerinin ortak renkleri, yazı tipi ve düğme biçimleri."""

import os
import tkinter as tk
from tkinter import font, ttk

if tk.TkVersion < 8.6:
    raise ImportError("Tk 8.6 gerekli")  # macOS'un kendi Tk 8.5'i donuyor

BANT, BANT_SOLUK, ZEMIN, YAZI, SOLUK = "#0c4f4b", "#b9d8d4", "#ffffff", "#12302e", "#54706e"
YESIL, KIRMIZI = "#008a5e", "#c8102e"


def netlestir():
    """Yazılar büyütülmüş ekranda bulanık görünmesin."""
    if os.name == "nt":
        import ctypes
        try:
            ctypes.windll.shcore.SetProcessDpiAwareness(1)
        except (AttributeError, OSError):
            pass


def yazi(kok, boy, kalinlik="normal"):
    if not hasattr(kok, "yazi_ailesi"):
        var = set(font.families(kok))
        kok.yazi_ailesi = next((a for a in ("Bahnschrift", "DIN Alternate", "Segoe UI") if a in var), "TkDefaultFont")
    return (kok.yazi_ailesi, boy, kalinlik)


def bicimle(kok):
    s = ttk.Style(kok)
    s.theme_use("clam")
    s.configure(".", background=ZEMIN, foreground=YAZI, font=yazi(kok, 11))
    s.configure("TButton", background="#e6efee", bordercolor="#e6efee", lightcolor="#e6efee",
                darkcolor="#e6efee", padding=(14, 8), relief="flat")
    s.map("TButton", background=[("active", "#d5e4e2")])
    s.configure("Ana.TButton", background=BANT, foreground="white", bordercolor=BANT, lightcolor=BANT, darkcolor=BANT)
    s.map("Ana.TButton", background=[("active", "#0a403d")], foreground=[("disabled", BANT_SOLUK)])
    s.configure("TEntry", padding=5, bordercolor="#a9bfbc", lightcolor="#a9bfbc")
    s.configure("Kucuk.TButton", padding=(8, 3))
    s.configure("TScrollbar", background="#c4d6d3", troughcolor="#f0f5f4", bordercolor=ZEMIN, arrowcolor=YAZI)
    for tur in ("TRadiobutton", "TCheckbutton"):
        s.configure(tur, indicatorsize=16)
        s.map(tur, background=[("active", ZEMIN)])
    s.configure("TNotebook", background=ZEMIN, bordercolor="#d9e6e4", lightcolor=ZEMIN, darkcolor=ZEMIN, tabmargins=(0, 0, 0, 0))
    s.configure("TNotebook.Tab", background="#e6efee", foreground=SOLUK, padding=(18, 8), bordercolor="#d9e6e4", lightcolor="#e6efee")
    s.map("TNotebook.Tab", background=[("selected", ZEMIN)], foreground=[("selected", YAZI)], lightcolor=[("selected", ZEMIN)])


def simge_ciz(kok):
    """Görev çubuğu simgesi: koyu yeşil zeminde beyaz kalp ritmi."""
    kok.simge = tk.PhotoImage(master=kok, width=32, height=32)
    kok.simge.put(BANT, to=(0, 0, 32, 32))
    noktalar = [(2, 18), (9, 18), (12, 13), (16, 27), (20, 5), (23, 18), (30, 18)]
    for (x1, y1), (x2, y2) in zip(noktalar, noktalar[1:]):
        adim = max(abs(x2 - x1), abs(y2 - y1))
        for i in range(adim + 1):
            x, y = round(x1 + (x2 - x1) * i / adim), round(y1 + (y2 - y1) * i / adim)
            kok.simge.put("#ffffff", to=(x, y, min(32, x + 2), min(32, y + 2)))
    kok.iconphoto(True, kok.simge)
