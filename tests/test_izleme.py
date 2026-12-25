import json
import tempfile
import threading
import unittest
import urllib.error
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from izleme import ayarlar, gunluk
from izleme.cihazlar import coz, dogrula, kaydet
from izleme.izleyici import Izleyici, KesintiKaydi
from izleme.ping import PingSonucu, ping_at, yorumla
from izleme.sunucu import sunucu_kur
from izleme.uygulama import PortDolu, Uygulama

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

    def test_pencereden_girilen_liste(self):
        liste, hatalar = dogrula([(" Acil ", "", " 192.0.2.5"), ("", "", ""), ("Dekanlık", "", ""),
                                  ("Kan; Merkezi", 'Yazıcı "1"', "192,0,2,7")])
        self.assertEqual(hatalar, [])
        self.assertEqual(liste, [("Acil", "", "192.0.2.5"), ("Dekanlık", "", ""), ("Kan; Merkezi", 'Yazıcı "1"', "192.0.2.7")])
        _, hatalar = dogrula([("Acil", "", "192.0.2.5"), ("", "", "192.0.2.6"), ("X", "", "192.0.2.300"), ("Y", "", "192.0.2.5")])
        self.assertEqual(len(hatalar), 3)
        with tempfile.TemporaryDirectory() as k:
            yol = Path(k) / "cihazlar.csv"
            kaydet(yol, liste[:1])
            kaydet(yol, liste)
            self.assertEqual(coz(yol.read_bytes()), (liste, []))
            self.assertEqual(coz((Path(k) / "cihazlar.yedek.csv").read_bytes())[0], liste[:1])

    def test_ornek_liste(self):
        cihazlar, uyarilar = coz((Path(__file__).parent.parent / "cihazlar.ornek.csv").read_bytes())
        self.assertEqual((len(cihazlar), uyarilar), (9, []))
        self.assertFalse(any(c.ip for c in cihazlar))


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

    def test_bildirim_esik_dolunca_bir_kez_gider(self):
        olaylar = []
        self.izleyici.bildirim_dk, self.izleyici.bildir = 1, olaylar.append
        self.tur(VAR)
        self.tur(YOK, 6)  # İlk kayıptan 50 saniye sonra
        self.assertEqual(olaylar, [])
        self.tur(YOK, 5)
        self.assertEqual([(o.cihaz.bina, o.basladi, o.bitti) for o in olaylar], [("Acil", 1020, None)])
        self.tur(VAR, 2)
        self.assertEqual([(o.basladi, o.bitti) for o in olaylar[1:]], [(1020, 1130)])

    def test_esikten_kisa_kesinti_bildirilmez(self):
        olaylar = []
        self.izleyici.bildirim_dk, self.izleyici.bildir = 5, olaylar.append
        self.tur(YOK, 4)
        self.tur(VAR)
        self.assertEqual(olaylar, [])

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


class AyarTesti(unittest.TestCase):
    def setUp(self):
        klasor = tempfile.TemporaryDirectory()
        self.addCleanup(klasor.cleanup)
        self.klasor = Path(klasor.name)

    def test_dogrulama(self):
        ayar, hatalar = ayarlar.dogrula({**ayarlar.VARSAYILAN, "aralik": " 30 ", "popup": False})
        self.assertEqual((ayar["aralik"], ayar["popup"], hatalar), (30, False, []))
        for bozuk in ("", "abc", "2", "1.5", "99999"):
            self.assertEqual(len(ayarlar.dogrula({"aralik": bozuk})[1]), 1, bozuk)

    def test_kaydet_oku_ve_bozuk_dosya(self):
        yol = self.klasor / "ayarlar.json"
        self.assertEqual(ayarlar.oku(yol), ayarlar.VARSAYILAN)
        ayarlar.yaz(yol, {**ayarlar.VARSAYILAN, "log_mb": 3})
        self.assertEqual(ayarlar.oku(yol)["log_mb"], 3)
        for bozuk in ("{", "[]", '{"aralik": "x"}'):
            yol.write_text(bozuk, encoding="utf-8")
            self.assertEqual(ayarlar.oku(yol), ayarlar.VARSAYILAN)

    def test_log_siniri_asilmaz(self):
        yol = self.klasor / "logs" / "izleme.log"
        yol.parent.mkdir()
        yol.write_bytes(b"eski satir\n" * 300_000)  # Sınır küçültülmeden önceki büyük dosya
        gunluk.ac(yol, 1)
        self.addCleanup(gunluk.kapat)
        for _ in range(3000):
            gunluk.log.info("x" * 1000)
        self.assertLessEqual(sum(d.stat().st_size for d in yol.parent.iterdir()), 1024 * 1024)

    def test_baslat_durdur_rapor(self):
        (self.klasor / "cihazlar.csv").write_text("Acil;127.0.0.1\n", encoding="utf-8")
        u = Uygulama(self.klasor, yalniz_bu_bilgisayar=True)
        self.addCleanup(u.durdur)
        ayar = {**ayarlar.VARSAYILAN, "port": 18080}
        u.baslat(ayar)
        u.baslat(ayar)  # Ayar değişince aynı portta yeniden başlayabilmeli
        with urllib.request.urlopen(u.adres + "/api/durum") as c:
            self.assertEqual(json.load(c)["aralik"], 15)
        kayit = KesintiKaydi(self.klasor / "kesintiler.db")
        kayit.baslat(coz(b"Acil;127.0.0.1")[0][0], 1000)
        kayit.bitir("127.0.0.1", 1600)
        kayit.kapat()
        satirlar = u.rapor_yaz().read_text(encoding="utf-8-sig").splitlines()
        self.assertTrue(satirlar[1].startswith("Acil;;127.0.0.1;") and satirlar[1].endswith(";10"))
        ikinci = Uygulama(self.klasor, yalniz_bu_bilgisayar=True)
        with self.assertRaises(PortDolu):
            ikinci.baslat(ayar)
        self.assertFalse(ikinci.calisiyor)


if __name__ == "__main__":
    unittest.main()
