# Ağ İzleme

Binalardaki cihazlara düzenli ping atan ve hangisinin çalıştığını tek sayfada gösteren izleme paneli. Aynı ağdaki herkes sayfayı kendi tarayıcısından açabilir.

![Panel](docs/ekran.png)

![Ayarlar](docs/ayarlar.png)

Görüntüdeki cihazlar ve IP adresleri örnektir.

## Kurulum (Windows)

Python gerekmez.

1. [Son sürümün](../../releases/latest) `AgIzleme.zip` dosyasını indirip bir klasöre çıkarın.
2. `AgIzleme.exe` dosyasına çift tıklayın, birimlerin yanına IP adreslerini yazıp **Devam**'a basın.
3. Ayarları seçip **Başlat**'a basın. Panel kendi penceresinde açılır.
4. Departman bağlantısını **Kopyala** ile alıp diğer bilgisayarlarda açın.

Listeyi sonradan **Cihazlar** düğmesinden değiştirebilirsiniz.

Exe'yi klasöründen ayırmayın; yanındaki `_internal` klasörü ve `cihazlar.csv` ile birlikte çalışır.

Diğer bilgisayarlar sayfayı açamıyorsa Windows Güvenlik Duvarı'nda 8080 portuna izin verilmesi gerekir.

Kaynak koddan çalıştırmak için Python 3.9 veya üstü gerekir. Windows'ta `baslat.bat`, macOS ve Linux'ta `python3 -m izleme`. Pencere kitaplığı yoksa aynı sorular komut satırında sorulur.

## Ayarlar

| Ayar | Varsayılan | Anlamı |
| --- | --- | --- |
| Ping aralığı | 15 saniye | İki kontrol arasındaki süre |
| Log dosyası sınırı | 10 megabayt | `logs` klasörünün toplam boyutu |
| Arıza bildirim eşiği | 2 dakika | Arıza bu kadar sürünce haber verilir |
| Pop-up bildirimleri | Evet | Sağ altta uyarı penceresi çıkar |
| Sesli uyarı | Evet | Arızada ses çalar |
| Cihaz düzelince haber ver | Evet | Düzelme bildirimi gösterir |
| Panel kendiliğinden açılsın | Evet | Başlayınca paneli açar |
| Sonraki açılışta sormadan başla | Hayır | Kayıtlı ayarlarla doğrudan başlar |
| Port | 8080 | Panel adresinin sonundaki sayı |

Bildirimler yalnız programın çalıştığı bilgisayarda çıkar.

## Cihaz listesi

Pencerede yazdığınız liste, programın yanındaki `cihazlar.csv` dosyasında durur. Aynı birimin birden çok cihazı varsa her biri ayrı satırdır.

`cihazlar.csv` ve kesinti kayıtları (`kesintiler.db`) depoya gönderilmez.

## Nasıl çalışır?

- Seçilen aralıkta bütün cihazlara aynı anda ping atılır.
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
| `izleme/ayarlar.py` | Açılış sorularını ve sınırlarını tutar |
| `izleme/pencere.py` | Program penceresi ve bildirimler |
| `izleme/uygulama.py` | İzlemeyi başlatır, durdurur, rapor yazar |
| `izleme/gunluk.py` | Log dosyasını sınır içinde tutar |
| `izleme/sunucu.py` | Sayfayı ve veriyi tarayıcıya verir |
| `izleme/web/index.html` | Panelin kendisi |

## Test

```
python3 -m unittest discover -s tests -t .
```
