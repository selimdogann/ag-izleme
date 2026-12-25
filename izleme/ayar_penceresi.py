"""Bilgi İşlem'in programı: izlenecek birimleri ve ayarları seçer, config.ini'ye yazar."""

import os
import subprocess
import sys
import tkinter as tk
from tkinter import messagebox, ttk

from . import config
from .cihazlar import dogrula
from .gorunum import BANT, BANT_SOLUK, KIRMIZI, SOLUK, YESIL, ZEMIN, bicimle, netlestir, simge_ciz, yazi
from .rapor import rapor_yaz
from .yollar import EXE, KLASOR, yerel_klasor


class AyarPenceresi:
    def __init__(self, klasor=KLASOR):
        self.klasor, self.yol = klasor, klasor / config.DOSYA
        netlestir()
        self.kok = tk.Tk()
        self.kok.title("Ağ İzleme Ayarları")
        self.kok.configure(bg=ZEMIN)
        self.kok.resizable(False, False)
        self.kok.protocol("WM_DELETE_WINDOW", self.kapat)
        self.kok.report_callback_exception = lambda _tur, hata, _iz: messagebox.showerror(
            "Ağ İzleme Ayarları", f"Beklenmeyen bir hata oluştu: {hata}")
        bicimle(self.kok)
        simge_ciz(self.kok)

        bant = tk.Frame(self.kok, bg=BANT, padx=24, pady=14)
        bant.pack(fill="x")
        tk.Label(bant, text="Ağ İzleme Ayarları", bg=BANT, fg="white", font=yazi(self.kok, 17, "bold"), anchor="w").pack(fill="x")
        tk.Label(bant, text="İşareti kaldırılan ya da IP'si boş olan birim ekranda görünmez.", bg=BANT, fg=BANT_SOLUK,
                 font=yazi(self.kok, 10), anchor="w").pack(fill="x")

        self.sekmeler = ttk.Notebook(self.kok)
        self.sekmeler.pack(fill="both", expand=True, padx=24, pady=(14, 0))
        self.birimler = tk.Frame(self.sekmeler, bg=ZEMIN, padx=14, pady=12)
        self.ayarlar = tk.Frame(self.sekmeler, bg=ZEMIN, padx=14, pady=12)
        self.sekmeler.add(self.birimler, text="Birimler")
        self.sekmeler.add(self.ayarlar, text="Ayarlar")

        self.mesaj = tk.Label(self.kok, bg=ZEMIN, font=yazi(self.kok, 10), anchor="w", justify="left", wraplength=600)
        self.mesaj.pack(fill="x", padx=24, pady=(8, 0))
        alt = tk.Frame(self.kok, bg=ZEMIN)
        alt.pack(fill="x", padx=24, pady=(8, 16))
        ttk.Button(alt, text="Kaydet", style="Ana.TButton", command=self.kaydet).pack(side="left")
        ttk.Button(alt, text="Ekranı aç", command=self.ekrani_ac).pack(side="left", padx=10)
        ttk.Button(alt, text="Kesinti raporu", command=self.raporu_ac).pack(side="left")

        self.kok.bind("<Return>", self.sonraki_ip)
        self.kok.bind("<MouseWheel>", self.tekerlek)
        self.yukle()
        self.yerlestir()

    def yerlestir(self):
        """Düğmeler görev çubuğunun altında kalmasın diye pencere ekrana ortalanır."""
        self.kok.update_idletasks()
        x = (self.kok.winfo_screenwidth() - self.kok.winfo_reqwidth()) // 2
        y = (self.kok.winfo_screenheight() - self.kok.winfo_reqheight() - 90) // 2  # Başlık ve görev çubuğu payı
        self.kok.geometry(f"+{max(0, x)}+{max(0, y)}")

    def yukle(self):
        try:
            c = config.oku(self.yol)
        except FileNotFoundError:
            c = config.baslangic(self.klasor)
        except OSError as hata:
            c = config.baslangic(self.klasor)
            c.uyarilar.insert(0, f"config.ini okunamadı: {hata.strerror}.")
        self.birimleri_kur(c.cihazlar)
        self.ayarlari_kur(c.ayar)
        self.kayitli = self.girilen()
        self.mesaj_yaz(c.uyarilar)

    def mesaj_yaz(self, satirlar, renk=KIRMIZI):
        self.mesaj.configure(text="\n".join(satirlar[:2]), fg=renk)

    def girilen(self):
        return ([(x["bina"].get(), x["ad"].get(), x["ip"].get(), x["izle"].get()) for x in self.satirlar],
                {ad: d.get() for ad, d in self.alanlar.items()})

    # --- Ayarlar sekmesi ---

    def ayarlari_kur(self, ayar):
        self.alanlar = {}
        for satir, soru in enumerate(config.SORULAR):
            ttk.Label(self.ayarlar, text=soru.metin).grid(row=satir, column=0, sticky="w", pady=7, padx=(0, 36))
            kutu = tk.Frame(self.ayarlar, bg=ZEMIN)
            kutu.grid(row=satir, column=1, sticky="w")
            if isinstance(soru.varsayilan, bool):
                degisken = tk.BooleanVar(self.kok, value=ayar[soru.ad])
                for metin, secim in (("Evet", True), ("Hayır", False)):
                    ttk.Radiobutton(kutu, text=metin, value=secim, variable=degisken).pack(side="left", padx=(0, 14))
            else:
                degisken = tk.StringVar(self.kok, value=str(ayar[soru.ad]))
                ttk.Entry(kutu, textvariable=degisken, width=7, justify="right", font=yazi(self.kok, 11)).pack(side="left")
                ttk.Label(kutu, text=soru.birim, foreground=SOLUK).pack(side="left", padx=8)
            self.alanlar[soru.ad] = degisken

    # --- Birimler sekmesi ---

    def birimleri_kur(self, liste):
        cerceve = tk.Frame(self.birimler, bg=ZEMIN)
        cerceve.pack(fill="x")
        self.kaydirma = tk.Canvas(cerceve, bg=ZEMIN, highlightthickness=0)
        self.kaydirma.pack(side="left")
        self.cubuk = ttk.Scrollbar(cerceve, orient="vertical", command=self.kaydirma.yview)
        self.kaydirma.configure(yscrollcommand=self.cubuk.set)
        self.tablo = tk.Frame(self.kaydirma, bg=ZEMIN)
        self.kaydirma.create_window(0, 0, window=self.tablo, anchor="nw")
        for sutun, metin in enumerate(("İzle", "Birim", "Cihaz (isteğe bağlı)", "IP adresi")):
            tk.Label(self.tablo, text=metin, bg=ZEMIN, fg=SOLUK, font=yazi(self.kok, 10)).grid(row=0, column=sutun, sticky="w")
        self.satirlar, self.satir_no = [], 0
        for c in liste:
            self.satir_ekle(*c)
        ttk.Button(self.birimler, text="Yeni birim", style="Kucuk.TButton", command=self.bos_satir).pack(anchor="w", pady=(8, 0))
        self.boyutla()
        bos = next((x for x in self.satirlar if not x["ip"].get()), None)
        if bos:
            bos["ip_kutusu"].focus_set()

    def satir_ekle(self, bina="", ad="", ip="", izle=True):
        self.satir_no += 1
        satir = {"izle": tk.BooleanVar(self.kok, value=izle)}
        # ttk'nin bu temadaki işareti çarpıdır ve "izleme" gibi okunur; klasik kutu tik gösterir.
        isaret = tk.Checkbutton(self.tablo, variable=satir["izle"], takefocus=False, bg=ZEMIN, activebackground=ZEMIN)
        isaret.grid(row=self.satir_no, column=0, padx=(4, 8))
        satir["parcalar"] = [isaret]
        for sutun, (alan, deger, en) in enumerate((("bina", bina, 24), ("ad", ad, 16), ("ip", ip, 16)), 1):
            satir[alan] = tk.StringVar(self.kok, value=deger)
            kutu = ttk.Entry(self.tablo, textvariable=satir[alan], width=en, font=yazi(self.kok, 11))
            kutu.grid(row=self.satir_no, column=sutun, padx=(0, 8), pady=2)
            kutu.bind("<FocusIn>", self.gorunur_yap)
            satir[f"{alan}_kutusu"] = kutu
            satir["parcalar"].append(kutu)
        sil = ttk.Button(self.tablo, text="Sil", width=4, style="Kucuk.TButton", takefocus=False,
                         command=lambda: self.satir_sil(satir))
        sil.grid(row=self.satir_no, column=4, pady=2)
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
        en_cok = int(self.kok.winfo_screenheight() * 0.46)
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
        """Enter bir sonraki birimin IP kutusuna geçer."""
        odak = self.kok.focus_get()
        sira = next((i for i, x in enumerate(self.satirlar) if odak in x["parcalar"]), None)
        if sira is not None and sira + 1 < len(self.satirlar):
            self.satirlar[sira + 1]["ip_kutusu"].focus_set()

    # --- Düğmeler ---

    def kaydet(self):
        satirlar, alanlar = self.girilen()
        cihazlar, hatalar = dogrula(satirlar)
        if not hatalar and not any(c.ip and c.izle for c in cihazlar):
            hatalar = ["En az bir birimin IP adresini yazın ve İzle işaretini koyun."]
        if hatalar:
            self.sekmeler.select(self.birimler)
        ayar, ayar_hatalari = config.ayar_dogrula(alanlar)
        if ayar_hatalari and not hatalar:
            self.sekmeler.select(self.ayarlar)
        if hatalar or ayar_hatalari:
            self.mesaj_yaz(hatalar + ayar_hatalari)
            return False
        try:
            config.yaz(self.yol, ayar, cihazlar)
        except OSError:
            self.mesaj_yaz(["Kaydedilemedi. Bu klasöre yazma izniniz olmayabilir ya da config.ini başka bir programda açık."])
            return False
        self.kayitli = self.girilen()
        self.mesaj_yaz(["Kaydedildi. Bu klasörden açılmış ekranlar kendiliğinden güncellenir."], YESIL)
        return True

    def ekrani_ac(self):
        if self.girilen() != self.kayitli or not self.yol.exists():
            if not self.kaydet():
                return
        komut = [str(self.klasor / "AgIzleme.exe")] if EXE else [sys.executable, "-m", "izleme"]
        try:
            # Yeni program kendi dosyalarını açsın, bu programınkileri kullanmasın.
            subprocess.Popen(komut, env={**os.environ, "PYINSTALLER_RESET_ENVIRONMENT": "1"})
        except OSError:
            self.mesaj_yaz(["AgIzleme.exe açılamadı. Ayarlar.exe ile aynı klasörde olmalı."])

    def raporu_ac(self):
        try:
            yol = rapor_yaz(yerel_klasor(self.klasor))
        except FileNotFoundError:
            self.mesaj_yaz(["Bu bilgisayarda kayıtlı kesinti yok. Rapor, ekranın açık olduğu bilgisayarın kayıtlarından hazırlanır."])
        except PermissionError:
            self.mesaj_yaz(["Rapor şu an Excel'de açık. Kapatıp yeniden deneyin."])
        else:
            if os.name == "nt":
                os.startfile(yol)

    def kapat(self):
        if self.girilen() != self.kayitli:
            cevap = messagebox.askyesnocancel("Ağ İzleme Ayarları", "Değişiklikler kaydedilsin mi?")
            if cevap is None or (cevap and not self.kaydet()):
                return
        self.kok.destroy()


def calistir():
    AyarPenceresi().kok.mainloop()
