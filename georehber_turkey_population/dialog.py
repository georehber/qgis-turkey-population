import csv

from qgis.core import Qgis, QgsFieldProxyModel, QgsVectorLayer
from qgis.gui import QgsFieldComboBox, QgsFileWidget, QgsMapLayerComboBox
from qgis.PyQt.QtWidgets import (
    QButtonGroup,
    QComboBox,
    QDialog,
    QFileDialog,
    QFormLayout,
    QGroupBox,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QMessageBox,
    QPushButton,
    QRadioButton,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
)

from . import common
from .core.normalize import fold
from .service import field_name_for

CTX = "GeoRehberPopulation"

OUT_MEMORY = "memory"
OUT_GPKG = "gpkg"
OUT_IN_PLACE = "in_place"

PROVINCE_FIELD_GUESSES = ["il", "iladi", "iladı", "il_adi", "ad_il", "province", "adm1tr", "adm1_tr",
                          "name1", "name_1", "adm1name", "adm1_en", "nl_name_1", "sehir",
                          "plaka", "plaka_kodu", "il_kodu", "ilkodu", "il_kod"]
DISTRICT_FIELD_GUESSES = ["ilce", "ilceadi", "ilce_adi", "ad_ilce", "district", "adm2tr", "adm2_tr",
                          "name2", "name_2", "adm2name", "adm2_en", "nl_name_2",
                          "ilce_kodu", "ilcekodu", "ilce_kod"]
FIELD_FILTER = QgsFieldProxyModel.Filter.String | QgsFieldProxyModel.Filter.Numeric


def tr(text):
    return common.tr(text, CTX)


def _guess_field(layer, guesses):
    if layer is None:
        return ""
    names = {fold(f.name()): f.name() for f in reversed(list(layer.fields()))}
    for g in guesses:
        hit = names.get(fold(g))
        if hit:
            return hit
    return ""


class PopulationDialog(QDialog):
    def __init__(self, data, parent=None):
        super().__init__(parent)
        self.data = data
        self.setWindowTitle(tr("GeoRehber Nüfus"))
        self.setMinimumWidth(460)

        root = QVBoxLayout(self)
        root.addWidget(common.header(
            tr("GeoRehber Nüfus"),
            tr("İl ve ilçe poligonlarına TÜİK nüfusunu ekler.")))

        g1 = QGroupBox(tr("1. Girdi"))
        f1 = QFormLayout(g1)
        self.layer_combo = QgsMapLayerComboBox()
        self.layer_combo.setFilters(Qgis.LayerFilter.PolygonLayer)
        self.province_field = QgsFieldComboBox()
        self.province_field.setFilters(FIELD_FILTER)
        self.district_field = QgsFieldComboBox()
        self.district_field.setFilters(FIELD_FILTER)
        self.district_field.setAllowEmptyFieldName(True)
        self.district_field.setToolTip(tr("İlçe adı ya da TÜİK ilçe kodu. Boş bırakılırsa il nüfusu yazılır."))
        f1.addRow(tr("Poligon katmanı:"), self.layer_combo)
        self.province_field.setToolTip(tr("İl adı ya da plaka kodu (1-81)."))
        f1.addRow(tr("İl alanı:"), self.province_field)
        f1.addRow(tr("İlçe alanı:"), self.district_field)
        hint = QLabel(tr("İl alanında ad ya da plaka kodu, ilçe alanında ad ya da TÜİK ilçe kodu "
                         "olabilir. İlçe alanı boş bırakılırsa her poligona il nüfusu yazılır."))
        hint.setWordWrap(True)
        hint.setEnabled(False)
        f1.addRow("", hint)
        root.addWidget(g1)

        g2 = QGroupBox(tr("2. Ayarlar"))
        f2 = QFormLayout(g2)
        self.year_combo = QComboBox()
        for y in data.years():
            self.year_combo.addItem(y, y)
        self.field_label = QLabel()
        f2.addRow(tr("Nüfus yılı:"), self.year_combo)
        f2.addRow(tr("Yazılacak alan:"), self.field_label)
        root.addWidget(g2)

        g3 = QGroupBox(tr("3. Çıktı"))
        v3 = QVBoxLayout(g3)
        self.rb_memory = QRadioButton(tr("Yeni geçici katman (önerilen)"))
        self.rb_gpkg = QRadioButton(tr("Yeni GeoPackage dosyası"))
        self.rb_in_place = QRadioButton(tr("Seçilen katmanın kendisine yaz"))
        self.rb_memory.setChecked(True)
        self.out_group = QButtonGroup(self)
        for rb in (self.rb_memory, self.rb_gpkg, self.rb_in_place):
            self.out_group.addButton(rb)
        self.gpkg_widget = QgsFileWidget()
        self.gpkg_widget.setStorageMode(QgsFileWidget.StorageMode.SaveFile)
        self.gpkg_widget.setFilter("GeoPackage (*.gpkg)")
        self.gpkg_widget.setEnabled(False)
        self.in_place_warn = QLabel(tr("Dikkat: Kaynak dosya kalıcı olarak değişir. "
                                       "Çalıştırmadan önce onay istenir."))
        self.in_place_warn.setWordWrap(True)
        self.in_place_warn.setVisible(False)
        v3.addWidget(self.rb_memory)
        v3.addWidget(self.rb_gpkg)
        v3.addWidget(self.gpkg_widget)
        v3.addWidget(self.rb_in_place)
        v3.addWidget(self.in_place_warn)
        root.addWidget(g3)

        root.addStretch(1)

        bottom = QHBoxLayout()
        bottom.addWidget(common.help_link())
        bottom.addStretch(1)
        self.run_button = QPushButton(tr("Çalıştır"))
        self.run_button.setDefault(True)
        close_button = QPushButton(tr("Kapat"))
        close_button.clicked.connect(self.reject)
        bottom.addWidget(self.run_button)
        bottom.addWidget(close_button)
        root.addLayout(bottom)

        self.layer_combo.layerChanged.connect(self._layer_changed)
        self.year_combo.currentIndexChanged.connect(self._update_field_label)
        self.rb_gpkg.toggled.connect(self.gpkg_widget.setEnabled)
        self.rb_in_place.toggled.connect(self.in_place_warn.setVisible)
        self._layer_changed(self.layer_combo.currentLayer())
        self._update_field_label()


    def _layer_changed(self, layer):
        self.province_field.setLayer(layer)
        self.district_field.setLayer(layer)
        p = _guess_field(layer, PROVINCE_FIELD_GUESSES)
        if p:
            self.province_field.setField(p)
        self.district_field.setField(_guess_field(layer, DISTRICT_FIELD_GUESSES))

    def _update_field_label(self):
        self.field_label.setText(f"<code>{field_name_for(self.year())}</code>")

    def layer(self):
        lyr = self.layer_combo.currentLayer()
        if isinstance(lyr, QgsVectorLayer):
            return lyr
        return None

    def year(self):
        return self.year_combo.currentData()

    def output_mode(self):
        if self.rb_gpkg.isChecked():
            return OUT_GPKG
        if self.rb_in_place.isChecked():
            return OUT_IN_PLACE
        return OUT_MEMORY

    def gpkg_path(self):
        p = self.gpkg_widget.filePath().strip()
        if p and not p.lower().endswith(".gpkg"):
            p += ".gpkg"
        return p


class UnmatchedDialog(QDialog):

    HEADERS = ["Obje ID", "İl (katmandaki)", "İlçe (katmandaki)", "Sorun"]

    def __init__(self, result, parent=None):
        super().__init__(parent)
        self.result = result
        self.setWindowTitle(tr("GeoRehber Nüfus: eşleşmeyenler"))
        self.resize(620, 420)
        v = QVBoxLayout(self)
        v.addWidget(QLabel(tr("{m} / {t} obje eşleşti. {u} obje eşleşmedi, nüfus alanı boş bırakıldı.")
                           .format(m=result.matched, t=result.total, u=len(result.unmatched))))
        table = QTableWidget(len(result.unmatched), 4)
        table.setHorizontalHeaderLabels([tr(h) for h in self.HEADERS])
        table.verticalHeader().setVisible(False)
        table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        for r, u in enumerate(result.unmatched):
            for c, val in enumerate((u.fid, u.province_value, u.district_value, tr(u.reason))):
                table.setItem(r, c, QTableWidgetItem(str(val)))
        table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.ResizeToContents)
        table.horizontalHeader().setStretchLastSection(True)
        v.addWidget(table, 1)
        h = QHBoxLayout()
        h.addStretch(1)
        save = QPushButton(tr("CSV olarak kaydet"))
        save.clicked.connect(self._save_csv)
        close = QPushButton(tr("Kapat"))
        close.clicked.connect(self.accept)
        h.addWidget(save)
        h.addWidget(close)
        v.addLayout(h)

    def _save_csv(self):
        path, _ = QFileDialog.getSaveFileName(self, tr("CSV olarak kaydet"), "eslesmeyenler.csv",
                                              "CSV (*.csv)")
        if not path:
            return
        try:
            with open(path, "w", encoding="utf-8-sig", newline="") as f:
                w = csv.writer(f, delimiter=";")
                w.writerow(self.HEADERS)
                for u in self.result.unmatched:
                    w.writerow([u.fid, u.province_value, u.district_value, u.reason])
        except OSError as e:
            QMessageBox.warning(self, tr("GeoRehber Nüfus"), tr("Dosya yazılamadı:\n{e}").format(e=e))
