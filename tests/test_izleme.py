import json
import tempfile
import threading
import unittest
import urllib.error
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from izleme.cihazlar import coz
from izleme.izleyici import Izleyici, KesintiKaydi
from izleme.ping import PingSonucu, ping_at, yorumla
from izleme.sunucu import sunucu_kur

VAR, YOK = PingSonucu(True, 2.0), PingSonucu(False)


class PingTesti(unittest.TestCase):
    def test_cevap(self):
        self.assertEqual(yorumla(0, b"Reply from 192.0.2.5: bytes=32 time=3ms TTL=64"), PingSonucu(True, 3.0))
        self.assertEqual(yorumla(0, b"64 bytes from 192.0.2.5: icmp_seq=0 ttl=64 time=0.052 ms"), PingSonucu(True, 0.052))

    def test_erisilemiyor_cevabi_calisiyor_sayilmaz(self):
        self.assertFalse(yorumla(0, b"Reply from 192.0.2.1: Destination host unreachable.").cevap_var)
        self.assertFalse(yorumla(1, b"Request timed out.").cevap_var)

    def test_gercek_ping(self):
        self.assertTrue(ping_at("127.0.0.1").cevap_var)
        # 192.0.2.0/24 belgeler için ayrılmıştır, gerçek cihaz yoktur.
        self.assertFalse(ping_at("192.0.2.1", 500).cevap_var)


class ListeTesti(unittest.TestCase):
    def test_excel_turkce_kodlama(self):
        for kodlama in ("utf-8", "utf-8-sig", "cp1254"):
            cihazlar, uyarilar = coz("bina;cihaz;ip\r\nEğitim Bloğu;Giriş;192.0.2.5\r\n".encode(kodlama))
            self.assertEqual(cihazlar, [("Eğitim Bloğu", "Giriş", "192.0.2.5")])
            self.assertEqual(uyarilar, [])

    def test_hatali_satirlar(self):
        cihazlar, uyarilar = coz(b"bina,cihaz,ip\nA,x,192.0.2.5\nA,y,192.0.2.999\nB,z,192.0.2.5\n,q,192.0.2.6\n;;\nC,,\n")
        self.assertEqual([c.bina for c in cihazlar], ["A", "A", "B", ";;", "C"])
        self.assertEqual(cihazlar[1].ip, "")
        self.assertEqual(len(uyarilar), 3)

    def test_basliksiz_ve_ip_ikinci_sutunda(self):
        cihazlar, uyarilar = coz("Sunucu;192.0.2.5;\nAcil;192.0.2.6\nAcil;Yazıcı;192.0.2.7\n".encode())
        self.assertEqual(cihazlar, [("Sunucu", "", "192.0.2.5"), ("Acil", "", "192.0.2.6"), ("Acil", "Yazıcı", "192.0.2.7")])
        self.assertEqual(uyarilar, [])

    def test_taninmayan_baslik(self):
        self.assertEqual(coz(b"yer;adres\nAcil;192.0.2.5\n")[0], [])
        self.assertEqual(coz(b"")[0], [])

    def test_ornek_liste(self):
        cihazlar, uyarilar = coz((Path(__file__).parent.parent / "cihazlar.ornek.csv").read_bytes())
        self.assertEqual((len(cihazlar), uyarilar), (8, []))


class IzleyiciTesti(unittest.TestCase):
    def setUp(self):
        klasor = tempfile.TemporaryDirectory()
        self.addCleanup(klasor.cleanup)
        self.liste = Path(klasor.name) / "cihazlar.csv"
        self.liste.write_text("bina;cihaz;ip\nAcil;Giriş;192.0.2.5\nMorfoloji;;\n", encoding="utf-8")
        self.kayit = KesintiKaydi(Path(klasor.name) / "k.db")
        self.addCleanup(lambda: self.kayit.db.close())
        self.zaman, self.cevap = 1000, VAR
        self.havuz = ThreadPoolExecutor(2)
        self.addCleanup(self.havuz.shutdown)
        self.izleyici = self.kur()

    def kur(self):
        return Izleyici(self.liste, self.kayit, ping=self.sahte_ping, saat=lambda: self.zaman)

    def sahte_ping(self, _ip):
        if isinstance(self.cevap, Exception):
            raise self.cevap
        return self.cevap

    def tur(self, cevap, adet=1):
        self.cevap = cevap
        for _ in range(adet):
            self.zaman += 10
            self.izleyici.tur(self.havuz)
        return self.izleyici.ozet()["binalar"][0]["cihazlar"][0]

    def test_tek_kayip_alarm_vermez(self):
        self.tur(VAR)
        self.assertEqual(self.tur(YOK, 2)["durum"], "calisiyor")
        self.assertEqual(self.tur(YOK)["durum"], "calismiyor")

    def test_kesinti_ilk_kayiptan_baslar_ve_cevapla_biter(self):
        self.tur(VAR)
        self.assertEqual(self.tur(YOK, 3)["son_kesinti"], (1020, None))
        c = self.tur(VAR)
        self.assertEqual((c["durum"], c["son_kesinti"]), ("calisiyor", (1020, 1050)))

    def test_yeniden_baslayinca_kesinti_surer(self):
        self.tur(YOK, 3)
        self.izleyici = self.kur()
        self.assertEqual(self.tur(YOK, 3)["son_kesinti"], (1010, None))

    def test_ping_calismazsa_cihaz_kapali_sayilmaz(self):
        self.tur(VAR)
        self.assertEqual(self.tur(OSError(2, "yok"), 5)["durum"], "calisiyor")
        ozet = self.izleyici.ozet()
        self.assertEqual(ozet["son_tur"], 1010)
        self.assertIn("Ping çalıştırılamadı", ozet["uyarilar"][0])

    def test_ayni_ip_iki_binada_tek_ping_sayilir(self):
        self.liste.write_text("Acil;192.0.2.5\nMorfoloji;192.0.2.5\n", encoding="utf-8")
        self.assertEqual(self.tur(YOK, 2)["durum"], "bekleniyor")
        self.tur(YOK)
        durumlar = [b["cihazlar"][0]["durum"] for b in self.izleyici.ozet()["binalar"]]
        self.assertEqual(durumlar, ["calismiyor", "calismiyor"])

    def test_liste_degisince_yeniden_okunur(self):
        self.tur(VAR)
        self.liste.write_text("bina;cihaz;ip\nDekanlık;;192.0.2.77\n", encoding="utf-8")
        self.tur(VAR)
        self.assertEqual([b["ad"] for b in self.izleyici.ozet()["binalar"]], ["Dekanlık"])
        self.liste.unlink()
        self.assertEqual(self.tur(VAR)["durum"], "calisiyor")
        self.assertIn("okunamadı", self.izleyici.ozet()["uyarilar"][0])

    def test_sunucu(self):
        self.tur(VAR)
        sunucu = sunucu_kur(self.izleyici, "127.0.0.1", 0)
        self.addCleanup(sunucu.server_close)
        self.addCleanup(sunucu.shutdown)
        threading.Thread(target=sunucu.serve_forever, daemon=True).start()
        kok = f"http://127.0.0.1:{sunucu.server_address[1]}"
        with urllib.request.urlopen(kok + "/api/durum") as c:
            self.assertEqual(json.load(c)["binalar"][1]["cihazlar"][0]["durum"], "ip_yok")
        with urllib.request.urlopen(kok) as c:
            self.assertIn("Ağ durumu", c.read().decode("utf-8"))
        with self.assertRaises(urllib.error.HTTPError) as hata:
            urllib.request.urlopen(kok + "/../cihazlar.csv")
        self.assertEqual(hata.exception.code, 404)
        hata.exception.close()


if __name__ == "__main__":
    unittest.main()
