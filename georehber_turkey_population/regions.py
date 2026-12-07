from qgis.core import Qgis, QgsCoordinateReferenceSystem, QgsFeature, QgsFields, QgsMemoryProviderUtils
from qgis.PyQt.QtCore import Qt
from qgis.PyQt.QtWidgets import (
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QTreeWidget,
    QTreeWidgetItem,
    QVBoxLayout,
    QWidget,
)

from .common import tr
from .core.normalize import fold, turkish_key
from .service import PopulationError, make_field

PROVINCES, DISTRICTS = "provinces", "districts"
PROVINCE_FIELD, DISTRICT_FIELD = "il", "ilce"
CODE_ROLE = Qt.ItemDataRole.UserRole


class RegionPicker(QWidget):
    def __init__(self, data, parent=None):
        super().__init__(parent)
        self._level = PROVINCES
        self._busy = False
        self.search = QLineEdit()
        self.search.setPlaceholderText(tr("İl veya ilçe ara"))
        self.search.setClearButtonEnabled(True)
        self.search.textChanged.connect(self._filter)
        self.tree = QTreeWidget()
        self.tree.setHeaderHidden(True)
        self.tree.setMinimumHeight(170)
        flags = Qt.ItemFlag
        for p in sorted(data.provinces.values(), key=lambda q: turkish_key(q.name)):
            top = QTreeWidgetItem([p.name])
            top.setData(0, CODE_ROLE, p.plate)
            top.setFlags(top.flags() | flags.ItemIsUserCheckable | flags.ItemIsAutoTristate)
            for d in sorted(p.districts.values(), key=lambda q: turkish_key(q.name)):
                item = QTreeWidgetItem([d.name])
                item.setData(0, CODE_ROLE, d.code)
                item.setFlags(item.flags() | flags.ItemIsUserCheckable)
                item.setCheckState(0, Qt.CheckState.Checked)
                top.addChild(item)
            self.tree.addTopLevelItem(top)
        self.tree.itemChanged.connect(self._count)
        self.count_label = QLabel()
        select = QPushButton(tr("Tümünü seç"))
        select.setAutoDefault(False)
        select.clicked.connect(lambda: self.check_visible(True))
        clear = QPushButton(tr("Temizle"))
        clear.setAutoDefault(False)
        clear.clicked.connect(lambda: self.check_visible(False))
        row = QHBoxLayout()
        row.addWidget(self.count_label, 1)
        row.addWidget(select)
        row.addWidget(clear)
        box = QVBoxLayout(self)
        box.setContentsMargins(0, 0, 0, 0)
        box.addWidget(self.search)
        box.addWidget(self.tree, 1)
        box.addLayout(row)
        self.set_level(PROVINCES)

    def _tops(self):
        return [self.tree.topLevelItem(i) for i in range(self.tree.topLevelItemCount())]

    def set_level(self, level):
        self._level = level
        self._busy = True
        if level == PROVINCES:
            for top in self._tops():
                if top.checkState(0) == Qt.CheckState.PartiallyChecked:
                    top.setCheckState(0, Qt.CheckState.Checked)
        self._busy = False
        self.tree.setRootIsDecorated(level == DISTRICTS)
        self.tree.collapseAll()
        self._filter()

    def level(self):
        return self._level

    def _filter(self, *_):
        key = fold(self.search.text())
        districts = self._level == DISTRICTS
        for top in self._tops():
            own = key in fold(top.text(0))
            hits = 0
            for i in range(top.childCount()):
                child = top.child(i)
                show = districts and (own or key in fold(child.text(0)))
                child.setHidden(not show)
                hits += show
            top.setHidden(not own and not hits)
            top.setExpanded(bool(key) and districts and not own and hits > 0)
        self._count()

    def check_visible(self, checked):
        state = Qt.CheckState.Checked if checked else Qt.CheckState.Unchecked
        self._busy = True
        for top in self._tops():
            if top.isHidden():
                continue
            children = [top.child(i) for i in range(top.childCount())]
            shown = [c for c in children if not c.isHidden()] if self._level == DISTRICTS else children
            for c in shown:
                c.setCheckState(0, state)
        self._busy = False
        self._count()

    def _count(self, *_):
        if self._busy:
            return
        text = tr("{n} il seçili") if self._level == PROVINCES else tr("{n} ilçe seçili")
        self.count_label.setText(text.format(n=len(self.selected())))

    def selected(self):
        out = []
        for top in self._tops():
            if self._level == PROVINCES:
                if top.checkState(0) != Qt.CheckState.Unchecked:
                    out.append((top.text(0), ""))
            else:
                out += [(top.text(0), top.child(i).text(0)) for i in range(top.childCount())
                        if top.child(i).checkState(0) == Qt.CheckState.Checked]
        return out


def build_layer(data, shapes, selected):
    if not selected:
        raise PopulationError(tr("Listeden en az bir il veya ilçe seçin."))
    districts = bool(selected[0][1])
    fields = QgsFields()
    fields.append(make_field(PROVINCE_FIELD, "text"))
    if districts:
        fields.append(make_field(DISTRICT_FIELD, "text"))
    layer = QgsMemoryProviderUtils.createMemoryLayer(
        _layer_name(data, selected), fields, Qgis.WkbType.MultiPolygon, QgsCoordinateReferenceSystem("EPSG:4326"))
    out = []
    for province, district in selected:
        p = data.find_province(province)
        f = QgsFeature(fields)
        f.setAttributes([province, district] if districts else [province])
        f.setGeometry(shapes.district(p.find(district).code) if districts else shapes.province(p.codes))
        out.append(f)
    ok, _ = layer.dataProvider().addFeatures(out)
    if not ok:
        raise PopulationError(tr("Objeler geçici katmana yazılamadı."))
    layer.updateExtents()
    return layer


def _layer_name(data, selected):
    kind = tr("ilçeler") if selected[0][1] else tr("iller")
    names = {p for p, _ in selected}
    if len(names) == 1:
        return f"{names.pop()} {kind}" if selected[0][1] else names.pop()
    whole = len(names) == len(data.provinces)
    return f"{tr('Türkiye')} {kind}" if whole else tr("Seçilen {k}").format(k=kind)
