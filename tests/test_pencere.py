"""Pencereleri gerçekten açıp dener. EKRAN_KLASORU verilirse görüntü de kaydeder."""

import os
import subprocess
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

try:
    from izleme import ayar_penceresi, bildirim, gorunum
    gorunum.tk.Tk().destroy()
except Exception as hata:
    raise unittest.SkipTest(f"Pencere açılamıyor: {hata}")

from izleme import config, kisayol
from izleme.cihazlar import Cihaz
from izleme.izleyici import CALISMIYOR, CihazDurumu, Izleyici, Olay

GORUNTU = """
Add-Type -AssemblyName System.Windows.Forms,System.Drawing
$e = [System.Windows.Forms.Screen]::PrimaryScreen.Bounds
$b = New-Object System.Drawing.Bitmap $e.Width, $e.Height
[System.Drawing.Graphics]::FromImage($b).CopyFromScreen(0, 0, 0, 0, $b.Size)
$b.Save('{yol}')
"""


def goruntu(kok, ad):
    hedef = os.environ.get("EKRAN_KLASORU")
    if hedef and os.name == "nt":
        for _ in range(10):
            kok.update()
            time.sleep(0.05)
        yol = Path(hedef).resolve() / f"{ad}.png"
        subprocess.run(["powershell", "-NoProfile", "-Command", GORUNTU.replace("{yol}", str(yol))], check=True)


class AyarTesti(unittest.TestCase):
    def setUp(self):
        klasor = tempfile.TemporaryDirectory()
        self.addCleanup(klasor.cleanup)
        self.klasor = Path(klasor.name)
        self.ac()

    def ac(self):
        self.p = ayar_penceresi.AyarPenceresi(self.klasor)
        self.addCleanup(self.p.kok.destroy)

    def test_ilk_acilistan_kayda(self):
        p = self.p
        self.assertEqual(len(p.satirlar), 9)
        goruntu(p.kok, "1-birimler")
        # 768 piksel yüksekliğinde ekranda bile bütün birimler kaydırmadan görünür.
        self.assertLessEqual(p.tablo.winfo_reqheight(), 768 * 0.5)
        self.assertLessEqual(p.kok.winfo_reqheight() + 90, 768)  # Kaydet düğmesi de ekranda kalır
        self.assertFalse(p.kaydet())
        self.assertIn("En az bir", p.mesaj["text"])

        p.satirlar[0]["ip"].set("127.0.0.1")
        p.satirlar[1]["ip"].set("127.0.0.1")
        self.assertFalse(p.kaydet())
        self.assertIn("Acil: bu IP Sunucu için", p.mesaj["text"])
        p.satirlar[1]["ip"].set("192.0.2.1")
        p.satirlar[1]["izle"].set(False)
        p.alanlar["aralik"].set("1")
        self.assertFalse(p.kaydet())
        self.assertIn("5 ile 3600", p.mesaj["text"])
        goruntu(p.kok, "2-ayarlar")
        p.alanlar["aralik"].set("20")
        p.alanlar["ses"].set(False)
        self.assertTrue(p.kaydet(), p.mesaj["text"])
        goruntu(p.kok, "3-kaydedildi")

        c = config.oku(self.klasor / config.DOSYA)
        self.assertEqual((c.ayar["aralik"], c.ayar["ses"], len(c.cihazlar), c.uyarilar), (20, False, 9, []))
        self.assertEqual(c.cihazlar[1], Cihaz("Acil", "", "192.0.2.1", False))
        self.ac()  # Yeniden açılınca aynı bilgiler gelir
        self.assertEqual(self.p.girilen(), p.girilen())

    def test_satir_ekle_sil_ve_uzun_liste(self):
        p = self.p
        for _ in range(20):
            p.bos_satir()
        goruntu(p.kok, "4-uzun-liste")
        self.assertLessEqual(p.kaydirma.winfo_reqheight(), p.kok.winfo_screenheight() * 0.5 + 5)
        for satir in p.satirlar[9:]:
            p.satir_sil(satir)
        p.satirlar[0]["ip_kutusu"].focus_force()
        p.kok.update()
        p.sonraki_ip()
        p.kok.update()
        self.assertEqual(str(p.kok.focus_get()), str(p.satirlar[1]["ip_kutusu"]))

    def test_cihaz_sutunu_gerekince_gorunur(self):
        p = self.p
        self.assertFalse(p.satirlar[0]["ad_kutusu"].winfo_ismapped() or p.cihaz_sutunu)
        satir = p.satir_ekle("acil ", "", "192.0.2.8")
        p.cihaz_sutununa_bak()
        p.kok.update()
        self.assertTrue(p.cihaz_sutunu and satir["ad_kutusu"].winfo_ismapped() and p.cihaz_basligi.winfo_ismapped())
        goruntu(p.kok, "6-cihaz-sutunu")

    def test_yedekten_geri_don(self):
        p = self.p
        p.satirlar[0]["ip"].set("127.0.0.1")
        self.assertTrue(p.kaydet())
        for i, aralik in enumerate(range(20, 31)):
            p.alanlar["aralik"].set(str(aralik))
            p.satirlar[i % 4]["ip"].set(f"192.0.2.{i + 1}")
            self.assertTrue(p.kaydet(), p.mesaj["text"])
        p.sekmeler.select(p.yedekler)
        goruntu(p.kok, "7-yedekler")
        self.assertLessEqual(p.kok.winfo_reqheight() + 90, 768)
        yedekler = config.yedekler(p.yol)
        self.assertEqual(len(yedekler), 10)

        with mock.patch.object(ayar_penceresi.messagebox, "askokcancel", return_value=False):
            p.geri_yukle(*yedekler[-1])
        self.assertEqual(p.alanlar["aralik"].get(), "30")
        with mock.patch.object(ayar_penceresi.messagebox, "askokcancel", return_value=True):
            p.geri_yukle(*yedekler[-1])
        self.assertEqual(p.alanlar["aralik"].get(), "20")
        self.assertEqual(config.oku(p.yol).ayar["aralik"], 20)
        self.assertEqual(config.oku(config.yedekler(p.yol)[0][1]).ayar["aralik"], 30)  # Geri yükleme de geri alınır
        self.assertEqual(p.girilen(), p.kayitli)
        goruntu(p.kok, "8-geri-yuklendi")
        p.yol.unlink()  # config.ini silinse de yedekten dönülür
        self.ac()
        self.assertGreater(len(self.p.yedekler.winfo_children()), 10)

    def test_yazma_izni_yoksa_soylenir(self):
        self.p.satirlar[0]["ip"].set("127.0.0.1")
        with mock.patch.object(config, "yaz", side_effect=PermissionError(13, "yok")):
            self.assertFalse(self.p.kaydet())
        self.assertIn("yazma izniniz", self.p.mesaj["text"])

    def test_kaydetmeden_kapatinca_sorar(self):
        self.p.satirlar[0]["ip"].set("127.0.0.1")
        with mock.patch.object(ayar_penceresi.messagebox, "askyesnocancel", return_value=None) as soru:
            self.p.kapat()
        soru.assert_called_once()
        self.assertTrue(self.p.kok.winfo_exists())


class BildirimTesti(unittest.TestCase):
    def test_ariza_ve_duzelme(self):
        izleyici = Izleyici(None)
        b = bildirim.Bildirim(izleyici)
        self.addCleanup(b.kok.destroy)
        izleyici.ayar["ses"] = False
        acil, morfoloji = Cihaz("Acil", "", "192.0.2.5"), Cihaz("Morfoloji", "Giriş", "192.0.2.6")
        for c in (acil, morfoloji):
            izleyici.durumlar[c.ip] = CihazDurumu(None)
            izleyici.durumlar[c.ip].durum = CALISMIYOR
            izleyici.bildir(Olay(c, time.time()))
        b.isle()
        self.assertIsNotNone(b.popup)
        goruntu(b.kok, "5-bildirim")
        izleyici.bildir(Olay(acil, 1000, 1600))
        b.isle()
        self.assertEqual((list(b.arizalar), b.duzelenler), ([morfoloji.ip], {acil.ip: ("Acil", "10 dakika sürdü")}))
        b.tamam()
        self.assertIsNone(b.popup)
        izleyici.ayar["popup"] = False
        izleyici.bildir(Olay(acil, time.time()))
        b.isle()
        self.assertIsNone(b.popup)


@unittest.skipUnless(os.name == "nt", "Kısayol yalnız Windows'ta")
class KisayolTesti(unittest.TestCase):
    def test_ekle(self):
        with tempfile.TemporaryDirectory() as k:
            klasor = Path(k) / "Ağ İzleme"
            klasor.mkdir()
            hedef = klasor / "AgIzleme.exe"
            hedef.touch()
            with mock.patch.object(kisayol, "masaustu", return_value=klasor):
                bag = kisayol.Kisayol(klasor, hedef)
                self.assertTrue(bag.eklenebilir())
                bag.ekle()
                self.assertFalse(bag.eklenebilir())
                self.assertTrue((klasor / kisayol.AD).exists())
                (klasor / kisayol.AD).unlink()
                self.assertTrue(bag.eklenebilir())


if __name__ == "__main__":
    unittest.main()
