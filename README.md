# GeoRehber Nüfus (GeoRehber Turkey Population)

TÜİK nüfusunu il ve ilçe sınırlarına ekleyen, yoğunluğu ve yıllar arası değişimi hesaplayan, harita hazırlayan QGIS eklentisi.
Veri kaynağı: TÜİK, Adrese Dayalı Nüfus Kayıt Sistemi (ADNKS), 2007-2025.

![İllere göre nüfus yoğunluğu](docs/yogunluk.png)

## Özellikler

- Hazır sınırlar: 81 il ve 973 ilçe eklentiyle gelir. Listeden istenen iller veya ilçeler seçilir, ayrıca katman gerekmez. Kendi poligon katmanı da kullanılabilir.
- 2007-2025 arası her yılın il ve ilçe nüfusu bulunur.
- Karşılaştırma yılı seçilirse eski nüfus `nufus_<yıl>`, fark `fark_<yıl>`, yüzde değişim `yuzde_<yıl>` alanına yazılır. Değişim haritasında artan ve azalan yerler ayrı renktedir.
- Nüfus yoğunluğu (kişi/km²) `yogun_<yıl>` alanına, yüzölçümü `alan_km2` alanına yazılır. Alan, elipsoit üzerinde ölçülür. Bir il ya da ilçe birden çok objeden oluşuyorsa yoğunluk toplam alana göre hesaplanır.
- Tematik harita: yoğunluk renk sınıflarıyla, nüfus ise alanı nüfusla orantılı dairelerle gösterilir. Eşit sayıda yer veya doğal kırılım (Jenks) sınıflandırması, üç renk seçeneği.
- Sayfa düzeni: harita A4 veya A3 sayfanın tamamına yerleşir. Lejant, özet, ölçek, kuzey oku ve veri kaynağı haritanın boş bıraktığı yerlere hizalanır. İzdüşüm eşit alanlıdır. Sayfa QGIS'te açılır ve düzenlenebilir.
- Arayüz ve harita Türkçe veya İngilizce olabilir.
- Katmandaki il ve isteğe bağlı ilçe bilgisi TÜİK verisiyle eşleştirilir, sonuç `nufus_<yıl>` alanına yazılır.
- İl alanında il adı ya da plaka kodu (`35`, `06`), ilçe alanında ilçe adı ya da TÜİK ilçe kodu bulunabilir. Kodlar metin ya da sayı alanında olabilir.
- İlçe alanı boş bırakılırsa il nüfusu yazılır.
- Türkçe yazım farkları tanınır: `İZMİR`, `İzmir`, `Izmir` ve `IZMIR` aynı ildir. `Afyon`, `İçel`, `K.Maraş` gibi eski veya kısa adlar da eşleşir.
- TÜİK verisinde "Merkez" olarak geçen ilçeler `Adıyaman`, `Adıyaman Merkez` ve `Merkez` yazımlarıyla eşleşir.
- Varsayılan çıktı yeni bir geçici katmandır; GeoPackage olarak da kaydedilebilir. Kaynak katmana yazma ayrı bir seçenektir, onay ister ve katman düzenleme modundaysa çalışmaz.
- Eşleşmeyen objeler yazım önerisiyle listelenir ve CSV olarak kaydedilebilir. Yeni katmandaki `tuik_adi` alanı, objenin eşleştiği yeri gösterir.

![İllere göre nüfus değişimi](docs/degisim.png)

![İzmir ilçelerinde nüfus değişimi](docs/izmir.png)

![Hatay ilçelerinin nüfusu, orantılı daire](docs/nufus.png)

![Eklenti penceresi](docs/dialog.png)

![Eşleşmeyenler](docs/unmatched.png)

## Kurulum

- QGIS içinden: Eklentiler > Eklentileri Yönet ve Kur > "GeoRehber" araması (resmî depoda yayımlandıktan sonra).
- ZIP ile: [Releases](https://github.com/georehber/qgis-turkey-population/releases) sayfasındaki ZIP dosyası, Eklentiler > Eklentileri Yönet ve Kur > ZIP'ten Kur.

Gereksinim: QGIS 3.34 veya üstü, QGIS 4.x. Ek Python paketi gerekmez.

## Kullanım

1. GeoRehber > Nüfus Ekle (TÜİK)
2. Hazır sınırlarda düzey (iller veya ilçeler) ve yerler seçilir. Kendi katmanında il alanı ve isteğe bağlı ilçe alanı seçilir.
3. Yıl, isteğe bağlı karşılaştırma yılı, çıktı türü ve harita seçenekleri belirlenir, Çalıştır. Sonuç "GeoRehber – Nüfus" grubuna eklenir, sayfa düzeni açılır.

Harita, kaynak katmana yazma seçeneğinde hazırlanmaz.

Ölçülen alan sınır verisinin ayrıntısına ve göllerin dahil olup olmamasına bağlıdır. Bu yüzden yoğunluk, TÜİK'in yayımladığı değerden biraz farklı çıkabilir.

## Yıllar ve ilçeler

- Hazır sınırlar bugünkü 973 ilçeyi gösterir. Seçilen yılda henüz kurulmamış ilçeler boş bırakılır ve sayısı bildirilir.
- Yeni ilçeler kurulurken bazı ilçelerin sınırı değişti. 2018 öncesiyle ilçe düzeyinde karşılaştırmada fark, yalnızca nüfus hareketinden kaynaklanmayabilir.
- İl nüfusları TÜİK'in il tablosundan alınır.

## Veri

- Nüfus: TÜİK, ADNKS, [Coğrafi İstatistik Portalı](https://cip.tuik.gov.tr/).
- Sınırlar: © OpenStreetMap katkıcıları, [geoBoundaries](https://www.geoboundaries.org/) üzerinden (gbOpen TUR ADM2, 2021), sadeleştirilmiş. `boundaries.json` [ODbL 1.0](https://opendatacommons.org/licenses/odbl/1-0/) ile lisanslıdır. Hazır sınırlarla yapılan haritalarda OpenStreetMap kaynak olarak yazılmalıdır, sayfa düzeni bunu kendiliğinden ekler. Resmî sınır belgesi değildir.

Yeni yılın verisi: `python scripts/build_data.py --indir`. Ayrıntı: [data-raw/README.md](data-raw/README.md).

## Geliştirme

```
pytest tests
python-qgis.bat tests\qgis_integration.py
python scripts/build_zip.py
```

## Lisans

GPL-2.0-or-later. Bkz. [LICENSE](LICENSE). Nüfus verisi: TÜİK, ADNKS. Sınır verisi: ODbL 1.0, © OpenStreetMap katkıcıları.

## English

QGIS plugin that adds official Turkish province and district population (TÜİK ADNKS, 2007-2025) to boundaries and makes maps. Built-in boundaries of 81 provinces and 973 districts with a searchable selection list, or your own polygon layer with Turkish-aware name matching, licence plate codes and TÜİK district codes. Population density, change between two years, choropleth and proportional circle maps with a print-ready layout. Output is a new layer by default. Unmatched features are reported with spelling suggestions. Interface and maps in Turkish or English. QGIS 3.34+ and 4.x.

Boundaries: © OpenStreetMap contributors via geoBoundaries, simplified, ODbL 1.0.
