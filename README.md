# GeoRehber Nüfus (GeoRehber Turkey Population)

İl ve ilçe poligon katmanlarına TÜİK nüfusunu ekleyen QGIS eklentisi.
Veri kaynağı: TÜİK, Adrese Dayalı Nüfus Kayıt Sistemi (ADNKS) 2024.

![Eklenti penceresi](docs/dialog.png)

## Özellikler

- Katmandaki il ve isteğe bağlı ilçe bilgisi TÜİK verisiyle eşleştirilir, sonuç `nufus_<yıl>` alanına yazılır.
- İl alanında il adı ya da plaka kodu (`35`, `06`), ilçe alanında ilçe adı ya da TÜİK ilçe kodu bulunabilir. Kodlar metin ya da sayı alanında olabilir.
- İlçe alanı boş bırakılırsa il nüfusu yazılır. İl nüfusu, ilçe nüfuslarının toplamıdır.
- Türkçe yazım farkları tanınır: `İZMİR`, `İzmir`, `Izmir` ve `IZMIR` aynı ildir. `Afyon`, `İçel`, `K.Maraş` gibi eski veya kısa adlar da eşleşir.
- TÜİK verisinde "Merkez" olarak geçen ilçeler `Adıyaman`, `Adıyaman Merkez` ve `Merkez` yazımlarıyla eşleşir.
- Varsayılan çıktı yeni bir geçici katmandır; GeoPackage olarak da kaydedilebilir. Kaynak katmana yazma ayrı bir seçenektir, onay ister ve katman düzenleme modundaysa çalışmaz.
- Eşleşmeyen objeler listelenir ve CSV olarak kaydedilebilir.

![Eşleşmeyenler](docs/unmatched.png)

## Kurulum

- QGIS içinden: Eklentiler > Eklentileri Yönet ve Kur > "GeoRehber" araması (resmî depoda yayımlandıktan sonra).
- ZIP ile: [Releases](https://github.com/georehber/qgis-turkey-population/releases) sayfasındaki ZIP dosyası, Eklentiler > Eklentileri Yönet ve Kur > ZIP'ten Kur.

Gereksinim: QGIS 3.34 veya üstü, QGIS 4.x. Ek Python paketi gerekmez.

## Kullanım

1. GeoRehber > Nüfus Ekle (TÜİK)
2. Poligon katmanı, il alanı ve isteğe bağlı ilçe alanı seçilir.
3. Yıl ve çıktı türü seçilir, Çalıştır. Sonuç "GeoRehber – Nüfus" grubuna eklenir.

## Veri güncelleme

TÜİK veri portalından alınan il-ilçe nüfus tablosu `data-raw/adnks_<yıl>.csv` olarak kaydedilir ve veri dosyası yeniden üretilir:

```
python scripts/build_data.py data-raw/adnks_2024.csv data-raw/adnks_2025.csv
```

Ayrıntı: [data-raw/README.md](data-raw/README.md).

## Geliştirme

```
pytest tests
python-qgis.bat tests\qgis_integration.py
python scripts/build_zip.py
```

## Lisans

GPL-2.0-or-later. Bkz. [LICENSE](LICENSE). Nüfus verisi: TÜİK, ADNKS.

## English

QGIS plugin that adds official Turkish province and district population (TÜİK ADNKS) to polygon layers. Turkish-aware name matching, licence plate codes and TÜİK district codes, central ("Merkez") districts, output as a new layer by default, unmatched report with CSV export. QGIS 3.34+ and 4.x.
