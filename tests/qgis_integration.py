import os
import shutil
import sys
import tempfile

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from qgis.core import (Qgis, QgsApplication, QgsFeature, QgsField, QgsGeometry, QgsProject,
                       QgsVectorLayer)
from qgis.PyQt.QtWidgets import QApplication, QMainWindow, QMenu, QToolBar

app = QgsApplication([], True)
app.initQgis()

from georehber_turkey_population import classFactory, common
from georehber_turkey_population.core.population import PopulationData
from georehber_turkey_population.dialog import PopulationDialog, UnmatchedDialog
from georehber_turkey_population.plugin import DATA_PATH
from georehber_turkey_population.service import (PopulationError, RunResult, build_new_layer,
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

values, unmatched, total = match_layer(src, data, y, "il", "ilce")
check(total == 6 and len(values) == 4 and len(unmatched) == 2, "district match counts 4/6")
values_il, unm_il, _ = match_layer(src, data, y, "il")
check(len(values_il) == 5 and len(unm_il) == 1, "province match counts 5/6")

mem = build_new_layer(src, values, "nufus_2024", "out")
check(mem.isValid() and mem.featureCount() == 6, "memory layer built")
pops = [f["nufus_2024"] for f in mem.getFeatures()]
check(pops[0] and pops[2] == pops[3] and pops[2] > 0, f"memory values {pops}")
check("nufus_2024" not in src.fields().names(), "source layer untouched")

tmp = tempfile.mkdtemp()
gpkg = os.path.join(tmp, "çıktı nüfus.gpkg")
out = build_new_layer(src, values, "nufus_2024", "out_gpkg", gpkg)
check(out.isValid() and out.featureCount() == 6 and os.path.exists(gpkg), "GPKG layer written")
QgsProject.instance().addMapLayer(out)
try:
    build_new_layer(src, values, "nufus_2024", "out_gpkg", gpkg)
    check(False, "open GPKG refused")
except PopulationError:
    check(True, "open GPKG refused")
QgsProject.instance().removeMapLayer(out.id())

gpkg2 = os.path.join(tmp, "kaynak.gpkg")
copy = build_new_layer(src, {}, "dummy", "kaynak", gpkg2)
copy = QgsVectorLayer(f"{gpkg2}|layername=kaynak", "kaynak", "ogr")
v2, _, _ = match_layer(copy, data, y, "il", "ilce")
write_into_layer(copy, v2, "nufus_2024")
reread = QgsVectorLayer(f"{gpkg2}|layername=kaynak", "r", "ogr")
check("nufus_2024" in reread.fields().names() and
      sum(1 for f in reread.getFeatures() if f["nufus_2024"]) == 4, "in-place write saved to file")
copy.startEditing()
try:
    write_into_layer(copy, v2, "nufus_2024")
    check(False, "editable layer refused")
except PopulationError:
    check(True, "editable layer refused")
copy.rollBack()

QgsProject.instance().addMapLayer(src)
dlg = PopulationDialog(data)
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
vp, up, _ = match_layer(coded, data, y, "plaka")
check(len(vp) == 2 and len(up) == 1, "integer plate field matches 2/3")
vt, ut, _ = match_layer(coded, data, y, "plaka_txt")
check(len(vt) == 2 and len(ut) == 1, "text plate field matches 2/3")
vd, ud_, _ = match_layer(coded, data, y, "plaka", "ilce_kodu")
check(len(vd) == 1 and len(ud_) == 2, "district code matches only inside its province")
QgsProject.instance().addMapLayer(coded)
dlg.layer_combo.setLayer(coded)
check(dlg.province_field.currentField() == "plaka", "plate field guessed")
check(dlg.district_field.currentField() == "ilce_kodu", "district code field guessed")
dlg.province_field.setField("plaka")
check(dlg.province_field.currentField() == "plaka", "integer field selectable")
dlg.layer_combo.setLayer(src)
QgsProject.instance().removeMapLayer(coded.id())
ud = UnmatchedDialog(RunResult(mem, "nufus_2024", y, total, len(values), unmatched))
check(ud is not None, "unmatched dialog builds")


class Bar:
    def pushMessage(self, *a):
        print("   messageBar:", a[1])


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
    p.dialog.layer_combo.setLayer(src)
    p.run()
    grp = QgsProject.instance().layerTreeRoot().findGroup("GeoRehber – Nüfus")
    check(grp is not None and len(grp.findLayers()) == round_ + 1, f"round {round_}: output in group")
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
