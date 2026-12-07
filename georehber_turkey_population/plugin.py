import os
import traceback

from qgis.core import Qgis, QgsLayerTreeGroup, QgsProject
from qgis.PyQt.QtCore import Qt, QTimer
from qgis.PyQt.QtWidgets import QAction, QApplication, QMessageBox

from . import common
from .boundaries import Boundaries
from .common import tr
from .core.population import PopulationData
from .dialog import OUT_GPKG, OUT_IN_PLACE, PopulationDialog, UnmatchedDialog
from .maker import make_map
from .regions import DISTRICT_FIELD, DISTRICTS, PROVINCE_FIELD, build_layer
from .service import (
    AREA_FIELD,
    PopulationError,
    build_new_layer,
    columns_for,
    field_name_for,
    match_layer,
    write_into_layer,
)
from .style import CHANGE, DENSITY

DATA_PATH = os.path.join(os.path.dirname(__file__), "data", "population.json")
SHAPES_PATH = os.path.join(os.path.dirname(__file__), "data", "boundaries.json")
GROUP_NAME = "GeoRehber – Nüfus"
LAST_NEW_DISTRICT = "2018"


class TurkeyPopulationPlugin:
    def __init__(self, iface):
        self.iface = iface
        self.action = None
        self.dialog = None
        self.data = None
        self.shapes = None

    def initGui(self):
        self.action = QAction(common.icon(), "", self.iface.mainWindow())
        self.action.setObjectName("GeoRehberPopulationAction")
        self._translate_action()
        self.action.triggered.connect(self.show_dialog)
        common.add_action(self.iface, self.action)

    def _translate_action(self):
        self.action.setText(tr("Nüfus Ekle (TÜİK)"))
        self.action.setToolTip(tr("TÜİK nüfusunu il ve ilçe sınırlarına ekler, harita hazırlar"))

    def unload(self):
        self._drop_dialog()
        if self.action is not None:
            common.remove_action(self.iface, self.action)
            self.action.deleteLater()
            self.action = None

    def _drop_dialog(self):
        if self.dialog is not None:
            self.dialog.close()
            self.dialog.deleteLater()
            self.dialog = None

    @staticmethod
    def name():
        return tr("GeoRehber Nüfus")

    def show_dialog(self):
        try:
            if self.data is None:
                self.data = PopulationData.from_file(DATA_PATH)
            if self.dialog is None:
                self.dialog = PopulationDialog(self.data, self.iface.mainWindow())
                self.dialog.run_button.clicked.connect(self.run)
                self.dialog.language_box.addWidget(common.language_link(self.change_language))
            self.dialog.show()
            self.dialog.raise_()
            self.dialog.activateWindow()
        except Exception as e:
            common.log(traceback.format_exc(), Qgis.MessageLevel.Critical)
            QMessageBox.critical(self.iface.mainWindow(), self.name(), tr("Eklenti açılamadı: {e}").format(e=e))

    def change_language(self, language):
        common.set_ui_language(language)
        self._translate_action()
        QTimer.singleShot(0, self._reopen)

    def _reopen(self):
        self._drop_dialog()
        self.show_dialog()

    def run(self):
        d = self.dialog
        try:
            matches, page = self._run(d)
        except PopulationError as e:
            QMessageBox.warning(d, self.name(), str(e))
            return
        except Exception as e:
            common.log(traceback.format_exc(), Qgis.MessageLevel.Critical)
            QMessageBox.critical(d, self.name(), tr("Beklenmeyen bir hata oluştu. Ayrıntı: "
                                                    "Günlük mesajları > GeoRehber.\n\n{e}").format(e=e))
            return
        if matches is None:
            return
        self._report(d, matches)
        if page is not None:
            self.iface.openLayoutDesigner(page)

    def _report(self, d, matches):
        text = tr("{m} / {t} objeye nüfus yazıldı.").format(m=len(matches.results), t=matches.total)
        if matches.split_units:
            text += " " + tr("{n} yer birden çok objeden oluşuyor: nüfusun tamamı her objeye yazıldı, bu yüzden "
                             "sütunu toplamayın.").format(n=matches.split_units)
            if d.wants_density():
                text += " " + tr("Yoğunluk toplam alana göre hesaplandı.")
        if matches.absent:
            text += " " + tr("{n} yer {y} yılında ayrı ilçe değildi, boş bırakıldı.").format(
                n=matches.absent, y=d.year())
        if matches.no_previous:
            text += " " + tr("{n} yerin {y} nüfusu yok, değişimi hesaplanmadı.").format(
                n=matches.no_previous, y=matches.compare)
        if matches.compare and matches.compare < LAST_NEW_DISTRICT and any(r.district for r in
                                                                           matches.results.values()):
            text += " " + tr("Yeni ilçeler kurulurken bazı ilçelerin sınırı değişti. Bu ilçelerdeki değişim "
                             "yalnızca nüfus hareketinden kaynaklanmaz.")
        clean = not matches.unmatched and not matches.split_units and not matches.no_previous
        level = Qgis.MessageLevel.Success if clean else Qgis.MessageLevel.Warning
        self.iface.messageBar().pushMessage(self.name(), text, level, 8 if clean else 20)
        common.log(text)
        if len(matches.unmatched) > matches.absent:
            UnmatchedDialog(matches.unmatched, matches.total, d).exec()

    def _run(self, d):
        layer, province, district = self._ready_source(d) if d.uses_ready() else self._own_source(d)
        compare = d.compare_year()
        year, mode, options = d.year(), d.output_mode(), d.map_options()
        if options is not None and options.kind == CHANGE and not compare:
            raise PopulationError(tr("Değişim haritası için karşılaştırma yılı seçin."))
        gpkg_path = None
        if mode == OUT_GPKG:
            gpkg_path = d.gpkg_path()
            if not gpkg_path:
                raise PopulationError(tr("Lütfen GeoPackage dosyasının yerini seçin."))
        in_place = mode == OUT_IN_PLACE
        if in_place and layer.isEditable():
            raise PopulationError(tr("Katman şu anda düzenleme modunda. Önce kendi düzenlemelerinizi "
                                     "kaydedin veya iptal edin."))
        density = d.wants_density() or (options is not None and options.kind == DENSITY)
        with_area = density or (options is not None and options.layout and layer.crs().isValid())
        QApplication.setOverrideCursor(Qt.CursorShape.WaitCursor)
        try:
            matches = match_layer(layer, self.data, year, province, district, with_area, compare)
        finally:
            QApplication.restoreOverrideCursor()
        if not matches.results and matches.absent:
            raise PopulationError(tr("Seçilen yerler {y} yılında ayrı ilçe değildi. Daha yeni bir yıl "
                                     "seçin.").format(y=year))
        if not matches.results:
            value = matches.unmatched[0].province_value if matches.unmatched else ""
            raise PopulationError(tr("Hiçbir obje eşleşmedi. İl ve ilçe alanlarını doğru seçtiğinizden "
                                     "emin olun. Örnek değer: '{v}'").format(v=value))
        area = not in_place and layer.fields().indexFromName(AREA_FIELD) < 0
        columns = columns_for(matches, year, density, not in_place, area)
        if in_place:
            if not self._confirm(d, layer, columns):
                return None, None
            write_into_layer(layer, columns)
            d.save_settings()
            return matches, None
        QApplication.setOverrideCursor(Qt.CursorShape.WaitCursor)
        try:
            out = build_new_layer(layer, columns, f"{layer.name()} – {field_name_for(year)}", gpkg_path)
            self._add_to_group(out)
            page = make_map(out, matches, year, options) if options is not None else None
        finally:
            QApplication.restoreOverrideCursor()
        d.save_settings()
        return matches, page

    def _ready_source(self, d):
        QApplication.setOverrideCursor(Qt.CursorShape.WaitCursor)
        try:
            if self.shapes is None:
                self.shapes = Boundaries.from_file(SHAPES_PATH)
            layer = build_layer(self.data, self.shapes, d.picker.selected())
        finally:
            QApplication.restoreOverrideCursor()
        return layer, PROVINCE_FIELD, DISTRICT_FIELD if d.picker.level() == DISTRICTS else None

    @staticmethod
    def _own_source(d):
        layer = d.layer()
        if layer is None or not layer.isValid():
            raise PopulationError(tr("Lütfen geçerli bir poligon katmanı seçin."))
        province = d.province_field.currentField()
        if not province:
            raise PopulationError(tr("Lütfen il alanını seçin."))
        return layer, province, d.district_field.currentField() or None

    def _confirm(self, d, layer, columns):
        names = ", ".join(c.name for c in columns)
        text = tr("'{l}' katmanının kaynağına şu alanlar yazılacak ve kaydedilecek: {f}\n"
                  "Bu işlem geri alınamaz.").format(l=layer.name(), f=names)
        existing = [c.name for c in columns if layer.fields().indexFromName(c.name) >= 0]
        if existing:
            text += "\n\n" + tr("Zaten var olan alanların üzerine yazılacak: {f}").format(f=", ".join(existing))
        return QMessageBox.question(d, self.name(), text) == QMessageBox.StandardButton.Yes

    @staticmethod
    def _add_to_group(layer):
        project = QgsProject.instance()
        project.addMapLayer(layer, False)
        root = project.layerTreeRoot()
        group = root.findGroup(GROUP_NAME)
        if not isinstance(group, QgsLayerTreeGroup):
            group = root.insertGroup(0, GROUP_NAME)
        group.insertLayer(0, layer)
