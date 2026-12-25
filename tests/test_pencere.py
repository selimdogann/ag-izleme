"""Program penceresini gerçekten açıp dener. EKRAN_KLASORU verilirse görüntü de kaydeder."""

import json
import os
import subprocess
import tempfile
import time
import unittest
import urllib.request
from pathlib import Path
from unittest import mock

try:
    from izleme import pencere
    pencere.tk.Tk().destroy()
except Exception as hata:
    raise unittest.SkipTest(f"Pencere açılamıyor: {hata}")

from izleme import ayarlar
from izleme.uygulama import Uygulama

GORUNTU = """
Add-Type -AssemblyName System.Windows.Forms,System.Drawing
$e = [System.Windows.Forms.Screen]::PrimaryScreen.Bounds
$b = New-Object System.Drawing.Bitmap $e.Width, $e.Height
[System.Drawing.Graphics]::FromImage($b).CopyFromScreen(0, 0, 0, 0, $b.Size)
$b.Save('{yol}')
"""


class PencereTesti(unittest.TestCase):
    def setUp(self):
        klasor = tempfile.TemporaryDirectory()
        self.addCleanup(klasor.cleanup)
        self.klasor = Path(klasor.name)
        (self.klasor / "cihazlar.csv").write_text("Acil;127.0.0.1\nMorfoloji;192.0.2.1\n", encoding="utf-8")
        self.panel = mock.patch.object(pencere, "panel_ac").start()
        self.addCleanup(mock.patch.stopall)
        self.uygulama = Uygulama(self.klasor, yalniz_bu_bilgisayar=True)
        self.p = pencere.Pencere(self.uygulama, dict(ayarlar.VARSAYILAN))
        self.addCleanup(self.p.kok.destroy)
        self.addCleanup(self.uygulama.durdur)

    def bekle(self, kosul, sn=30):
        son = time.monotonic() + sn
        while time.monotonic() < son:
            self.p.kok.update()
            if kosul():
                return
            time.sleep(0.02)
        self.fail("Beklenen durum oluşmadı.")

    def goruntu(self, ad):
        hedef = os.environ.get("EKRAN_KLASORU")
        if hedef and os.name == "nt":
            for _ in range(10):
                self.p.kok.update()
                time.sleep(0.05)
            yol = Path(hedef).resolve() / f"{ad}.png"
            subprocess.run(["powershell", "-NoProfile", "-Command", GORUNTU.replace("{yol}", str(yol))], check=True)

    def yaz(self, **degerler):
        for ad, deger in degerler.items():
            self.p.alanlar[ad].set(deger)

    def test_sorulardan_bildirime(self):
        self.goruntu("1-sorular")
        self.yaz(aralik="1", port="18081")
        self.p.formu_gonder()
        self.assertFalse(self.uygulama.calisiyor)
        self.assertIn("Ping aralığı", self.p.hata["text"])

        self.yaz(aralik="5", esik_dk="0", log_mb="1", ses=False)
        self.p.formu_gonder()
        self.panel.assert_called_once_with("http://localhost:18081")
        self.assertEqual(json.loads((self.klasor / "ayarlar.json").read_text(encoding="utf-8"))["aralik"], 5)
        with urllib.request.urlopen("http://localhost:18081/api/durum") as c:
            self.assertEqual(json.load(c)["aralik"], 5)

        self.bekle(lambda: self.p.popup is not None)
        self.assertEqual([ad for ad, _ in self.p.arizalar.values()], ["Morfoloji"])
        self.bekle(lambda: self.p.baslik["text"] == "1 cihaz çalışmıyor")
        self.goruntu("2-bildirim")
        self.p.cihazlari_goster()
        self.p.yeni["bina"].set("Kan Merkezi")
        self.p.yeni["ip"].set("127.0.0.1")
        self.p.cihaz_ekle()
        self.assertEqual(self.p.hata["text"], "Bu IP listede var: Acil.")
        self.p.yeni["ip"].set("127.0.0.2")
        self.p.cihaz_ekle()
        self.assertEqual(len(self.p.tablo.get_children()), 3)
        self.goruntu("3-cihazlar")
        self.p.tablo.selection_set("2")
        with mock.patch.object(pencere.messagebox, "askokcancel", return_value=True):
            self.p.cihaz_sil()
        self.assertEqual(len(self.p.tablo.get_children()), 2)
        self.p.durumu_goster()

        self.p.popup_tamam()
        self.assertIsNone(self.p.popup)
        self.assertIn("Morfoloji", (self.klasor / "logs" / "izleme.log").read_text(encoding="utf-8"))

        # Çalışırken ayar değiştirince izleme yeni ayarla sürer.
        self.p.sorulari_goster()
        self.yaz(aralik="60", popup=False)
        self.p.formu_gonder()
        self.assertEqual(self.uygulama.izleyici.aralik, 60)


if __name__ == "__main__":
    unittest.main()
