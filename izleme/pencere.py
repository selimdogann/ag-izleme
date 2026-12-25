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

        if not self.ip_var():
            self.cihazlari_goster(ilk=True)
        elif hemen_basla:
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
        s.configure("Kucuk.TButton", padding=(8, 3))
        s.configure("TScrollbar", background="#c4d6d3", troughcolor="#f0f5f4", bordercolor=ZEMIN, arrowcolor=YAZI)
        s.map("TRadiobutton", background=[("active", ZEMIN)])

    def temizle(self):
        for parca in self.govde.winfo_children():
            parca.destroy()
        self.cizgi = None
        self.kok.unbind("<MouseWheel>")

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

    def ip_var(self):
        return any(c.ip for c in self.listeyi_oku()[0])

    def listeyi_oku(self):
        self.uygulama.listeyi_hazirla()
        try:
            return cihazlar.coz(self.uygulama.liste.read_bytes())
        except OSError as hata:
            return [], [f"cihazlar.csv okunamadı: {hata.strerror}."]

    def cihazlari_goster(self, ilk=False):
        """Birimler hazır gelir; kullanıcı yanlarına IP yazar."""
        if ilk or not (self.uygulama.calisiyor and self.cizgi):
            self.cihaz_donus = self.sorulari_goster
            if not ilk:  # Yazılmış ama gönderilmemiş ayarlar kaybolmasın
                self.ayar = {ad: d.get() for ad, d in self.alanlar.items()}
        else:
            self.cihaz_donus = self.durumu_goster
        self.temizle()
        self.baslik["text"] = "IP adreslerini yazın" if ilk else "Cihazlar"
        self.alt["text"] = "IP'si boş kalan birim izlenmez."

        cerceve = tk.Frame(self.govde, bg=ZEMIN)
        cerceve.pack(fill="x")
        self.kaydirma = tk.Canvas(cerceve, bg=ZEMIN, highlightthickness=0)
        self.kaydirma.pack(side="left")
        self.cubuk = ttk.Scrollbar(cerceve, orient="vertical", command=self.kaydirma.yview)
        self.kaydirma.configure(yscrollcommand=self.cubuk.set)
        self.tablo = tk.Frame(self.kaydirma, bg=ZEMIN)
        self.kaydirma.create_window(0, 0, window=self.tablo, anchor="nw")
        for sutun, metin in enumerate(("Birim", "Cihaz (isteğe bağlı)", "IP adresi")):
            tk.Label(self.tablo, text=metin, bg=ZEMIN, fg=SOLUK, font=self.yazi(10)).grid(row=0, column=sutun, sticky="w")
        self.satirlar, self.satir_no = [], 0
        liste, uyarilar = self.listeyi_oku()
        for c in liste or [("", "", "")]:
            self.satir_ekle(*c)

        self.hata = tk.Label(self.govde, text="\n".join(uyarilar[:4]), bg=ZEMIN, fg=KIRMIZI, font=self.yazi(10),
                             anchor="w", justify="left", wraplength=520)
        self.hata.pack(fill="x", pady=(8, 0))
        alt = tk.Frame(self.govde, bg=ZEMIN)
        alt.pack(fill="x", pady=(8, 0))
        ttk.Button(alt, text="Devam" if ilk else "Kaydet", style="Ana.TButton",
                   command=self.cihazlari_kaydet).pack(side="left")
        ttk.Button(alt, text="Yeni birim", command=self.bos_satir).pack(side="left", padx=10)
        if not ilk:
            ttk.Button(alt, text="Vazgeç", command=lambda: self.cihaz_donus()).pack(side="left")
        self.kok.bind("<Return>", self.sonraki_ip)
        self.kok.bind("<MouseWheel>", self.tekerlek)
        self.boyutla()
        bos = next((x for x in self.satirlar if not x["ip"].get()), self.satirlar[0])
        bos["ip_kutusu"].focus_set()

    def satir_ekle(self, bina="", ad="", ip=""):
        self.satir_no += 1
        satir = {"parcalar": []}
        for sutun, (alan, deger, en) in enumerate((("bina", bina, 24), ("ad", ad, 16), ("ip", ip, 16))):
            satir[alan] = tk.StringVar(self.kok, value=deger)
            kutu = ttk.Entry(self.tablo, textvariable=satir[alan], width=en, font=self.yazi(11))
            kutu.grid(row=self.satir_no, column=sutun, padx=(0, 8), pady=2)
            kutu.bind("<FocusIn>", self.gorunur_yap)
            satir[f"{alan}_kutusu"] = kutu
            satir["parcalar"].append(kutu)
        sil = ttk.Button(self.tablo, text="Sil", width=4, style="Kucuk.TButton", takefocus=False, command=lambda: self.satir_sil(satir))
        sil.grid(row=self.satir_no, column=3, pady=2)
        satir["parcalar"].append(sil)
        self.satirlar.append(satir)
        return satir

    def bos_satir(self):
        satir = self.satir_ekle()
        self.boyutla()
        self.kaydirma.yview_moveto(1)
        satir["bina_kutusu"].focus_set()

    def satir_sil(self, satir):
        for parca in satir["parcalar"]:
            parca.destroy()
        self.satirlar.remove(satir)
        self.boyutla()

    def boyutla(self):
        self.kok.update_idletasks()
        en, boy = self.tablo.winfo_reqwidth(), self.tablo.winfo_reqheight()
        en_cok = int(self.kok.winfo_screenheight() * 0.5)
        self.kaydirma.configure(width=en, height=min(boy, en_cok), scrollregion=(0, 0, en, boy))
        if boy > en_cok:
            self.cubuk.pack(side="left", fill="y", padx=(8, 0))
        else:
            self.cubuk.pack_forget()

    def tekerlek(self, olay):
        if self.tablo.winfo_reqheight() > self.kaydirma.winfo_height():
            self.kaydirma.yview_scroll(-1 if olay.delta > 0 else 1, "units")

    def gorunur_yap(self, olay):
        """Tab ile gidilen kutu ekran dışındaysa liste oraya kayar."""
        boy = max(1, self.tablo.winfo_reqheight())
        ust, alt = (o * boy for o in self.kaydirma.yview())
        y = olay.widget.winfo_y()
        if y < ust or y + olay.widget.winfo_height() > alt:
            self.kaydirma.yview_moveto(max(0, y - 40) / boy)

    def sonraki_ip(self, _olay=None):
        """Enter bir sonraki birimin IP kutusuna geçer, sonuncuda kaydeder."""
        odak = self.kok.focus_get()
        sira = next((i for i, x in enumerate(self.satirlar) if odak in x["parcalar"]), None)
        if sira is None:
            return
        if sira + 1 < len(self.satirlar):
            self.satirlar[sira + 1]["ip_kutusu"].focus_set()
        else:
            self.cihazlari_kaydet()

    def cihazlari_kaydet(self):
        liste, hatalar = cihazlar.dogrula([(x["bina"].get(), x["ad"].get(), x["ip"].get()) for x in self.satirlar])
        if not hatalar and not any(c.ip for c in liste):
            hatalar = ["En az bir birimin IP adresini yazın."]
        if hatalar:
            self.hata["text"] = "\n".join(hatalar[:4])
            return
        try:
            cihazlar.kaydet(self.uygulama.liste, liste)
        except OSError:
            self.hata["text"] = "Liste kaydedilemedi. cihazlar.csv başka bir programda açıksa kapatıp yeniden deneyin."
            return
        self.cihaz_donus()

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
