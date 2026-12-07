import os
import shutil
import sys
import tempfile

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from qgis.core import (Qgis, QgsApplication, QgsCoordinateReferenceSystem, QgsFeature, QgsGeometry,
                       QgsLayoutExporter, QgsLayoutItemMap, QgsLayoutItemShape, QgsProject, QgsRenderContext,
                       QgsSettings, QgsVectorFileWriter, QgsVectorLayer)
from qgis.PyQt.QtWidgets import QApplication, QMainWindow, QMenu, QToolBar

app = QgsApplication([], True)
app.initQgis()

from georehber_turkey_population import classFactory, common
from georehber_turkey_population.core.population import PopulationData
from georehber_turkey_population.dialog import PopulationDialog, UnmatchedDialog
from georehber_turkey_population.boundaries import Boundaries
from georehber_turkey_population.plugin import DATA_PATH, SHAPES_PATH
from georehber_turkey_population.regions import DISTRICTS, PROVINCES, RegionPicker, build_layer
from georehber_turkey_population.maker import MapOptions, make_map
from georehber_turkey_population.service import (PopulationError, build_new_layer, columns_for,
                                                 match_layer, write_into_layer)

failures = []


def check(cond, label):
    print(("OK   " if cond else "FAIL ") + label)
    if not cond:
        failures.append(label)


ROWS = [("İZMİR", "KONAK"), ("Izmir", "Bornova"), ("ADIYAMAN", "Merkez"), ("Adıyaman", "Adıyaman"),
        ("Atlantis", "X"), ("Adana", None)]


def make_layer(provider="memory", path=None):
    lyr = QgsVectorLayer("Polygon?crs=EPSG:4326&field=il:string&field=ilce:string", "test", "memory")
    feats = []
    for i, (il, ilce) in enumerate(ROWS):
        f = QgsFeature(lyr.fields())
        f.setGeometry(QgsGeometry.fromWkt(f"POLYGON(({i} 0,{i+1} 0,{i+1} 1,{i} 1,{i} 0))"))
        f.setAttributes([il, ilce])
        feats.append(f)
    lyr.dataProvider().addFeatures(feats)
    return lyr


print("QGIS", Qgis.QGIS_VERSION)
data = PopulationData.from_file(DATA_PATH)
y = data.latest_year()
src = make_layer()

m = match_layer(src, data, y, "il", "ilce", with_area=True)
check(m.total == 6 and len(m.results) == 4 and len(m.unmatched) == 2, "district match counts 4/6")
mp = match_layer(src, data, y, "il")
check(len(mp.results) == 5 and len(mp.unmatched) == 1, "province match counts 5/6")
check(m.split_units == 1, "Adıyaman Merkez has two features")

cols = columns_for(m, y, density=True, names=True)
check([c.name for c in cols] == [f"nufus_{y}", "alan_km2", f"yogun_{y}", "tuik_adi"], "column names")
mem = build_new_layer(src, cols, "out")
check(mem.isValid() and mem.featureCount() == 6, "memory layer built")
rows = [f.attributes()[2:] for f in mem.getFeatures()]
check(rows[0][0] and rows[2][0] == rows[3][0] and rows[2][0] > 0, "memory values")
check(rows[2][1] == rows[3][1] and abs(rows[2][1] - 2 * rows[0][1]) < 1, "split unit uses total area")
check(abs(rows[0][1] - 12308.8) < 5, f"one degree cell at the equator is about 12309 km2: {rows[0][1]}")
check(abs(rows[2][2] - rows[2][0] / rows[2][1]) < 0.01, "density is population / area")
check(rows[2][3] == "Adıyaman Merkez" and not rows[4][0], "matched name written, unmatched left empty")
check(src.fields().names() == ["il", "ilce"], "source layer untouched")

nocrs = QgsVectorLayer("Polygon?field=il:string", "x", "memory")
nocrs.setCrs(QgsCoordinateReferenceSystem())
try:
    match_layer(nocrs, data, y, "il", with_area=True)
    check(False, "layer without CRS refused for density")
except PopulationError:
    check(True, "layer without CRS refused for density")
bad = QgsVectorLayer(f"Polygon?crs=EPSG:4326&field=il:string&field=nufus_{y}:string", "bad", "memory")
try:
    build_new_layer(bad, cols, "x")
    check(False, "text field with our name refused")
except PopulationError:
    check(True, "text field with our name refused")

tmp = tempfile.mkdtemp()
gpkg = os.path.join(tmp, "çıktı nüfus.gpkg")
out = build_new_layer(src, cols, "out_gpkg", gpkg)
check(out.isValid() and out.featureCount() == 6 and os.path.exists(gpkg), "GPKG layer written")
QgsProject.instance().addMapLayer(out)
try:
    build_new_layer(src, cols, "out_gpkg", gpkg)
    check(False, "open GPKG refused")
except PopulationError:
    check(True, "open GPKG refused")
QgsProject.instance().removeMapLayer(out.id())

for ext, driver in (("gpkg", "GPKG"), ("shp", "ESRI Shapefile")):
    path = os.path.join(tmp, f"kaynak.{ext}")
    o = QgsVectorFileWriter.SaveVectorOptions()
    o.driverName, o.fileEncoding, o.layerName = driver, "UTF-8", "kaynak"
    QgsVectorFileWriter.writeAsVectorFormatV3(src, path, QgsProject.instance().transformContext(), o)
    copy = QgsVectorLayer(path, "kaynak", "ogr")
    m2 = match_layer(copy, data, y, "il", "ilce", with_area=True)
    for _ in range(2):
        write_into_layer(copy, columns_for(m2, y, True, False, False))
    again = QgsVectorLayer(path, "r", "ogr")
    good = [f for f in again.getFeatures() if f[f"nufus_{y}"]]
    check(len(good) == 4 and all(f[f"yogun_{y}"] > 0 for f in good) and "alan_km2" not in again.fields().names(),
          f"in-place write twice saved to {ext}")
    copy.startEditing()
    try:
        write_into_layer(copy, columns_for(m2, y))
        check(False, "editable layer refused")
    except PopulationError:
        check(True, "editable layer refused")
    copy.rollBack()


def ink(layout):
    img = QgsLayoutExporter(layout).renderPageToImage(0, dpi=40)
    seen = {img.pixelColor(i, j).name() for i in range(0, img.width(), 2) for j in range(0, img.height(), 2)}
    return img.width() > 0 and len(seen) > 20


def frames(layout):
    shapes = [i for i in layout.items() if isinstance(i, QgsLayoutItemShape)]
    maps = [i for i in layout.items() if isinstance(i, QgsLayoutItemMap)]
    return len(shapes), maps[0].frameEnabled(), maps[0].sceneBoundingRect(), layout.pageCollection().page(0).rect()


manager = QgsProject.instance().layoutManager()
QgsProject.instance().addMapLayer(mem)
for kind in ("density", "population"):
    for page in ("a4l", "a4p", "a3l", "a3p"):
        for lang in ("tr", "en"):
            lay = make_map(mem, m, y, MapOptions(kind=kind, page=page, lang=lang, classes=3, borders="test"))
            check(lay is not None and ink(lay), f"layout {kind} {page} {lang}: {lay.name()}")
shapes = Boundaries.from_file(SHAPES_PATH)
picker = RegionPicker(data)
check(len(picker.selected()) == 81, "all provinces selected at start")
picker.set_level(DISTRICTS)
check(len(picker.selected()) == 973, "all districts selected at start")
picker.check_visible(False)
picker.search.setText("izmir")
picker.check_visible(True)
picker.search.setText("")
check(len(picker.selected()) == 30 and {p for p, _ in picker.selected()} == {"İzmir"}, "search then select İzmir")
izmir = picker.selected()
picker.search.setText("bornova")
picker.check_visible(False)
picker.search.setText("")
check(len(picker.selected()) == 29, "one district cleared")
picker.set_level(PROVINCES)
check(picker.selected() == [("İzmir", "")], "province level keeps partly selected province")
picker.check_visible(False)
try:
    build_layer(data, shapes, picker.selected())
    check(False, "empty selection refused")
except PopulationError:
    check(True, "empty selection refused")
everything = [(p.name, d.name) for p in data.provinces.values() for d in p.districts.values()]
country = build_layer(data, shapes, everything)
check(country.featureCount() == 973 and all(f.geometry().isGeosValid() for f in country.getFeatures()),
      "973 valid district boundaries")
for old, absent in (("2007", 73), ("2015", 3)):
    mt = match_layer(country, data, old, "il", "ilce")
    check(len(mt.unmatched) == mt.absent == absent, f"{old}: {absent} later districts reported")
mt = match_layer(country, data, y, "il", "ilce", with_area=True)
people, km2 = (sum(getattr(u, k) for u in mt.units.values()) for k in ("population", "area_km2"))
check(not mt.unmatched and people == 86092168, "country total equals the announced population")
check(abs(km2 / 780000 - 1) < 0.01, f"country area about 780 thousand km2: {km2:.0f}")
provinces = build_layer(data, shapes, [(p.name, "") for p in data.provinces.values()])
mp = match_layer(provinces, data, y, "il", None, True)
check(len(mp.results) == 81 and abs(sum(u.area_km2 for u in mp.units.values()) / km2 - 1) < 1e-6,
      "81 provinces, same area as their districts")
near = build_layer(data, shapes, izmir)
check(near.featureCount() == 30 and "İzmir" in near.name(), "İzmir district layer")
mc = match_layer(near, data, "2025", "il", "ilce", True, "2015")
unit = mc.units[("İzmir", "Konak")]
konak = data.match("2015", "İzmir", "Konak", True).population
check(unit.previous == konak and abs(unit.change - (unit.population / konak - 1) * 100) < 1e-9, "change value")
cc = columns_for(mc, "2025", False, True)
check([c.name for c in cc] == ["nufus_2025", "nufus_2015", "fark_2015", "yuzde_2015", "tuik_adi"], "change columns")
changed = build_new_layer(near, cc, "degisim")
f = next(f for f in changed.getFeatures() if f["ilce"] == "Konak")
check(f["fark_2015"] == f["nufus_2025"] - f["nufus_2015"] == unit.population - konak, "difference value")
QgsProject.instance().addMapLayer(changed)
for lang in ("tr", "en"):
    lay = make_map(changed, mc, "2025", MapOptions(kind="change", lang=lang, borders="test"))
    check(ink(lay), f"change layout: {lay.name()}")
    count, framed, rect, sheet = frames(lay)
    check(count == 1 and not framed, "one outer frame, none around the map")
    check(rect.width() == sheet.width() - 10 and rect.height() == sheet.height() - 10, "map fills the frame")
lay = make_map(changed, mc, "2025", MapOptions(kind="change", frame=False, borders="test"))
count, framed, rect, sheet = frames(lay)
check(count == 0 and not framed and rect.size() == sheet.size(), "no frame: map fills the page")
ctx = QgsRenderContext()
r = changed.renderer().clone()
r.startRender(ctx, changed.fields())
check(all(r.willRenderFeature(f, ctx) for f in changed.getFeatures()), "change: every feature falls in a class")
r.stopRender(ctx)
check(make_map(changed, match_layer(near, data, y, "il", "ilce"), y, MapOptions(kind="change")) is None,
      "no change map without a second year")
QgsProject.instance().removeMapLayer(changed.id())
for method in ("quantile", "jenks"):
    make_map(mem, m, y, MapOptions(method=method, layout=False, palette="gray"))
    labels = [r.label() for r in mem.renderer().rootRule().children()]
    check(labels[-1] == "Veri yok" and len(labels) >= 3, f"{method} classes with a no-data class: {labels}")
    ctx = QgsRenderContext()
    r = mem.renderer().clone()
    r.startRender(ctx, mem.fields())
    ok = all(r.willRenderFeature(f, ctx) for f in mem.getFeatures())
    r.stopRender(ctx)
    check(ok, f"{method}: every feature falls in a class")
check(make_map(mem, m, y, MapOptions(layout=False)) is None, "layer style without a layout")
manager.clear()
QgsProject.instance().removeMapLayer(mem.id())

QgsProject.instance().addMapLayer(src)
QgsSettings().remove("georehber/population")
dlg = PopulationDialog(data)
check(dlg.uses_ready() and not dlg.rb_in_place.isEnabled(), "built-in boundaries by default")
dlg.rb_own.setChecked(True)
check(dlg.rb_in_place.isEnabled(), "own layer can be written in place")
dlg.kind_combo.setCurrentIndex(2)
check(dlg.compare_year() == str(int(y) - 10), "change map picks a year to compare")
dlg.year_combo.setCurrentIndex(dlg.year_combo.findData("2007"))
check(dlg.compare_year() == "", "no older year before 2007")
dlg.year_combo.setCurrentIndex(0)
dlg.layer_combo.setLayer(src)
check(dlg.province_field.currentField() == "il", "province field guessed")
check(dlg.district_field.currentField() == "ilce", "district field guessed")
check(dlg.year() == y and dlg.output_mode() == "memory", "defaults")
coded = QgsVectorLayer("Polygon?crs=EPSG:4326&field=ad:string&field=plaka:integer&field=ilce_kodu:integer"
                       "&field=plaka_txt:string", "coded", "memory")
cfeats = []
for i, (pl, code, txt) in enumerate([(35, 1757, "06"), (1, 1757, "35"), (82, None, "6.5")]):
    f = QgsFeature(coded.fields())
    f.setGeometry(QgsGeometry.fromWkt(f"POLYGON(({i} 0,{i+1} 0,{i+1} 1,{i} 1,{i} 0))"))
    f.setAttributes([None, pl, code, txt])
    cfeats.append(f)
coded.dataProvider().addFeatures(cfeats)
mc = match_layer(coded, data, y, "plaka")
check(len(mc.results) == 2 and len(mc.unmatched) == 1, "integer plate field matches 2/3")
mc = match_layer(coded, data, y, "plaka_txt")
check(len(mc.results) == 2 and len(mc.unmatched) == 1, "text plate field matches 2/3")
mc = match_layer(coded, data, y, "plaka", "ilce_kodu")
check(len(mc.results) == 1 and len(mc.unmatched) == 2, "district code matches only inside its province")
QgsProject.instance().addMapLayer(coded)
dlg.layer_combo.setLayer(coded)
check(dlg.province_field.currentField() == "plaka", "plate field guessed")
check(dlg.district_field.currentField() == "ilce_kodu", "district code field guessed")
dlg.province_field.setField("plaka")
check(dlg.province_field.currentField() == "plaka", "integer field selectable")
dlg.layer_combo.setLayer(src)
QgsProject.instance().removeMapLayer(coded.id())
ud = UnmatchedDialog(m.unmatched, m.total)
check(ud is not None, "unmatched dialog builds")


class Bar:
    def pushMessage(self, *a):
        print("   messageBar:", a[1])


opened = []


class FakeIface:
    def __init__(self):
        self.win = QMainWindow()
        self.help = self.win.menuBar().addMenu("Help")

    def mainWindow(self):
        return self.win

    def helpMenu(self):
        return self.help

    def addToolBar(self, name):
        return self.win.addToolBar(name)

    def messageBar(self):
        return Bar()

    def openLayoutDesigner(self, layout):
        opened.append(layout.name())


QgsSettings().remove("georehber/population")
UnmatchedDialog.exec = lambda self: 0
iface = FakeIface()
for round_ in range(2):
    p = classFactory(iface)
    p.initGui()
    menus = iface.win.menuBar().findChildren(QMenu, common.MENU_NAME)
    bars = iface.win.findChildren(QToolBar, common.TOOLBAR_NAME)
    check(len(menus) == 1 and len(bars) == 1, f"round {round_}: one GeoRehber menu and toolbar")
    acts = [a.text() for a in iface.win.menuBar().actions()]
    check(acts.index("GeoRehber") < acts.index("Help"), f"round {round_}: menu before Help")
    p.show_dialog()
    p.dialog.rb_own.setChecked(True)
    p.dialog.layer_combo.setLayer(src)
    p.run()
    grp = QgsProject.instance().layerTreeRoot().findGroup("GeoRehber – Nüfus")
    check(grp is not None and len(grp.findLayers()) == 5 * round_ + 1, f"round {round_}: output in group")
    check(len(opened) == 4 * round_ + 1, f"round {round_}: layout opened")
    p.dialog.kind_combo.setCurrentIndex(1)
    p.run()
    p.dialog.map_group.setChecked(False)
    p.run()
    p.dialog.map_group.setChecked(True)
    p.dialog.kind_combo.setCurrentIndex(0)
    for language, title in (("en", "GeoRehber Turkey Population"), ("tr", "GeoRehber Nüfus")):
        p.change_language(language)
        app.processEvents()
        check(p.dialog.windowTitle() == title, f"round {round_}: dialog in {language}")
    check(not p.dialog.map_group.isChecked(), f"round {round_}: settings remembered")
    p.dialog.map_group.setChecked(True)
    p.dialog.layer_combo.setLayer(src)
    p.run()
    before = len(opened)
    p.dialog.rb_ready.setChecked(True)
    p.dialog.kind_combo.setCurrentIndex(2)
    p.run()
    check(len(opened) == before + 1 and "2015-2025" in opened[-1], f"round {round_}: built-in boundaries change map")
    p.dialog.kind_combo.setCurrentIndex(0)
    p.dialog.compare_combo.setCurrentIndex(0)
    p.dialog.rb_own.setChecked(True)
    p.dialog.save_settings()
    p.unload()
    app.processEvents()
    check(not iface.win.menuBar().findChildren(QMenu, common.MENU_NAME), f"round {round_}: menu removed")

QgsProject.instance().clear()
shutil.rmtree(tmp, ignore_errors=True)
print("\nRESULT:", "FAIL " + str(failures) if failures else "ALL OK")
for w in QApplication.topLevelWidgets():
    w.close()
    w.deleteLater()
app.processEvents()
sys.stdout.flush()
sys.stderr.flush()
app.exitQgis()
os._exit(1 if failures else 0)
