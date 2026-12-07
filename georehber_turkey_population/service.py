import os
from dataclasses import dataclass, field

from qgis.core import (
    QgsCoordinateTransformContext,
    QgsFeature,
    QgsField,
    QgsFields,
    QgsMemoryProviderUtils,
    QgsProject,
    QgsVectorFileWriter,
    QgsVectorLayer,
)
from qgis.PyQt.QtCore import QMetaType, QVariant

from .core import population as P

STATUS_TEXT = {
    P.EMPTY_PROVINCE: "İl boş",
    P.UNKNOWN_PROVINCE: "İl bulunamadı",
    P.EMPTY_DISTRICT: "İlçe boş",
    P.UNKNOWN_DISTRICT: "İlçe bu ilde bulunamadı",
}


class PopulationError(Exception):
    pass


@dataclass
class Unmatched:
    fid: int
    province_value: str
    district_value: str
    reason: str


@dataclass
class RunResult:
    layer: object
    field_name: str
    year: str
    total: int = 0
    matched: int = 0
    unmatched: list = field(default_factory=list)


def field_name_for(year):
    return f"nufus_{year}"


def int_field(name):
    try:
        return QgsField(name, QMetaType.Type.Int)
    except TypeError:
        return QgsField(name, QVariant.Int)


def _text(value):
    if value is None:
        return ""
    s = str(value)
    return "" if s == "NULL" else s


def match_layer(layer, data, year, province_field, district_field=None):
    district_level = bool(district_field)
    names = [province_field] + ([district_field] if district_level else [])
    idx = [layer.fields().indexFromName(n) for n in names]
    if any(i < 0 for i in idx):
        raise PopulationError("Seçilen alan katmanda bulunamadı.")
    values = {}
    unmatched = []
    total = 0
    for f in layer.getFeatures():
        total += 1
        pv = f.attribute(idx[0])
        dv = f.attribute(idx[1]) if district_level else None
        r = data.match(year, pv, dv, district_level=district_level)
        if r.ok:
            values[f.id()] = r.population
        else:
            unmatched.append(Unmatched(f.id(), _text(pv), _text(dv), STATUS_TEXT[r.status]))
    return values, unmatched, total


def is_file_open_in_project(path):
    norm = os.path.normcase(os.path.abspath(path))
    for lyr in QgsProject.instance().mapLayers().values():
        src = lyr.source().split("|")[0]
        if src and os.path.normcase(os.path.abspath(src)) == norm:
            return True
    return False


def build_new_layer(layer, values, field_name, name, gpkg_path=None):
    fields = QgsFields(layer.fields())
    pop_idx = fields.indexFromName(field_name)
    if pop_idx < 0:
        fields.append(int_field(field_name))
        pop_idx = fields.count() - 1
    mem = QgsMemoryProviderUtils.createMemoryLayer(name, fields, layer.wkbType(), layer.crs())
    if mem is None or not mem.isValid():
        raise PopulationError("Geçici katman oluşturulamadı.")
    out = []
    for f in layer.getFeatures():
        nf = QgsFeature(fields)
        nf.setGeometry(f.geometry())
        attrs = list(f.attributes())
        while len(attrs) < fields.count():
            attrs.append(None)
        attrs[pop_idx] = values.get(f.id())
        nf.setAttributes(attrs)
        out.append(nf)
    ok, _ = mem.dataProvider().addFeatures(out)
    if not ok:
        raise PopulationError("Objeler geçici katmana yazılamadı.")
    mem.updateExtents()
    if not gpkg_path:
        return mem

    if is_file_open_in_project(gpkg_path):
        raise PopulationError("Çıktı dosyası QGIS'te açık. Önce o katmanı projeden kaldırın "
                              "veya başka bir dosya adı seçin.")
    folder = os.path.dirname(gpkg_path) or "."
    if not os.path.isdir(folder) or not os.access(folder, os.W_OK):
        raise PopulationError("Çıktı klasörüne yazılamıyor.")
    opts = QgsVectorFileWriter.SaveVectorOptions()
    opts.driverName = "GPKG"
    opts.fileEncoding = "UTF-8"
    opts.layerName = name
    opts.actionOnExistingFile = QgsVectorFileWriter.ActionOnExistingFile.CreateOrOverwriteFile
    res = QgsVectorFileWriter.writeAsVectorFormatV3(
        mem, gpkg_path, QgsCoordinateTransformContext(), opts)
    err, msg = res[0], res[1]
    if err != QgsVectorFileWriter.WriterError.NoError:
        raise PopulationError(f"GPKG yazılamadı: {msg}")
    written = res[2] if len(res) > 2 and res[2] else gpkg_path
    out_layer = QgsVectorLayer(f"{written}|layername={name}", name, "ogr")
    if not out_layer.isValid():
        raise PopulationError("Yazılan GPKG katmanı açılamadı.")
    return out_layer


def write_into_layer(layer, values, field_name):
    if layer.isEditable():
        raise PopulationError("Katman şu anda düzenleme modunda. Önce kendi düzenlemelerinizi "
                              "kaydedin veya iptal edin, sonra tekrar deneyin.")
    if not layer.startEditing():
        raise PopulationError("Katman düzenlenemiyor (salt okunur olabilir).")
    try:
        idx = layer.fields().indexFromName(field_name)
        if idx < 0:
            if not layer.addAttribute(int_field(field_name)):
                raise PopulationError("Katmana yeni alan eklenemiyor. Bu veri kaynağı alan "
                                      "eklemeyi desteklemiyor olabilir. Yeni katman seçeneğini kullanın.")
            layer.updateFields()
            idx = layer.fields().indexFromName(field_name)
            if idx < 0:
                raise PopulationError("Yeni alan oluşturulamadı.")
        for f in layer.getFeatures():
            layer.changeAttributeValue(f.id(), idx, values.get(f.id()))
        if not layer.commitChanges():
            errors = "\n".join(layer.commitErrors())
            raise PopulationError(f"Değişiklikler kaydedilemedi.\n{errors}")
    except Exception:
        if layer.isEditable():
            layer.rollBack()
        raise
    return layer
