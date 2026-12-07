# Ham veri

- `tuik_il.json`, `tuik_ilce.json`: TÜİK Coğrafi İstatistik Portalı'ndan alınan il ve ilçe nüfusları (ADNKS, 2007-2025).
- `adnks_2024.csv`: TÜİK'in "İl ve ilçe nüfusları" tablosu. İlçe kodlarının adları buradan okunur, 2024 değerleri portal verisiyle karşılaştırılır.

`data/population.json` dosyasını üretmek için:

```
python scripts/build_data.py
python scripts/build_data.py --indir
```

`--indir` portaldaki güncel tabloyu indirir. Betik her yıl için ilçe toplamının il toplamına eşit olduğunu denetler, yeni bir ilçe kodu görürse durur.

`data/boundaries.json` dosyasını üretmek için geoBoundaries gbOpen TUR ADM2 (TopoJSON) ve ADM1 (GeoJSON) dosyaları indirilir. ADM1 yalnızca ilçenin hangi ilde olduğunu bulmak için kullanılır.

```
python-qgis.bat scripts/build_boundaries.py geoBoundaries-TUR-ADM2.topojson geoBoundaries-TUR-ADM1.geojson
```

Bu klasör eklenti ZIP'ine konmaz.
