"""Arıza ve düzelme bildirimleri: ekranın sağ altında açılan pencere ve uyarı sesi."""

import os
import queue
import time
import tkinter as tk
from tkinter import ttk

from .gorunum import KIRMIZI, SOLUK, YAZI, YESIL, ZEMIN, bicimle, netlestir, yazi
from .gunluk import log
from .izleyici import CALISMIYOR, gorunen_ad

DUZELME_GOSTERIM_SN = 10


def saat_yaz(zaman):
    bugun = time.strftime("%Y%m%d") == time.strftime("%Y%m%d", time.localtime(zaman))
    return time.strftime("%H:%M" if bugun else "%d.%m %H:%M", time.localtime(zaman))


class Bildirim:
    def __init__(self, izleyici):
        self.izleyici = izleyici
        self.olaylar = queue.Queue()  # İzleme başka iş parçasında; tkinter'a yalnız buradan geçilir
        izleyici.bildir = self.olaylar.put
        self.arizalar, self.duzelenler = {}, {}
        self.popup = self.popup_zamani = None
        netlestir()
        self.kok = tk.Tk()
        self.kok.withdraw()  # Kendi penceresi yok, yalnız bildirim açar
        self.kok.report_callback_exception = lambda *hata: log.error("Bildirim hatası", exc_info=hata)
        bicimle(self.kok)

    def calis(self, kapandi_mi):
        def yokla():
            if kapandi_mi():
                self.kok.destroy()
                return
            self.kok.after(700, yokla)
            self.isle()
        yokla()
        self.kok.mainloop()

    def isle(self):
        ayar = self.izleyici.ayar
        yeni_ariza = yeni_duzelme = False
        while True:
            try:
                olay = self.olaylar.get_nowait()
            except queue.Empty:
                break
            ad, ip = gorunen_ad(olay.cihaz), olay.cihaz.ip
            log.info("Bildirim: %s %s.", ad, "cevap vermiyor" if olay.bitti is None else "düzeldi")
            if olay.bitti is None:
                self.arizalar[ip] = (ad, f"{saat_yaz(olay.basladi)} başladı")
                yeni_ariza = True
            else:
                self.arizalar.pop(ip, None)
                if ayar["duzelince"]:
                    self.duzelenler[ip] = (ad, f"{max(1, round((olay.bitti - olay.basladi) / 60))} dakika sürdü")
                yeni_duzelme = True
        if yeni_ariza and ayar["ses"]:
            self.ses_cal()
        if yeni_ariza or yeni_duzelme:
            if ayar["popup"]:
                self.goster()
            else:
                self.tamam()
        elif self.popup and not self.arizalar and time.monotonic() - self.popup_zamani > DUZELME_GOSTERIM_SN:
            self.tamam()

    def ses_cal(self):
        if os.name == "nt":
            import winsound
            winsound.MessageBeep(winsound.MB_ICONHAND)
        else:
            self.kok.bell()

    def hepsi_kapali(self):
        durumlar = [d.durum for d in list(self.izleyici.durumlar.values())]
        return len(durumlar) > 1 and all(d == CALISMIYOR for d in durumlar)

    def goster(self):
        """Bütün haberler tek pencerede toplanır; ağ kesilince ekran pencereyle dolmaz."""
        self.kapat()
        if not self.arizalar and not self.duzelenler:
            return
        p = self.popup = tk.Toplevel(self.kok, bg=ZEMIN, highlightthickness=1, highlightbackground="#8aa5a2")
        p.withdraw()
        p.overrideredirect(True)
        p.attributes("-topmost", True)
        self.popup_zamani = time.monotonic()
        if self.arizalar:
            adet = len(self.arizalar)
            self.bolum("Cihaz cevap vermiyor" if adet == 1 else f"{adet} cihaz cevap vermiyor", KIRMIZI, self.arizalar)
            if self.hepsi_kapali():
                tk.Label(p, text="Hiçbir cihaza ulaşılamıyor. Önce bu bilgisayarın ağ bağlantısını kontrol edin.",
                         bg=ZEMIN, fg=YAZI, font=yazi(self.kok, 10), wraplength=320, justify="left",
                         anchor="w").pack(fill="x", padx=16, pady=(0, 6))
        if self.duzelenler:
            self.bolum("Yeniden çalışıyor", YESIL, self.duzelenler)
        ttk.Button(p, text="Tamam", style="Ana.TButton", command=self.tamam).pack(anchor="w", padx=16, pady=(6, 14))
        p.update_idletasks()
        en, boy = max(360, p.winfo_reqwidth()), p.winfo_reqheight()
        p.geometry(f"{en}x{boy}+{p.winfo_screenwidth() - en - 24}+{p.winfo_screenheight() - boy - 72}")
        p.deiconify()
        p.lift()

    def bolum(self, baslik, renk, satirlar):
        tk.Label(self.popup, text=baslik, bg=renk, fg="white", font=yazi(self.kok, 13, "bold"),
                 anchor="w", padx=16, pady=9).pack(fill="x")
        kutu = tk.Frame(self.popup, bg=ZEMIN)
        kutu.pack(fill="x", padx=16, pady=8)
        kutu.columnconfigure(0, weight=1)
        for i, (ad, ek) in enumerate(list(satirlar.values())[:6]):
            tk.Label(kutu, text=ad, bg=ZEMIN, fg=YAZI, font=yazi(self.kok, 11), anchor="w").grid(row=i, column=0, sticky="w", pady=2)
            tk.Label(kutu, text=ek, bg=ZEMIN, fg=SOLUK, font=yazi(self.kok, 10)).grid(row=i, column=1, sticky="e", padx=(20, 0))
        if len(satirlar) > 6:
            tk.Label(kutu, text=f"ve {len(satirlar) - 6} cihaz daha", bg=ZEMIN, fg=SOLUK,
                     font=yazi(self.kok, 10)).grid(row=6, column=0, sticky="w")

    def kapat(self):
        if self.popup:
            self.popup.destroy()
            self.popup = None

    def tamam(self):
        self.arizalar.clear()
        self.duzelenler.clear()
        self.kapat()
