import argparse
import os
import sys

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from qgis.core import QgsApplication, QgsProject, QgsVectorLayer

p = argparse.ArgumentParser()
p.add_argument("out")
p.add_argument("--polygons")
p.add_argument("--only", nargs="*")
p.add_argument("--districts", action="store_true")
p.add_argument("--compare", default="")
p.add_argument("--year")
p.add_argument("--province")
p.add_argument("--district")
p.add_argument("--constant")
p.add_argument("--kind", default="density")
p.add_argument("--method", default="quantile")
p.add_argument("--classes", type=int, default=5)
p.add_argument("--palette", default="blue")
p.add_argument("--page", default="a4l")
p.add_argument("--lang", default="tr")
p.add_argument("--dpi", type=int, default=200)
a = p.parse_args()

app = QgsApplication([], True)
app.initQgis()

from georehber_turkey_population.boundaries import Boundaries
from georehber_turkey_population.dialog import OSM_CREDIT
from georehber_turkey_population.core.population import PopulationData
from georehber_turkey_population.maker import MapOptions, make_map
from georehber_turkey_population.layout import export_png
from georehber_turkey_population.plugin import DATA_PATH, SHAPES_PATH
from georehber_turkey_population.regions import build_layer
from georehber_turkey_population.service import build_new_layer, columns_for, match_layer

data = PopulationData.from_file(DATA_PATH)
year = a.year or data.latest_year()
if a.polygons:
    layer = QgsVectorLayer(a.polygons, os.path.splitext(os.path.basename(a.polygons))[0], "ogr")
    credit = layer.name()
else:
    chosen = [data.find_province(n) for n in a.only] if a.only else list(data.provinces.values())
    units = [(q.name, d.name) for q in chosen for d in q.districts.values()] if a.districts else [
        (q.name, "") for q in chosen]
    layer = build_layer(data, Boundaries.from_file(SHAPES_PATH), units)
    a.province, a.district, credit = "il", "ilce" if a.districts else None, OSM_CREDIT
if a.constant:
    from qgis.core import QgsField
    from qgis.PyQt.QtCore import QMetaType
    layer.addExpressionField(f"'{a.constant}'", QgsField(a.province, QMetaType.Type.QString))
matches = match_layer(layer, data, year, a.province, a.district, with_area=True, compare=a.compare)
print(len(matches.results), "/", matches.total, "split:", matches.split_units)
for u in matches.unmatched[:20]:
    print("  ", u)
ranked = sorted(matches.units.values(), key=lambda u: u.density)
for u in ranked[:3] + ranked[-3:]:
    print("  ", u.label, u.population, round(u.area_km2, 1), round(u.density, 1))
out = build_new_layer(layer, columns_for(matches, year, True, True), "sample")
QgsProject.instance().addMapLayer(out)
opts = MapOptions(kind=a.kind, method=a.method, classes=a.classes, palette=a.palette, page=a.page, lang=a.lang,
                  layout=True, borders=credit)
layout = make_map(out, matches, year, opts)
print(export_png(layout, a.out, a.dpi), a.out)
sys.stdout.flush()
os._exit(0)
