import json
import tempfile
import threading
import time
import unittest
import urllib.error
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from unittest import mock

from izleme import config, gunluk
from izleme.cihazlar import Cihaz, coz, dogrula
from izleme.ekran import Ekran, Kilit, Pencere
from izleme.izleyici import Izleyici, KesintiKaydi
from izleme.ping import PingSonucu, ping_at, yorumla
from izleme.rapor import rapor_yaz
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
            self.assertEqual(cihazlar, [("Eğitim Bloğu", "Giriş", "192.0.2.5", True)])
            self.assertEqual(uyarilar, [])

    def test_hatali_satirlar(self):
        cihazlar, uyarilar = coz(b"bina,cihaz,ip\nA,x,192.0.2.5\nA,y,192.0.2.999\nB,z,192.0.2.5\n,q,192.0.2.6\n;;\nC,,\n")
        self.assertEqual([c.bina for c in cihazlar], ["A", "A", "B", ";;", "C"])
        self.assertEqual(cihazlar[1].ip, "")
        self.assertEqual(len(uyarilar), 3)

    def test_basliksiz_ve_ip_ikinci_sutunda(self):
        cihazlar, uyarilar = coz("Sunucu;192.0.2.5;\nAcil;192.0.2.6\nAcil;Yazıcı;192.0.2.7\n".encode())
        self.assertEqual(cihazlar, [("Sunucu", "", "192.0.2.5", True), ("Acil", "", "192.0.2.6", True), ("Acil", "Yazıcı", "192.0.2.7", True)])
        self.assertEqual(uyarilar, [])

    def test_taninmayan_baslik(self):
        self.assertEqual(coz(b"yer;adres\nAcil;192.0.2.5\n")[0], [])
        self.assertEqual(coz(b"")[0], [])

    def test_pencereden_girilen_liste(self):
        liste, hatalar = dogrula([(" Acil ", "", " 192.0.2.5", True), ("", "", "", True), ("Dekanlık", "", "", True),
                                  ("Kan; Merkezi", 'Yazıcı "1"', "192,0,2,7", False)])
        self.assertEqual(hatalar, [])
        self.assertEqual(liste, [("Acil", "", "192.0.2.5", True), ("Dekanlık", "", "", True),
                                 ("Kan; Merkezi", 'Yazıcı "1"', "192.0.2.7", False)])
        _, hatalar = dogrula([("Acil", "", "192.0.2.5", True), ("", "", "192.0.2.6", True),
                              ("X", "", "192.0.2.300", True), ("Y", "", "192.0.2.5", True)])
        self.assertEqual(len(hatalar), 3)


class ConfigTesti(unittest.TestCase):
    def setUp(self):
        klasor = tempfile.TemporaryDirectory()
        self.addCleanup(klasor.cleanup)
        self.klasor = Path(klasor.name)
        self.yol = self.klasor / config.DOSYA

    def test_yaz_oku(self):
        ayar = {**config.VARSAYILAN, "aralik": 30, "cevapsiz": 5, "ses": False}
        liste = [Cihaz("Acil", "", "192.0.2.5"), Cihaz("Kan; Merkezi", 'Yazıcı "1"', "192.0.2.7", False),
                 Cihaz("# Eğitim", "", ""), Cihaz("[A] Blok", "x", "192.0.2.8")]
        config.yaz(self.yol, config.VARSAYILAN, liste[:1])
        config.yaz(self.yol, ayar, liste)
        self.assertEqual(config.oku(self.yol), (ayar, liste, []))
        self.assertEqual([config.oku(d).cihazlar for _, d in config.yedekler(self.yol)], [liste[:1]])

    def test_yedekler(self):
        def kaydet(aralik):
            time.sleep(0.02)  # Yedeğin adı kayıt zamanıdır
            config.yaz(self.yol, {**config.VARSAYILAN, "aralik": aralik}, [Cihaz("Acil", "", "192.0.2.5")])

        araliklar = lambda: [config.oku(d).ayar["aralik"] for _, d in config.yedekler(self.yol)]
        self.assertEqual(araliklar(), [])
        kaydet(20)
        kaydet(20)  # Değişmeyen kayıt yedek listesini doldurmaz
        self.assertEqual(araliklar(), [])
        (self.klasor / config.YEDEK_KLASORU).mkdir()
        (self.klasor / config.YEDEK_KLASORU / "notum.ini").touch()
        for i in range(21, 34):
            kaydet(i)
        self.assertEqual(araliklar(), list(range(32, 22, -1)))
        self.assertTrue((self.klasor / config.YEDEK_KLASORU / "notum.ini").exists())

        config.geri_yukle(self.yol, config.yedekler(self.yol)[-1][1])  # En eskisi, geri yüklerken listeden düşer
        self.assertEqual(config.oku(self.yol).ayar["aralik"], 23)
        self.assertEqual(araliklar(), list(range(33, 23, -1)))

    def test_farklar(self):
        a = config.cozumle("[Cihazlar]\nAcil;;192.0.2.5\nMorfoloji;;192.0.2.6\nEski;;".encode())
        b = config.cozumle("[Ayarlar]\nsesli_uyari=hayır\n[Cihazlar]\nMorfoloji;;192.0.2.6\nAcil;;192.0.2.7\nYeni;;".encode())
        self.assertEqual(config.farklar(a, b), ["Acil", "Yeni", "Eski", "ses"])
        self.assertEqual(config.farklar(a, a), [])

    def test_elle_yazilmis_dosya(self):
        metin = "[Ayarlar]\nping_araligi_saniye=20\nsesli_uyari = HAYIR\n[Cihazlar]\nEğitim Bloğu ; 192.0.2.5\nAcil;;192.0.2.6 ; hayır\n"
        for kodlama in ("utf-8", "utf-8-sig", "cp1254"):
            c = config.cozumle(metin.encode(kodlama))
            self.assertEqual((c.ayar["aralik"], c.ayar["ses"], c.ayar["popup"], c.uyarilar), (20, False, True, []))
            self.assertEqual(c.cihazlar, [("Eğitim Bloğu", "", "192.0.2.5", True), ("Acil", "", "192.0.2.6", False)])

    def test_hatali_dosya_varsayilana_doner(self):
        c = config.cozumle(b"[Ayarlar]\nping_araligi_saniye = 1\npopup_bildirimi = belki\nyok = 3\n[Cihazlar]\nAcil;;192.0.2.999\n;;192.0.2.4\n")
        self.assertEqual(c.ayar, config.VARSAYILAN)
        self.assertEqual(len(c.uyarilar), 5)
        self.assertEqual(config.cozumle(b"").cihazlar, [])

    def test_ilk_acilis_ve_onceki_surumden_gecis(self):
        c = config.baslangic(self.klasor)
        self.assertEqual((len(c.cihazlar), c.ayar), (9, config.VARSAYILAN))
        (self.klasor / "cihazlar.csv").write_text("Acil;192.0.2.5\n", encoding="utf-8")
        (self.klasor / "ayarlar.json").write_text('{"aralik": 40, "port": 8080}', encoding="utf-8")
        c = config.baslangic(self.klasor)
        self.assertEqual((c.cihazlar, c.ayar["aralik"]), ([("Acil", "", "192.0.2.5", True)], 40))


class IzleyiciTesti(unittest.TestCase):
    def setUp(self):
        klasor = tempfile.TemporaryDirectory()
        self.addCleanup(klasor.cleanup)
        self.kayit = KesintiKaydi(Path(klasor.name) / "k.db")
        self.addCleanup(self.kayit.kapat)
        self.zaman, self.cevap = 1000, VAR
        self.havuz = ThreadPoolExecutor(2)
        self.addCleanup(self.havuz.shutdown)
        self.izleyici = self.kur()

    def kur(self):
        izleyici = Izleyici(self.kayit, ping=self.sahte_ping, saat=lambda: self.zaman)
        izleyici.config_ver(self.config("Acil;Giriş;192.0.2.5\nMorfoloji;;\nKapalı;;192.0.2.9;hayır"))
        return izleyici

    def config(self, cihazlar, **ayar):
        c = config.cozumle(f"[Cihazlar]\n{cihazlar}".encode())
        return c._replace(ayar={**config.VARSAYILAN, "esik_dk": 0, **ayar})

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
        self.izleyici.config_ver(self.config("Acil;192.0.2.5\nMorfoloji;192.0.2.5"))
        self.assertEqual(self.tur(YOK, 2)["durum"], "bekleniyor")
        self.tur(YOK)
        durumlar = [b["cihazlar"][0]["durum"] for b in self.izleyici.ozet()["binalar"]]
        self.assertEqual(durumlar, ["calismiyor", "calismiyor"])

    def test_ayar_degisince_uygulanir(self):
        self.tur(VAR)
        self.assertEqual([b["ad"] for b in self.izleyici.ozet()["binalar"]], ["Acil"])  # IP'siz ve kapalı birim görünmez
        self.izleyici.config_ver(self.config("Dekanlık;;192.0.2.77\nAcil;;192.0.2.5", cevapsiz=1))
        self.tur(YOK)
        ozet = self.izleyici.ozet()
        self.assertEqual([(b["ad"], b["cihazlar"][0]["durum"]) for b in ozet["binalar"]],
                         [("Dekanlık", "calismiyor"), ("Acil", "calismiyor")])
        self.izleyici.config_ver(self.config("Acil;;192.0.2.999\nAcil;;192.0.2.5"))
        self.tur(VAR)
        self.assertIn("Ayar dosyasında hata", self.izleyici.ozet()["uyarilar"][0])

    def test_calisirken_ayar_beklemeden_uygulanir(self):
        self.izleyici.config_ver(self.config("Acil;;192.0.2.5", aralik=3600))
        is_ = threading.Thread(target=self.izleyici.surekli_calis)
        is_.start()
        time.sleep(0.2)
        self.izleyici.config_ver(self.config("Dekanlık;;192.0.2.6", aralik=3600))
        time.sleep(0.5)
        self.assertEqual(self.izleyici.ozet()["binalar"][0]["ad"], "Dekanlık")
        self.izleyici.durdur()
        is_.join(5)
        self.assertFalse(is_.is_alive())

    def test_bildirim_esik_dolunca_bir_kez_gider(self):
        olaylar = []
        self.izleyici.bildir = olaylar.append
        self.izleyici.config_ver(self.config("Acil;Giriş;192.0.2.5", esik_dk=1))
        self.tur(VAR)
        self.tur(YOK, 6)  # İlk kayıptan 50 saniye sonra
        self.assertEqual(olaylar, [])
        self.tur(YOK, 5)
        self.assertEqual([(o.cihaz.bina, o.basladi, o.bitti) for o in olaylar], [("Acil", 1020, None)])
        self.tur(VAR, 2)
        self.assertEqual([(o.basladi, o.bitti) for o in olaylar[1:]], [(1020, 1130)])

    def test_esikten_kisa_kesinti_bildirilmez(self):
        olaylar = []
        self.izleyici.bildir = olaylar.append
        self.izleyici.config_ver(self.config("Acil;Giriş;192.0.2.5", esik_dk=5))
        self.tur(YOK, 4)
        self.tur(VAR)
        self.assertEqual(olaylar, [])

    def test_sunucu(self):
        self.tur(VAR)
        kisayol = mock.Mock(**{"eklenebilir.return_value": True})
        sunucu = sunucu_kur(self.izleyici, kisayol)
        self.addCleanup(sunucu.server_close)
        self.addCleanup(sunucu.shutdown)
        threading.Thread(target=sunucu.serve_forever, daemon=True).start()
        self.assertEqual(sunucu.server_address[0], "127.0.0.1")
        kok = f"http://127.0.0.1:{sunucu.server_address[1]}"
        with urllib.request.urlopen(kok + "/api/durum") as c:
            veri = json.load(c)
        self.assertEqual((veri["binalar"][0]["ad"], veri["kisayol_eklenebilir"]), ("Acil", True))
        self.assertIsNotNone(sunucu.son_istek)
        with urllib.request.urlopen(kok) as c:
            self.assertIn("Ağ durumu", c.read().decode("utf-8"))

        def kod(yol, **secenek):
            try:
                with urllib.request.urlopen(urllib.request.Request(kok + yol, **secenek)) as c:
                    return c.status
            except urllib.error.HTTPError as hata:
                hata.close()
                return hata.code

        self.assertEqual(kod("/../config.ini"), 404)
        self.assertEqual(kod("/api/durum", headers={"Host": "baska.example"}), 403)
        self.assertEqual(kod("/api/kisayol", method="POST"), 403)  # Başka siteden gelen istek
        kisayol.ekle.assert_not_called()
        self.assertEqual(kod("/api/kisayol", method="POST", headers={"X-Ag-Izleme": "1"}), 200)
        kisayol.ekle.assert_called_once_with()


class EkranTesti(unittest.TestCase):
    def setUp(self):
        klasor = tempfile.TemporaryDirectory()
        self.addCleanup(klasor.cleanup)
        self.klasor = Path(klasor.name)

    def test_log_siniri_asilmaz(self):
        yol = self.klasor / "logs" / "izleme.log"
        yol.parent.mkdir()
        yol.write_bytes(b"eski satir\n" * 300_000)  # Sınır küçültülmeden önceki büyük dosya
        gunluk.ac(yol, 1)
        self.addCleanup(gunluk.kapat)
        for _ in range(3000):
            gunluk.log.info("x" * 1000)
        self.assertLessEqual(sum(d.stat().st_size for d in yol.parent.iterdir()), 1024 * 1024)

    def test_configden_ekrana(self):
        ortak, yerel = self.klasor / "ortak", self.klasor / "yerel"
        ortak.mkdir()
        with mock.patch("izleme.ekran.CONFIG_SN", 0.2):
            ekran = Ekran(ortak, yerel)
            ekran.baslat()
            self.addCleanup(ekran.durdur)

            def durum():
                with urllib.request.urlopen(ekran.adres + "/api/durum") as c:
                    return json.load(c)

            self.assertFalse(durum()["config_var"])
            config.yaz(ortak / config.DOSYA, config.VARSAYILAN, [Cihaz("Acil", "", "127.0.0.1")])
            for _ in range(50):
                time.sleep(0.1)
                binalar = durum()["binalar"]
                if binalar and binalar[0]["cihazlar"][0]["durum"] == "calisiyor":
                    break
            self.assertEqual(binalar[0]["cihazlar"][0]["durum"], "calisiyor")
            (ortak / config.DOSYA).unlink()  # Ortak klasöre ulaşılamıyor
            time.sleep(0.6)
            self.assertEqual(len(durum()["binalar"]), 1)
        self.assertEqual(list(ortak.iterdir()), [])  # Ortak klasöre hiçbir şey yazılmaz

    def test_kilit(self):
        ilk, ikinci = Kilit(self.klasor / "kilit"), Kilit(self.klasor / "kilit")
        self.addCleanup(ikinci.birak)
        self.assertTrue(ilk.al())
        self.assertFalse(ikinci.al())
        ilk.birak()
        self.assertTrue(ikinci.al())

    def test_pencere_kapaninca_program_kapanir(self):
        saat = mock.patch("izleme.ekran.time.monotonic", return_value=100).start()
        tarayici = mock.patch("izleme.ekran.webbrowser.open").start()
        self.addCleanup(mock.patch.stopall)

        def pencere():
            p = Pencere("http://127.0.0.1:1", self.klasor)
            p.surec = mock.Mock(**{"poll.return_value": None})
            return p

        saat.return_value = 100
        p = pencere()
        saat.return_value = 5000
        self.assertFalse(p.kapandi_mi(200))  # Süreç açıkken sayfa sussa da kapanmaz
        p.surec.poll.return_value = 0
        self.assertFalse(p.kapandi_mi(4995))
        self.assertTrue(p.kapandi_mi(4980))

        saat.return_value = 100
        p = pencere()                        # Edge kendini yeniden başlattı: sayfa seyrek de sorsa açık sayılır
        p.surec.poll.return_value = 0
        self.assertFalse(p.kapandi_mi(None))
        saat.return_value = 1000
        self.assertFalse(p.kapandi_mi(900))
        self.assertTrue(p.kapandi_mi(700))
        tarayici.assert_not_called()

        saat.return_value = 100
        p = pencere()                        # Pencere hiç açılamadı: tarayıcı denenir
        p.surec.poll.return_value = 1
        saat.return_value = 115
        self.assertFalse(p.kapandi_mi(None))
        tarayici.assert_called_once()
        self.assertFalse(p.kapandi_mi(None))

    def test_rapor(self):
        with self.assertRaises(FileNotFoundError):
            rapor_yaz(self.klasor)
        kayit = KesintiKaydi(self.klasor / "kesintiler.db")
        kayit.baslat(Cihaz("Acil", "", "127.0.0.1"), 1000)
        kayit.bitir("127.0.0.1", 1600)
        kayit.kapat()
        satirlar = rapor_yaz(self.klasor).read_text(encoding="utf-8-sig").splitlines()
        self.assertTrue(satirlar[1].startswith("Acil;;127.0.0.1;") and satirlar[1].endswith(";10"))


if __name__ == "__main__":
    unittest.main()
