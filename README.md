# Ağ İzleme

Binalardaki cihazlara düzenli ping atan ve hangisinin çalıştığını tek ekranda gösteren Windows programı. Bilgi İşlem ayarları yapar, birimler yalnız ekranı görür.

![Ekran](docs/ekran.png)

![Ayarlar](docs/ayarlar.png)

Görüntüdeki cihazlar ve IP adresleri örnektir.

## Kurulum

Python ya da başka bir program kurmak gerekmez. 64 bit Windows 10 ve 11 içindir.

**Bilgi İşlem, bir kez:**

1. [Son sürümün](../../releases/latest) `AgIzleme.zip` dosyasını indirip ağdaki ortak bir klasöre çıkarın.
2. `Ayarlar.exe` ile IP adreslerini ve ayarları girip **Kaydet**'e basın.
3. Klasörü birimlere salt okunur açın.

**Birim, bir kez:**

1. Klasördeki `AgIzleme.exe` dosyasını açın.
2. Sağ üstteki **Masaüstüne ekle** düğmesine basın. Sonraki açılışlar masaüstünden yapılır.

Yanlış bir ayar kaydedilirse `Ayarlar.exe` içindeki **Yedekler** sekmesinden önceki 10 kayda tek tuşla dönülür.

Ayar sonradan değişirse açık ekranlar birkaç saniyede kendiliğinden güncellenir. Ortak klasör yoksa klasör birimin bilgisayarına da kopyalanabilir; o zaman değişen `config.ini` yeniden dağıtılmalıdır.

| Dosya | Kim kullanır |
| --- | --- |
| `AgIzleme.exe` | Birim: yalnız ekranı gösterir |
| `Ayarlar.exe` | Bilgi İşlem: birimleri ve ayarları değiştirir |
| `config.ini` | Bütün ayarlar; ilk kayıtta oluşur, Not Defteri ile de açılır |
| `yedekler` | Önceki ayarlar; kendiliğinden oluşur |

## Ayarlar

| Ayar | Varsayılan |
| --- | --- |
| Birim izlensin mi, adı ve IP adresi | 9 birim hazır gelir, IP'ler boştur |
| Cihaz adı | Aynı birim ikinci kez eklenince görünür |
| Kaç saniyede bir ping atılsın | 15 |
| Kaç cevapsız ping arıza sayılsın | 3 |
| Arıza kaç dakika sürünce haber verilsin | 2 |
| Pop-up bildirimleri | Evet |
| Sesli uyarı | Evet |
| Cihaz düzelince haber ver | Evet |
| Log dosyası sınırı | 10 megabayt |

## Nasıl çalışır?

- Ping'i ekranın açık olduğu bilgisayar atar. O bilgisayarın ağından cihazlara ulaşılabilmelidir.
- Çalışan bina yeşil kalp ritmi, çalışmayan bina düz kırmızı çizgi ile görünür. Ritim yalnız durumu anlatır, ölçüm değildir.
- Yeşil, cihazın ping'e cevap verdiğini gösterir; üzerindeki programın çalıştığını göstermez. Ping'i engelleyen cihaz açık olsa da kırmızı görünür.
- Ağ kesilip ortak klasöre ulaşılamasa da açık ekran son ayarlarla çalışmayı sürdürür.
- Ekran kapatılınca izleme ve bildirimler de durur. Simge durumuna küçültmek durdurmaz.
- Log ve kesinti kayıtları ortak klasöre değil, her bilgisayarın kendisine (`%LOCALAPPDATA%\AgIzleme`) yazılır.

## Kaynak kod

| Dosya | Görevi |
| --- | --- |
| `izleme/ekran.py` | Birimin programı: ayarları okur, ekranı açar |
| `izleme/web/index.html` | Ekranın kendisi |
| `izleme/ayar_penceresi.py` | Bilgi İşlem'in ayar programı |
| `izleme/config.py` | `config.ini` dosyasını okur, yazar |
| `izleme/izleyici.py`, `izleme/ping.py` | Ping atar, durumları ve kesintileri tutar |
| `izleme/bildirim.py` | Pop-up ve ses |
| `izleme/kisayol.py` | Masaüstü kısayolu |

Kaynak koddan çalıştırmak ve test etmek için Python 3.9 veya üstü gerekir:

```
python3 -m izleme
python3 -m izleme ayarlar
python3 -m unittest discover -s tests -t .
```

Exe'leri GitHub Actions üretir ve salt okunur bir ağ paylaşımından dener (`tests/exe_testi.ps1`).
