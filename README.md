# Ağ İzleme

Binalardaki cihazlara düzenli ping atan ve hangisinin çalıştığını tek sayfada gösteren izleme paneli. Aynı ağdaki herkes sayfayı kendi tarayıcısından açabilir.

![Panel](docs/ekran.png)

Görüntüdeki cihazlar ve IP adresleri örnektir.

## Kurulum (Windows)

1. [Python](https://www.python.org/downloads/) 3.9 veya üstünü kurun. Başka paket gerekmez.
2. `baslat.bat` dosyasına çift tıklayın. İlk açılışta `cihazlar.csv` oluşur.
3. IP adreslerini `cihazlar.csv` dosyasına yazın. Program değişikliği kendisi okur.
4. Siyah pencerede yazan "Departman" adresini diğer bilgisayarlarda açın.

Diğer bilgisayarlar sayfayı açamıyorsa Windows Güvenlik Duvarı'nda 8080 portuna izin verilmesi gerekir.

macOS ve Linux: `python3 -m izleme`

## Cihaz listesi

Her satır bir cihazdır. Aynı bina adı birden çok satırda kullanılabilir.

```
bina;cihaz;ip
Acil;Giriş switch;192.0.2.10
Acil;Yazıcı;192.0.2.11
Morfoloji;;192.0.2.20
```

Başlık satırı yazılmasa da olur. Cihaz adı yoksa IP ikinci sütuna yazılabilir: `Acil;192.0.2.10`

`cihazlar.csv` ve kesinti kayıtları (`kesintiler.db`) depoya gönderilmez.

## Nasıl çalışır?

- Her 15 saniyede bütün cihazlara aynı anda ping atılır.
- Çalışan bina yeşil kalp ritmi, çalışmayan bina düz kırmızı çizgi ile görünür. Ritim yalnız durumu anlatır, ölçüm değildir.
- Art arda 3 cevapsız ping'den sonra cihaz "çalışmıyor" sayılır.
- Bir binaya tıklayınca cihazlar, cevap süreleri ve son kesinti görünür.
- Yeşil, cihazın ping'e cevap verdiğini gösterir; üzerindeki programın çalıştığını göstermez. Ping'i engelleyen cihaz açık olsa da kırmızı görünür.
- Sayfada giriş ekranı yoktur: adresi bilen ve ağa bağlı olan herkes görebilir.

| Dosya | Görevi |
| --- | --- |
| `izleme/ping.py` | Tek cihaza ping atar |
| `izleme/cihazlar.py` | Cihaz listesini okur |
| `izleme/izleyici.py` | Durumları ve kesintileri tutar |
| `izleme/sunucu.py` | Sayfayı ve veriyi tarayıcıya verir |
| `izleme/web/index.html` | Panelin kendisi |

## Test

```
python3 -m unittest discover -s tests -t .
```
