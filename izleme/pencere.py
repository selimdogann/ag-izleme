"""Program penceresi: açılıştaki sorular, panel bağlantısı ve pop-up bildirimleri."""

import os
import queue
import time
import tkinter as tk
import webbrowser
from tkinter import messagebox, ttk

from . import ayarlar, cihazlar
from .gunluk import log
from .izleyici import gorunen_ad
from .uygulama import PortDolu, dosya_ac, panel_ac

if tk.TkVersion < 8.6:
    raise ImportError("Tk 8.6 gerekli")  # macOS'un kendi Tk 8.5'i donuyor

BANT, BANT_SOLUK, ZEMIN, YAZI, SOLUK = "#0c4f4b", "#b9d8d4", "#ffffff", "#12302e", "#54706e"
YESIL, KIRMIZI, GRI = "#008a5e", "#c8102e", "#a9bfbc"
RENK = {"iyi": YESIL, "kotu": KIRMIZI, "bekle": GRI}
RITIM = [(0, 0), (46, 0), (57, -7), (68, 0), (82, 0), (86, 5), (93, -32), (101, 16), (106, 0),
         (122, 0), (137, -11), (152, 0), (200, 0)]
DUZELME_GOSTERIM_SN = 10


def saat_yaz(zaman):
    bugun = time.strftime("%Y%m%d") == time.strftime("%Y%m%d", time.localtime(zaman))
    return time.strftime("%H:%M" if bugun else "%d.%m %H:%M", time.localtime(zaman))


class Pencere:
    def __init__(self, uygulama, ayar, hemen_basla=False):
        self.uygulama, self.ayar = uygulama, ayar
        self.olaylar = queue.Queue()  # İzleme başka iş parçasında; tkinter'a yalnız buradan geçilir
        self.arizalar, self.duzelenler = {}, {}
        self.popup = self.popup_zamani = None

        self.kok = tk.Tk()
        self.kok.title("Ağ İzleme")
        self.kok.configure(bg=ZEMIN)
        self.kok.resizable(False, False)
        self.kok.protocol("WM_DELETE_WINDOW", self.kapat)
        self.kok.report_callback_exception = self.hata_goster
        self.bicimle()
        self.simge_ciz()

        self.bant = tk.Frame(self.kok, bg=BANT, padx=24, pady=18)
        self.bant.pack(fill="x")
        self.baslik = tk.Label(self.bant, bg=BANT, fg="white", font=self.yazi(17, "bold"), anchor="w")
        self.baslik.pack(fill="x")
        self.alt = tk.Label(self.bant, bg=BANT, fg=BANT_SOLUK, font=self.yazi(10), anchor="w")
        self.alt.pack(fill="x")
        self.govde = tk.Frame(self.kok, bg=ZEMIN, padx=24, pady=18)
        self.govde.pack(fill="both", expand=True)

        if hemen_basla:
            self.basla(ayar)
        else:
            self.sorulari_goster()
        self.kok.after(300, self.yokla)

    # --- Görünüm ---

    def yazi(self, boy, kalinlik="normal"):
        if not hasattr(self, "aile"):
            from tkinter import font
            var = set(font.families(self.kok))
            self.aile = next((a for a in ("Bahnschrift", "DIN Alternate", "Segoe UI") if a in var), "TkDefaultFont")
        return (self.aile, boy, kalinlik)

    def simge_ciz(self):
        """Görev çubuğu simgesi: koyu yeşil zeminde beyaz kalp ritmi."""
        self.simge = tk.PhotoImage(master=self.kok, width=32, height=32)
        self.simge.put(BANT, to=(0, 0, 32, 32))
        noktalar = [(2, 18), (9, 18), (12, 13), (16, 27), (20, 5), (23, 18), (30, 18)]
        for (x1, y1), (x2, y2) in zip(noktalar, noktalar[1:]):
            adim = max(abs(x2 - x1), abs(y2 - y1))
            for i in range(adim + 1):
                x, y = round(x1 + (x2 - x1) * i / adim), round(y1 + (y2 - y1) * i / adim)
                self.simge.put("#ffffff", to=(x, y, min(32, x + 2), min(32, y + 2)))
        self.kok.iconphoto(True, self.simge)

    def bicimle(self):
        s = ttk.Style(self.kok)
        s.theme_use("clam")
        s.configure(".", background=ZEMIN, foreground=YAZI, font=self.yazi(11))
        s.configure("TButton", background="#e6efee", bordercolor="#e6efee", lightcolor="#e6efee",
                    darkcolor="#e6efee", padding=(14, 8), relief="flat")
        s.map("TButton", background=[("active", "#d5e4e2")])
        s.configure("Ana.TButton", background=BANT, foreground="white", bordercolor=BANT,
                    lightcolor=BANT, darkcolor=BANT)
        s.map("Ana.TButton", background=[("active", "#0a403d")], foreground=[("disabled", BANT_SOLUK)])
        s.configure("TEntry", padding=5, bordercolor="#a9bfbc", lightcolor="#a9bfbc")
        s.configure("Treeview", rowheight=int(self.kok.winfo_fpixels("21p")), fieldbackground=ZEMIN, background=ZEMIN, borderwidth=0)
        s.configure("Treeview.Heading", background="#e6efee", foreground=SOLUK, font=self.yazi(10), relief="flat", padding=5)
        s.map("Treeview", background=[("selected", "#cfe3e0")], foreground=[("selected", YAZI)])
        s.map("TRadiobutton", background=[("active", ZEMIN)])

    def temizle(self):
        for parca in self.govde.winfo_children():
            parca.destroy()
        self.cizgi = None

    # --- Sorular ---

    def sorulari_goster(self, hata=""):
        self.temizle()
        self.baslik["text"] = "Ayarlar" if self.uygulama.calisiyor else "İzlemeyi başlatın"
        self.alt["text"] = "Son girdiğiniz değerler hazır gelir."
        self.alanlar = {}
        for satir, soru in enumerate(ayarlar.SORULAR):
            ttk.Label(self.govde, text=soru.metin).grid(row=satir, column=0, sticky="w", pady=6, padx=(0, 36))
            deger = self.ayar[soru.ad]
            kutu = tk.Frame(self.govde, bg=ZEMIN)
            kutu.grid(row=satir, column=1, sticky="w")
            if isinstance(soru.varsayilan, bool):
                degisken = tk.BooleanVar(self.kok, value=deger)
                for metin, secim in (("Evet", True), ("Hayır", False)):
                    ttk.Radiobutton(kutu, text=metin, value=secim, variable=degisken).pack(side="left", padx=(0, 14))
            else:
                degisken = tk.StringVar(self.kok, value=str(deger))
                giris = ttk.Entry(kutu, textvariable=degisken, width=7, justify="right", font=self.yazi(11))
                giris.pack(side="left")
                ttk.Label(kutu, text=soru.birim, foreground=SOLUK).pack(side="left", padx=8)
            self.alanlar[soru.ad] = degisken
        satir = len(ayarlar.SORULAR)
        self.hata = tk.Label(self.govde, text=hata, bg=ZEMIN, fg=KIRMIZI, font=self.yazi(10),
                             justify="left", wraplength=400, anchor="w")
        if hata:
            self.hata.grid(row=satir, column=0, columnspan=2, sticky="w", pady=(8, 0))
        alt = tk.Frame(self.govde, bg=ZEMIN)
        alt.grid(row=satir + 1, column=0, columnspan=2, sticky="w", pady=(16, 0))
        metin = "Kaydet ve yeniden başlat" if self.uygulama.calisiyor else "Başlat"
        ttk.Button(alt, text=metin, style="Ana.TButton", command=self.formu_gonder).pack(side="left")
        ttk.Button(alt, text="Cihazlar", command=self.cihazlari_goster).pack(side="left", padx=(10, 0))
        if self.uygulama.calisiyor:
            ttk.Button(alt, text="Vazgeç", command=self.durumu_goster).pack(side="left", padx=10)
        self.kok.bind("<Return>", lambda _: self.formu_gonder())

    def formu_gonder(self):
        ayar, hatalar = ayarlar.dogrula({ad: d.get() for ad, d in self.alanlar.items()})
        if hatalar:
            self.hata["text"] = "\n".join(hatalar)
            self.hata.grid(row=len(ayarlar.SORULAR), column=0, columnspan=2, sticky="w", pady=(8, 0))
            return
        ayarlar.yaz(self.uygulama.ayar_dosyasi, ayar)
        self.basla(ayar)

    def basla(self, ayar):
        self.ayar = ayar
        self.arizalar.clear()
        self.duzelenler.clear()
        self.popup_kapat()
        try:
            self.uygulama.baslat(ayar, self.olaylar.put)
        except PortDolu as hata:
            self.sorulari_goster(str(hata))
            return
        self.durumu_goster()
        if ayar["panel_ac"]:
            panel_ac(self.uygulama.adres)

    # --- Çalışırken ---

    def durumu_goster(self):
        self.temizle()
        self.kok.unbind("<Return>")
        self.cizgi = tk.Canvas(self.govde, width=430, height=64, bg=ZEMIN, highlightthickness=0)
        self.cizgi.pack(anchor="w", pady=(0, 10))
        self.son_renk = None
        ttk.Button(self.govde, text="Paneli aç", style="Ana.TButton",
                   command=lambda: panel_ac(self.uygulama.adres)).pack(fill="x", pady=(0, 14))
        self.baglanti("Bu bilgisayar", self.uygulama.adres)
        if self.uygulama.departman:
            self.baglanti("Departman", self.uygulama.departman)
        alt = tk.Frame(self.govde, bg=ZEMIN)
        alt.pack(fill="x", pady=(16, 0))
        for metin, is_ in (("Kesinti raporu", self.raporu_ac),
                           ("Cihazlar", self.cihazlari_goster),
                           ("Ayarlar", self.sorulari_goster)):
            ttk.Button(alt, text=metin, command=is_).pack(side="left", padx=(0, 10))
        self.durumu_yenile()

    def baglanti(self, ad, adres):
        satir = tk.Frame(self.govde, bg=ZEMIN)
        satir.pack(fill="x", pady=4)
        yazilar = tk.Frame(satir, bg=ZEMIN)
        yazilar.pack(side="left")
        tk.Label(yazilar, text=ad, bg=ZEMIN, fg=SOLUK, font=self.yazi(10), anchor="w").pack(fill="x")
        tk.Label(yazilar, text=adres, bg=ZEMIN, fg=YAZI, font=self.yazi(12), anchor="w").pack(fill="x")
        ttk.Button(satir, text="Tarayıcıda aç", command=lambda: webbrowser.open(adres)).pack(side="right")
        kopyala = ttk.Button(satir, text="Kopyala", width=10)
        kopyala.configure(command=lambda: self.kopyala(adres, kopyala))
        kopyala.pack(side="right", padx=8)

    def kopyala(self, adres, dugme):
        self.kok.clipboard_clear()
        self.kok.clipboard_append(adres)
        dugme["text"] = "Kopyalandı"
        self.kok.after(1500, lambda: dugme.winfo_exists() and dugme.configure(text="Kopyala"))

    def raporu_ac(self):
        try:
            dosya_ac(self.uygulama.rapor_yaz())
        except PermissionError:
            messagebox.showwarning("Kesinti raporu", "Rapor şu an Excel'de açık. Kapatıp yeniden deneyin.")

    def durumu_yenile(self):
        if not self.cizgi:
            return
        metin, renk = self.uygulama.durum()
        self.baslik["text"] = metin
        self.alt["text"] = f"Her {self.ayar['aralik']} saniyede bir kontrol ediliyor. Bu pencere açık kalmalı."
        if renk != self.son_renk:
            self.son_renk = renk
            self.cizgi.delete("all")
            noktalar = [(0, 40), (430, 40)]
            if renk == "iyi":
                noktalar = [(x + kayma, 40 + y) for kayma in (0, 200, 400) for x, y in RITIM if x + kayma <= 446]
            self.cizgi.create_line(*[k for n in noktalar for k in n], fill=RENK[renk], width=3, joinstyle="round")

    # --- Cihaz listesi ---

    def cihazlari_goster(self):
        # Sorular ekranında yazılmış ama henüz gönderilmemiş değerler kaybolmasın.
        geri = self.durumu_goster if self.uygulama.calisiyor and self.cizgi else self.sorulari_goster
        if geri == self.sorulari_goster:
            self.ayar = {ad: d.get() for ad, d in self.alanlar.items()}
        self.temizle()
        self.kok.unbind("<Return>")
        self.baslik["text"] = "Cihazlar"
        self.alt["text"] = "Eklediğiniz cihaz hemen izlenmeye başlar."
        self.uygulama.listeyi_hazirla()
        self.tablo = ttk.Treeview(self.govde, columns=("bina", "ad", "ip"), show="headings", height=10, selectmode="browse")
        for ad, baslik, en in (("bina", "Birim", 210), ("ad", "Cihaz", 130), ("ip", "IP adresi", 130)):
            self.tablo.heading(ad, text=baslik, anchor="w")
            self.tablo.column(ad, width=en, anchor="w")
        self.tablo.grid(row=0, column=0, columnspan=4, sticky="ew")
        self.yeni = {}
        for sutun, (ad, baslik, en) in enumerate((("bina", "Birim", 20), ("ad", "Cihaz (isteğe bağlı)", 15), ("ip", "IP adresi", 15))):
            ttk.Label(self.govde, text=baslik, foreground=SOLUK, font=self.yazi(10)).grid(row=1, column=sutun, sticky="w", pady=(14, 2))
            self.yeni[ad] = tk.StringVar(self.kok)
            ttk.Entry(self.govde, textvariable=self.yeni[ad], width=en, font=self.yazi(11)).grid(row=2, column=sutun, sticky="ew", padx=(0, 8))
        ttk.Button(self.govde, text="Ekle", style="Ana.TButton", command=self.cihaz_ekle).grid(row=2, column=3)
        self.hata = tk.Label(self.govde, bg=ZEMIN, fg=KIRMIZI, font=self.yazi(10), anchor="w", justify="left", wraplength=460)
        self.hata.grid(row=3, column=0, columnspan=4, sticky="w", pady=(6, 0))
        alt = tk.Frame(self.govde, bg=ZEMIN)
        alt.grid(row=4, column=0, columnspan=4, sticky="w", pady=(8, 0))
        ttk.Button(alt, text="Geri", command=geri).pack(side="left")
        ttk.Button(alt, text="Seçileni sil", command=self.cihaz_sil).pack(side="left", padx=10)
        self.kok.bind("<Return>", lambda _: self.cihaz_ekle())
        self.tabloyu_doldur()

    def listeyi_oku(self):
        try:
            return cihazlar.coz(self.uygulama.liste.read_bytes())
        except OSError as hata:
            return None, [f"cihazlar.csv okunamadı: {hata.strerror}."]

    def tabloyu_doldur(self):
        liste, uyarilar = self.listeyi_oku()
        self.tablo.delete(*self.tablo.get_children())
        for i, c in enumerate(liste or []):
            self.tablo.insert("", "end", iid=str(i), values=(c.bina, c.ad, c.ip or "girilmedi"))
        self.hata["text"] = "\n".join(uyarilar[:3])

    def listeyi_kaydet(self, liste):
        try:
            cihazlar.kaydet(self.uygulama.liste, liste)
        except OSError:
            self.hata["text"] = "Liste kaydedilemedi. cihazlar.csv Excel'de açıksa kapatıp yeniden deneyin."
            return False
        self.tabloyu_doldur()
        return True

    def cihaz_ekle(self):
        liste, uyarilar = self.listeyi_oku()
        if liste is None:
            self.hata["text"] = uyarilar[0]
            return
        liste, hata = cihazlar.ekle(liste, *(self.yeni[a].get() for a in ("bina", "ad", "ip")))
        if hata:
            self.hata["text"] = hata
        elif self.listeyi_kaydet(liste):
            for d in self.yeni.values():
                d.set("")
            self.tablo.see(self.tablo.get_children()[-1])

    def cihaz_sil(self):
        secili = self.tablo.selection()
        liste, _ = self.listeyi_oku()
        if not secili or not liste:
            self.hata["text"] = "Önce listeden bir cihaz seçin."
            return
        c = liste[int(secili[0])]
        if messagebox.askokcancel("Cihazı sil", f"{gorunen_ad(c)} artık izlenmeyecek. Silinsin mi?"):
            self.listeyi_kaydet([x for x in liste if x != c])

    # --- Bildirimler ---

    def yokla(self):
        try:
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
                    if self.ayar["duzelince"]:
                        self.duzelenler[ip] = (ad, f"{max(1, round((olay.bitti - olay.basladi) / 60))} dakika sürdü")
                    yeni_duzelme = True
            if yeni_ariza and self.ayar["ses"]:
                self.ses_cal()
            if yeni_ariza or yeni_duzelme:
                if self.ayar["popup"]:
                    self.popup_goster()
                else:
                    self.arizalar.clear()
                    self.duzelenler.clear()
            elif self.popup and not self.arizalar and time.monotonic() - self.popup_zamani > DUZELME_GOSTERIM_SN:
                self.popup_tamam()
            self.durumu_yenile()
        finally:
            self.kok.after(700, self.yokla)

    def ses_cal(self):
        if os.name == "nt":
            import winsound
            winsound.MessageBeep(winsound.MB_ICONHAND)
        else:
            self.kok.bell()

    def popup_goster(self):
        """Bütün haberler tek pencerede toplanır; ağ kesilince ekran pencereyle dolmaz."""
        self.popup_kapat()
        if not self.arizalar and not self.duzelenler:
            return
        p = self.popup = tk.Toplevel(self.kok, bg=ZEMIN, highlightthickness=1, highlightbackground="#8aa5a2")
        p.withdraw()
        p.overrideredirect(True)
        p.attributes("-topmost", True)
        self.popup_zamani = time.monotonic()
        if self.arizalar:
            tek = len(self.arizalar) == 1
            baslik = "Cihaz cevap vermiyor" if tek else f"{len(self.arizalar)} cihaz cevap vermiyor"
            self.popup_bolum(baslik, KIRMIZI, self.arizalar)
            if self.uygulama.durum()[0] == "Hiçbir cihaz cevap vermiyor":
                tk.Label(p, text="Hiçbir cihaza ulaşılamıyor. Önce bu bilgisayarın ağ bağlantısını kontrol edin.",
                         bg=ZEMIN, fg=YAZI, font=self.yazi(10), wraplength=320, justify="left",
                         anchor="w").pack(fill="x", padx=16, pady=(0, 6))
        if self.duzelenler:
            self.popup_bolum("Yeniden çalışıyor", YESIL, self.duzelenler)
        alt = tk.Frame(p, bg=ZEMIN)
        alt.pack(fill="x", padx=16, pady=(6, 14))
        ttk.Button(alt, text="Paneli aç", style="Ana.TButton",
                   command=lambda: (panel_ac(self.uygulama.adres), self.popup_tamam())).pack(side="left")
        ttk.Button(alt, text="Tamam", command=self.popup_tamam).pack(side="left", padx=8)
        p.update_idletasks()
        en, boy = max(360, p.winfo_reqwidth()), p.winfo_reqheight()
        p.geometry(f"{en}x{boy}+{p.winfo_screenwidth() - en - 24}+{p.winfo_screenheight() - boy - 72}")
        p.deiconify()
        p.lift()

    def popup_bolum(self, baslik, renk, satirlar):
        tk.Label(self.popup, text=baslik, bg=renk, fg="white", font=self.yazi(13, "bold"),
                 anchor="w", padx=16, pady=9).pack(fill="x")
        kutu = tk.Frame(self.popup, bg=ZEMIN)
        kutu.pack(fill="x", padx=16, pady=8)
        kutu.columnconfigure(0, weight=1)
        for i, (ad, ek) in enumerate(list(satirlar.values())[:6]):
            tk.Label(kutu, text=ad, bg=ZEMIN, fg=YAZI, font=self.yazi(11), anchor="w").grid(row=i, column=0, sticky="w", pady=2)
            tk.Label(kutu, text=ek, bg=ZEMIN, fg=SOLUK, font=self.yazi(10)).grid(row=i, column=1, sticky="e", padx=(20, 0))
        if len(satirlar) > 6:
            tk.Label(kutu, text=f"ve {len(satirlar) - 6} cihaz daha", bg=ZEMIN, fg=SOLUK,
                     font=self.yazi(10)).grid(row=6, column=0, sticky="w")

    def popup_kapat(self):
        if self.popup:
            self.popup.destroy()
            self.popup = None

    def popup_tamam(self):
        self.arizalar.clear()
        self.duzelenler.clear()
        self.popup_kapat()

    # --- Kapanış ve hata ---

    def kapat(self):
        if self.uygulama.calisiyor and not messagebox.askokcancel(
                "Ağ İzleme", "Program kapanırsa izleme durur ve panel açılmaz. Kapatılsın mı?"):
            return
        self.uygulama.durdur()
        self.kok.destroy()

    def hata_goster(self, tur, hata, iz):
        log.error("Pencere hatası", exc_info=(tur, hata, iz))
        messagebox.showerror("Ağ İzleme", f"Beklenmeyen bir hata oluştu: {hata}")


def calistir(uygulama, ayar, hemen_basla):
    if os.name == "nt":
        import ctypes
        try:
            ctypes.windll.shcore.SetProcessDpiAwareness(1)  # Yazılar bulanık görünmesin
        except (AttributeError, OSError):
            pass
    Pencere(uygulama, ayar, hemen_basla).kok.mainloop()
