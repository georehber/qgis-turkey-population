import os
import traceback

from qgis.core import Qgis, QgsLayerTreeGroup, QgsProject
from qgis.PyQt.QtWidgets import QAction, QMessageBox

from . import common
from .core.population import PopulationData
from .dialog import OUT_GPKG, OUT_IN_PLACE, PopulationDialog, UnmatchedDialog, tr
from .service import (
    PopulationError,
    RunResult,
    build_new_layer,
    field_name_for,
    match_layer,
    write_into_layer,
)

DATA_PATH = os.path.join(os.path.dirname(__file__), "data", "population.json")
TITLE = "GeoRehber Nüfus"
GROUP_NAME = "GeoRehber – Nüfus"


class TurkeyPopulationPlugin:
    def __init__(self, iface):
        self.iface = iface
        self.action = None
        self.dialog = None
        self.data = None


    def initGui(self):
        self.action = QAction(common.icon(), tr("Nüfus Ekle (TÜİK)"), self.iface.mainWindow())
        self.action.setObjectName("GeoRehberPopulationAction")
        self.action.setToolTip(tr("İl ve ilçe poligonlarına TÜİK nüfusunu ekler"))
        self.action.triggered.connect(self.show_dialog)
        common.add_action(self.iface, self.action)

    def unload(self):
        if self.dialog is not None:
            self.dialog.close()
            self.dialog.deleteLater()
            self.dialog = None
        if self.action is not None:
            common.remove_action(self.iface, self.action)
            self.action.deleteLater()
            self.action = None


    def show_dialog(self):
        try:
            if self.data is None:
                self.data = PopulationData.from_file(DATA_PATH)
            if self.dialog is None:
                self.dialog = PopulationDialog(self.data, self.iface.mainWindow())
                self.dialog.run_button.clicked.connect(self.run)
            self.dialog.show()
            self.dialog.raise_()
            self.dialog.activateWindow()
        except Exception as e:
            common.log(traceback.format_exc(), Qgis.MessageLevel.Critical)
            QMessageBox.critical(self.iface.mainWindow(), TITLE,
                                 tr("Eklenti açılamadı: {e}").format(e=e))

    def run(self):
        d = self.dialog
        try:
            result = self._run(d)
        except PopulationError as e:
            QMessageBox.warning(d, TITLE, str(e))
            return
        except Exception as e:
            common.log(traceback.format_exc(), Qgis.MessageLevel.Critical)
            QMessageBox.critical(d, TITLE, tr("Beklenmeyen bir hata oluştu. Ayrıntı: "
                                              "Günlük mesajları > GeoRehber.\n\n{e}").format(e=e))
            return
        if result is None:
            return
        msg = tr("{m} / {t} objeye {f} alanı yazıldı.").format(
            m=result.matched, t=result.total, f=result.field_name)
        level = Qgis.MessageLevel.Success if not result.unmatched else Qgis.MessageLevel.Warning
        self.iface.messageBar().pushMessage(TITLE, msg, level, 8)
        common.log(msg)
        if result.unmatched:
            UnmatchedDialog(result, d).exec()

    def _run(self, d):
        layer = d.layer()
        if layer is None or not layer.isValid():
            raise PopulationError(tr("Lütfen geçerli bir poligon katmanı seçin."))
        province_field = d.province_field.currentField()
        if not province_field:
            raise PopulationError(tr("Lütfen il adı alanını seçin. Katmanda metin türünde bir alan olmalı."))
        district_field = d.district_field.currentField() or None
        year = d.year()
        fname = field_name_for(year)
        mode = d.output_mode()

        gpkg_path = None
        if mode == OUT_GPKG:
            gpkg_path = d.gpkg_path()
            if not gpkg_path:
                raise PopulationError(tr("Lütfen GeoPackage dosyasının yerini seçin."))

        if mode == OUT_IN_PLACE:
            if layer.isEditable():
                raise PopulationError(tr("Katman şu anda düzenleme modunda. Önce kendi "
                                         "düzenlemelerinizi kaydedin veya iptal edin."))
            exists = layer.fields().indexFromName(fname) >= 0
            text = tr("'{l}' katmanının kaynağına {f} alanı yazılacak ve kaydedilecek.\n"
                      "Bu işlem geri alınamaz.").format(l=layer.name(), f=fname)
            if exists:
                text += "\n\n" + tr("Bu alan zaten var; mevcut değerlerin üzerine yazılacak.")
            if QMessageBox.question(d, TITLE, text) != QMessageBox.StandardButton.Yes:
                return None

        values, unmatched, total = match_layer(layer, self.data, year, province_field, district_field)
        if not values:
            raise PopulationError(tr("Hiçbir obje eşleşmedi. İl/ilçe alanlarını doğru seçtiğinizden "
                                     "emin olun. Örnek değer: '{v}'").format(
                v=unmatched[0].province_value if unmatched else ""))

        if mode == OUT_IN_PLACE:
            out_layer = write_into_layer(layer, values, fname)
        else:
            name = f"{layer.name()} – {fname}"
            out_layer = build_new_layer(layer, values, fname, name, gpkg_path)
            self._add_to_group(out_layer)

        return RunResult(out_layer, fname, year, total, len(values), unmatched)

    def _add_to_group(self, layer):
        project = QgsProject.instance()
        project.addMapLayer(layer, False)
        root = project.layerTreeRoot()
        group = root.findGroup(GROUP_NAME)
        if not isinstance(group, QgsLayerTreeGroup):
            group = root.insertGroup(0, GROUP_NAME)
        group.insertLayer(0, layer)
