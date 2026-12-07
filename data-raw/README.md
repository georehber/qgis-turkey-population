# Ham veri

`adnks_<yıl>.csv`: TÜİK veri portalından alınan "İl ve ilçe nüfusları" tablosu
(Adrese Dayalı Nüfus Kayıt Sistemi), `|` ile ayrılmış dışa aktarım.

Eklentideki `data/population.json` dosyası bu klasörden üretilir:

```
python scripts/build_data.py data-raw/adnks_2024.csv data-raw/adnks_2025.csv
```

İl nüfusu, ilçe nüfuslarının toplamıdır. Betik 81 il ve ilçe sayısını yazdırır;
TÜİK'in açıkladığı Türkiye toplamıyla karşılaştırın (2024: 85.664.944).

Bu klasör eklenti ZIP'ine konmaz.
