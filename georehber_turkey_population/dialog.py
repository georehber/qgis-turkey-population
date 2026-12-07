import csv

from qgis.core import Qgis, QgsFieldProxyModel, QgsSettings, QgsVectorLayer
from qgis.gui import QgsFieldComboBox, QgsFileWidget, QgsMapLayerComboBox
from qgis.PyQt.QtCore import QSize
from qgis.PyQt.QtGui import QColor, QIcon, QPainter, QPixmap
from qgis.PyQt.QtWidgets import (
    QButtonGroup,
    QCheckBox,
    QDialog,
    QFileDialog,
    QFormLayout,
    QGridLayout,
    QGroupBox,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPushButton,
    QRadioButton,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from . import common
from .common import tr
from .core import classes
from .core.normalize import fold
from .maker import MapOptions
from .regions import DISTRICTS, PROVINCES, RegionPicker
from .style import CHANGE, DENSITY, JENKS, POPULATION, QUANTILE
from .widgets import ComboBox

SETTINGS = "georehber/population/"

OSM_CREDIT = "© OpenStreetMap, ODbL"
READY, OWN = "ready", "own"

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


def _guess_field(layer, guesses):
    if layer is None:
        return ""
    names = {fold(f.name()): f.name() for f in reversed(list(layer.fields()))}
    for g in guesses:
        hit = names.get(fold(g))
        if hit:
            return hit
    return ""


def _bool(value):
    return value if isinstance(value, bool) else str(value).lower() in ("true", "1", "yes")


def palette_icon(palette):
    pix = QPixmap(60, 14)
    p = QPainter(pix)
    for i, c in enumerate(classes.ramp_colors(6, palette)):
        p.fillRect(i * 10, 0, 10, 14, QColor(*c))
    p.end()
    return QIcon(pix)


def _hint(text):
    label = QLabel(text)
    label.setWordWrap(True)
    label.setEnabled(False)
    return label


class PopulationDialog(QDialog):
    def __init__(self, data, parent=None):
        super().__init__(parent)
        self.data = data
        self.setWindowTitle(tr("GeoRehber Nüfus"))
        s = QgsSettings()

        root = QVBoxLayout(self)
        root.addWidget(common.header(
            tr("GeoRehber Nüfus"),
            tr("TÜİK nüfusunu il ve ilçe sınırlarına ekler, yoğunluğu ve değişimi hesaplar, harita hazırlar.")))
        columns = QGridLayout()
        columns.setHorizontalSpacing(12)
        columns.setColumnStretch(0, 1)
        columns.setColumnStretch(1, 1)
        left, right = QVBoxLayout(), QVBoxLayout()
        left.addWidget(self._input_group(s), 1)
        left.addWidget(self._output_group(s))
        right.addWidget(self._map_group(s))
        right.addStretch(1)
        columns.addLayout(left, 0, 0)
        columns.addLayout(right, 0, 1)
        root.addLayout(columns, 1)

        bottom = QHBoxLayout()
        bottom.addWidget(common.help_link(tr("Yardım")))
        self.language_box = QHBoxLayout()
        bottom.addSpacing(8)
        bottom.addLayout(self.language_box)
        bottom.addSpacing(8)
        source = QLabel(tr("Veri: TÜİK, ADNKS"))
        source.setEnabled(False)
        bottom.addWidget(source)
        bottom.addStretch(1)
        self.run_button = QPushButton(tr("Çalıştır"))
        self.run_button.setDefault(True)
        self.close_button = QPushButton(tr("Kapat"))
        self.close_button.setAutoDefault(False)
        self.close_button.clicked.connect(self.close)
        bottom.addWidget(self.run_button)
        bottom.addWidget(self.close_button)
        root.addLayout(bottom)
        self.resize(860, 640)

        self.layer_combo.layerChanged.connect(self._layer_changed)
        self._layer_changed(self.layer_combo.currentLayer())
        self._kind_changed()

    def _input_group(self, s):
        group = QGroupBox(tr("1. Girdi"))
        box = QVBoxLayout(group)
        self.rb_ready = QRadioButton(tr("Hazır il ve ilçe sınırları"))
        self.rb_own = QRadioButton(tr("Kendi poligon katmanım"))
        self.source_group = QButtonGroup(self)
        row = QHBoxLayout()
        for rb in (self.rb_ready, self.rb_own):
            self.source_group.addButton(rb)
            row.addWidget(rb)
        row.addStretch(1)
        box.addLayout(row)
        self.ready_box, self.own_box = QWidget(), QWidget()
        ready = QFormLayout(self.ready_box)
        ready.setContentsMargins(0, 0, 0, 0)
        self.level_combo = self._combo(((tr("İller"), PROVINCES), (tr("İlçeler"), DISTRICTS)),
                                       s.value(SETTINGS + "level", PROVINCES))
        self.picker = RegionPicker(self.data)
        self.picker.set_level(self.level_combo.currentData())
        self.level_combo.currentIndexChanged.connect(
            lambda _: self.picker.set_level(self.level_combo.currentData()))
        ready.addRow(tr("Düzey:"), self.level_combo)
        ready.addRow(self.picker)
        form = QFormLayout(self.own_box)
        form.setContentsMargins(0, 0, 0, 0)
        self.layer_combo = QgsMapLayerComboBox()
        self.layer_combo.setFilters(Qgis.LayerFilter.PolygonLayer)
        self.province_field = QgsFieldComboBox()
        self.province_field.setFilters(FIELD_FILTER)
        self.province_field.setToolTip(tr("İl adı ya da plaka kodu (1-81)."))
        self.district_field = QgsFieldComboBox()
        self.district_field.setFilters(FIELD_FILTER)
        self.district_field.setAllowEmptyFieldName(True)
        self.district_field.setToolTip(tr("İlçe adı ya da TÜİK ilçe kodu. Boş bırakılırsa il nüfusu yazılır."))
        form.addRow(tr("Poligon katmanı:"), self.layer_combo)
        form.addRow(tr("İl alanı:"), self.province_field)
        form.addRow(tr("İlçe alanı:"), self.district_field)
        form.addRow(_hint(tr("İl alanında ad ya da plaka kodu, ilçe alanında ad ya da TÜİK ilçe kodu olabilir. "
                             "İlçe alanı boş bırakılırsa il nüfusu yazılır.")))
        box.addWidget(self.ready_box, 1)
        box.addWidget(self.own_box)
        self.year_combo = self._combo([(y, y) for y in self.data.years()], self.data.latest_year())
        self.compare_combo = self._combo([], "")
        self.compare_combo.setToolTip(tr("Seçilirse iki yıl arasındaki fark ve yüzde değişim de yazılır."))
        self.year_combo.currentIndexChanged.connect(self._fill_compare)
        self._fill_compare()
        years = QFormLayout()
        years.addRow(tr("Nüfus yılı:"), self.year_combo)
        years.addRow(tr("Karşılaştırma yılı:"), self.compare_combo)
        box.addLayout(years)
        own = s.value(SETTINGS + "source", READY) == OWN
        (self.rb_own if own else self.rb_ready).setChecked(True)
        self.rb_ready.toggled.connect(self._update_state)
        return group

    def _fill_compare(self, *_):
        current = self.compare_combo.currentData()
        self.compare_combo.clear()
        self.compare_combo.addItem(tr("Yok"), "")
        for y in self.data.years():
            if y < self.year_combo.currentData():
                self.compare_combo.addItem(y, y)
        self.compare_combo.setCurrentIndex(max(self.compare_combo.findData(current), 0))

    def _kind_changed(self, *_):
        if self.kind_combo.currentData() == CHANGE and not self.compare_combo.currentData():
            older = str(int(self.year_combo.currentData()) - 10)
            i = self.compare_combo.findData(older)
            self.compare_combo.setCurrentIndex(i if i > 0 else self.compare_combo.count() - 1)
        self._update_state()

    def _output_group(self, s):
        group = QGroupBox(tr("2. Çıktı"))
        box = QVBoxLayout(group)
        self.density_check = QCheckBox(tr("Nüfus yoğunluğunu da hesapla (kişi/km²)"))
        self.density_check.setToolTip(tr("Alan, poligonlardan elipsoit üzerinde ölçülür. TÜİK'in yayımladığı "
                                         "yoğunluktan biraz farklı olabilir."))
        self.density_check.setChecked(_bool(s.value(SETTINGS + "density", True)))
        self.rb_memory = QRadioButton(tr("Yeni geçici katman (önerilen)"))
        self.rb_gpkg = QRadioButton(tr("Yeni GeoPackage dosyası"))
        self.rb_in_place = QRadioButton(tr("Seçilen katmanın kendisine yaz"))
        self.rb_memory.setChecked(True)
        self.out_group = QButtonGroup(self)
        self.gpkg_widget = QgsFileWidget()
        self.gpkg_widget.setStorageMode(QgsFileWidget.StorageMode.SaveFile)
        self.gpkg_widget.setFilter("GeoPackage (*.gpkg)")
        self.in_place_warn = QLabel(tr("Dikkat: Kaynak dosya kalıcı olarak değişir ve harita hazırlanmaz. "
                                       "Çalıştırmadan önce onay istenir."))
        self.in_place_warn.setWordWrap(True)
        box.addWidget(self.density_check)
        for w in (self.rb_memory, self.rb_gpkg):
            box.addWidget(w)
        box.addWidget(self.gpkg_widget)
        box.addWidget(self.rb_in_place)
        box.addWidget(self.in_place_warn)
        for rb in (self.rb_memory, self.rb_gpkg, self.rb_in_place):
            self.out_group.addButton(rb)
            rb.toggled.connect(self._update_state)
        return group

    def _map_group(self, s):
        self.map_group = QGroupBox(tr("3. Harita hazırla"))
        self.map_group.setCheckable(True)
        self.map_group.setChecked(_bool(s.value(SETTINGS + "map", True)))
        form = QFormLayout(self.map_group)
        self.kind_combo = self._combo((
            (tr("Nüfus yoğunluğu (renk)"), DENSITY), (tr("Nüfus (orantılı daire)"), POPULATION),
            (tr("İki yıl arası nüfus değişimi (%)"), CHANGE),
        ), s.value(SETTINGS + "kind", DENSITY))
        self.kind_combo.currentIndexChanged.connect(self._kind_changed)
        self.method_combo = self._combo((
            (tr("Her sınıfta eşit sayıda yer"), QUANTILE), (tr("Doğal kırılım (Jenks)"), JENKS),
        ), s.value(SETTINGS + "method", QUANTILE))
        self.classes_combo = self._combo([(str(n), n) for n in range(3, 8)], int(s.value(SETTINGS + "classes", 5)))
        self.palette_combo = self._combo((
            (tr("Mavi"), "blue"), (tr("Sarı kırmızı"), "warm"), (tr("Siyah beyaz baskı"), "gray"),
        ), s.value(SETTINGS + "palette", "blue"))
        self.palette_combo.setIconSize(QSize(60, 14))
        for i in range(self.palette_combo.count()):
            self.palette_combo.setItemIcon(i, palette_icon(self.palette_combo.itemData(i)))
        self.labels_check = QCheckBox(tr("Yer adları"))
        self.labels_check.setChecked(_bool(s.value(SETTINGS + "labels", True)))
        self.frame_check = QCheckBox(tr("Dış çerçeve"))
        self.frame_check.setChecked(_bool(s.value(SETTINGS + "frame", True)))
        self.layout_check = QCheckBox(tr("Baskıya hazır sayfa düzeni aç"))
        self.layout_check.setChecked(_bool(s.value(SETTINGS + "layout", True)))
        self.layout_check.toggled.connect(self._update_state)
        self.title_edit = QLineEdit()
        self.title_edit.setPlaceholderText(tr("Boş bırakılırsa kendiliğinden yazılır"))
        self.page_combo = self._combo((
            (tr("A4 yatay"), "a4l"), (tr("A4 dikey"), "a4p"), (tr("A3 yatay"), "a3l"), (tr("A3 dikey"), "a3p"),
        ), s.value(SETTINGS + "page", "a4l"))
        self.lang_combo = self._combo(((tr("Türkçe"), "tr"), (tr("İngilizce"), "en")),
                                      s.value(SETTINGS + "map_language", "") or common.ui_language())
        form.addRow(tr("Gösterilen:"), self.kind_combo)
        form.addRow(tr("Sınıflandırma:"), self.method_combo)
        form.addRow(tr("Sınıf sayısı:"), self.classes_combo)
        form.addRow(tr("Renkler:"), self.palette_combo)
        form.addRow(tr("Harita dili:"), self.lang_combo)
        form.addRow("", self.labels_check)
        form.addRow("", self.layout_check)
        form.addRow(tr("Başlık:"), self.title_edit)
        form.addRow(tr("Sayfa:"), self.page_combo)
        form.addRow("", self.frame_check)
        return self.map_group

    @staticmethod
    def _combo(items, current):
        combo = ComboBox()
        for text, value in items:
            combo.addItem(text, value)
        combo.setCurrentIndex(max(combo.findData(current), 0))
        return combo

    def _layer_changed(self, layer):
        self.province_field.setLayer(layer)
        self.district_field.setLayer(layer)
        self.province_field.setField(_guess_field(layer, PROVINCE_FIELD_GUESSES))
        self.district_field.setField(_guess_field(layer, DISTRICT_FIELD_GUESSES))

    def _update_state(self, *_):
        ready = self.rb_ready.isChecked()
        self.ready_box.setVisible(ready)
        self.own_box.setVisible(not ready)
        self.rb_in_place.setEnabled(not ready)
        if ready and self.rb_in_place.isChecked():
            self.rb_memory.setChecked(True)
        in_place = self.rb_in_place.isChecked()
        self.gpkg_widget.setEnabled(self.rb_gpkg.isChecked())
        self.in_place_warn.setVisible(in_place)
        self.map_group.setEnabled(not in_place)
        if not in_place and self.map_group.isChecked():
            colours = self.kind_combo.currentData() == DENSITY
            for w in (self.method_combo, self.classes_combo, self.palette_combo):
                w.setEnabled(colours)
            page = self.layout_check.isChecked()
            for w in (self.title_edit, self.page_combo, self.frame_check):
                w.setEnabled(page)

    def uses_ready(self):
        return self.rb_ready.isChecked()

    def compare_year(self):
        return self.compare_combo.currentData() or ""

    def layer(self):
        lyr = self.layer_combo.currentLayer()
        return lyr if isinstance(lyr, QgsVectorLayer) else None

    def year(self):
        return self.year_combo.currentData()

    def output_mode(self):
        if self.rb_gpkg.isChecked():
            return OUT_GPKG
        return OUT_IN_PLACE if self.rb_in_place.isChecked() else OUT_MEMORY

    def gpkg_path(self):
        path = self.gpkg_widget.filePath().strip()
        return path + ".gpkg" if path and not path.lower().endswith(".gpkg") else path

    def wants_density(self):
        return self.density_check.isChecked()

    def map_options(self):
        if self.output_mode() == OUT_IN_PLACE or not self.map_group.isChecked():
            return None
        return MapOptions(
            kind=self.kind_combo.currentData(), method=self.method_combo.currentData(),
            classes=self.classes_combo.currentData(), palette=self.palette_combo.currentData(),
            labels=self.labels_check.isChecked(), layout=self.layout_check.isChecked(),
            frame=self.frame_check.isChecked(), page=self.page_combo.currentData(),
            lang=self.lang_combo.currentData(), title=self.title_edit.text().strip(),
            borders=OSM_CREDIT if self.uses_ready() else self.layer().name() if self.layer() is not None else "")

    def save_settings(self):
        s = QgsSettings()
        for key, value in (
            ("source", READY if self.uses_ready() else OWN), ("level", self.level_combo.currentData()),
            ("density", self.density_check.isChecked()), ("map", self.map_group.isChecked()),
            ("kind", self.kind_combo.currentData()), ("method", self.method_combo.currentData()),
            ("classes", self.classes_combo.currentData()), ("palette", self.palette_combo.currentData()),
            ("labels", self.labels_check.isChecked()), ("frame", self.frame_check.isChecked()),
            ("layout", self.layout_check.isChecked()), ("page", self.page_combo.currentData()),
            ("map_language", self.lang_combo.currentData()),
        ):
            s.setValue(SETTINGS + key, value)


class UnmatchedDialog(QDialog):
    def __init__(self, unmatched, total, parent=None):
        super().__init__(parent)
        self.unmatched = unmatched
        self.headers = [tr("Obje"), tr("İl değeri"), tr("İlçe değeri"), tr("Neden"), tr("Öneri")]
        self.setWindowTitle(tr("Eşleşmeyen objeler"))
        self.resize(660, 360)
        v = QVBoxLayout(self)
        text = QLabel(tr("{n} / {t} obje eşleşmedi. Bu objelerde nüfus boş bırakıldı. Öneri varsa yazımı ona "
                         "göre düzeltip yeniden çalıştırabilirsiniz.").format(n=len(unmatched), t=total))
        text.setWordWrap(True)
        v.addWidget(text)
        self.table = QTableWidget(len(unmatched), len(self.headers))
        self.table.setHorizontalHeaderLabels(self.headers)
        self.table.verticalHeader().setVisible(False)
        self.table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        for row, u in enumerate(unmatched):
            for col, value in enumerate(self._row(u)):
                self.table.setItem(row, col, QTableWidgetItem(str(value)))
        self.table.resizeColumnsToContents()
        self.table.horizontalHeader().setSectionResizeMode(3, QHeaderView.ResizeMode.Stretch)
        v.addWidget(self.table, 1)
        h = QHBoxLayout()
        h.addStretch(1)
        save = QPushButton(tr("CSV olarak kaydet"))
        save.clicked.connect(self._save_csv)
        close = QPushButton(tr("Kapat"))
        close.clicked.connect(self.accept)
        h.addWidget(save)
        h.addWidget(close)
        v.addLayout(h)

    @staticmethod
    def _row(u):
        return [u.fid, u.province_value, u.district_value, u.reason, u.suggestion]

    def _save_csv(self):
        path, _ = QFileDialog.getSaveFileName(self, tr("CSV olarak kaydet"), tr("eslesmeyenler.csv"),
                                              "CSV (*.csv)")
        if not path:
            return
        try:
            with open(path, "w", encoding="utf-8-sig", newline="") as f:
                w = csv.writer(f, delimiter=";")
                w.writerow(self.headers)
                w.writerows(self._row(u) for u in self.unmatched)
        except OSError as e:
            QMessageBox.warning(self, tr("GeoRehber Nüfus"), tr("Dosya yazılamadı:\n{e}").format(e=e))
