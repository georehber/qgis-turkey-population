import os
from dataclasses import dataclass, field

from qgis.core import (
    QgsCoordinateTransformContext,
    QgsDistanceArea,
    QgsFeature,
    QgsField,
    QgsFields,
    QgsMemoryProviderUtils,
    QgsProject,
    QgsVectorFileWriter,
    QgsVectorLayer,
)
from qgis.PyQt.QtCore import QMetaType, QVariant

from .common import tr
from .core import population as P

AREA_FIELD = "alan_km2"
NAME_FIELD = "tuik_adi"
ELLIPSOID = "EPSG:7030"

STATUS_TEXT = {
    P.EMPTY_PROVINCE: "İl boş",
    P.UNKNOWN_PROVINCE: "İl bulunamadı",
    P.EMPTY_DISTRICT: "İlçe boş",
    P.UNKNOWN_DISTRICT: "İlçe bu ilde bulunamadı",
    P.NO_YEAR: "Bu yılda ilçe olarak yok",
}


class PopulationError(Exception):
    pass


@dataclass
class Unmatched:
    fid: int
    province_value: str
    district_value: str
    reason: str
    suggestion: str = ""
    status: str = ""


@dataclass
class Unit:
    label: str
    population: int
    province: str = ""
    parts: int = 0
    area_km2: float = 0.0
    previous: object = None

    @property
    def density(self):
        return self.population / self.area_km2 if self.area_km2 > 0 else None

    @property
    def change(self):
        return (self.population / self.previous - 1) * 100 if self.previous else None


@dataclass
class Matches:
    results: dict = field(default_factory=dict)
    unmatched: list = field(default_factory=list)
    units: dict = field(default_factory=dict)
    total: int = 0
    compare: str = ""

    @property
    def absent(self):
        return sum(1 for u in self.unmatched if u.status == P.NO_YEAR)

    @property
    def no_previous(self):
        return sum(1 for u in self.units.values() if u.previous is None) if self.compare else 0

    @property
    def split_units(self):
        return sum(1 for u in self.units.values() if u.parts > 1)

    def unit_of(self, fid):
        return self.units[self.results[fid].unit]


@dataclass
class Column:
    name: str
    alias: str
    kind: str
    values: dict


def field_name_for(year):
    return f"nufus_{year}"


def density_name_for(year):
    return f"yogun_{year}"


def difference_name_for(year):
    return f"fark_{year}"


def change_name_for(year):
    return f"yuzde_{year}"


def make_field(name, kind):
    try:
        types = {"int": QMetaType.Type.Int, "double": QMetaType.Type.Double, "text": QMetaType.Type.QString}
        return QgsField(name, types[kind])
    except TypeError:
        types = {"int": QVariant.Int, "double": QVariant.Double, "text": QVariant.String}
        return QgsField(name, types[kind])


def _text(value):
    if value is None:
        return ""
    s = str(value)
    return "" if s == "NULL" else s


def match_layer(layer, data, year, province_field, district_field=None, with_area=False, compare=""):
    district_level = bool(district_field)
    names = [province_field] + ([district_field] if district_level else [])
    idx = [layer.fields().indexFromName(n) for n in names]
    if any(i < 0 for i in idx):
        raise PopulationError(tr("Seçilen alan katmanda bulunamadı."))
    measure = _area_calculator(layer) if with_area else None
    out = Matches(compare=compare)
    for f in layer.getFeatures():
        out.total += 1
        pv = f.attribute(idx[0])
        dv = f.attribute(idx[1]) if district_level else None
        r = data.match(year, pv, dv, district_level=district_level)
        if not r.ok:
            out.unmatched.append(Unmatched(f.id(), _text(pv), _text(dv), tr(STATUS_TEXT[r.status]),
                                           data.suggest(pv, dv, district_level), r.status))
            continue
        out.results[f.id()] = r
        unit = out.units.get(r.unit)
        if unit is None:
            unit = out.units[r.unit] = Unit(r.label, r.population, r.province)
            if compare:
                unit.previous = data.match(compare, pv, dv, district_level=district_level).population
        unit.parts += 1
        if measure is not None and f.hasGeometry():
            unit.area_km2 += measure.measureArea(f.geometry()) / 1e6
    return out


def _area_calculator(layer):
    if not layer.crs().isValid():
        raise PopulationError(tr("Katmanın koordinat sistemi tanımlı değil, bu yüzden alan ve yoğunluk "
                                 "hesaplanamaz. Katmana koordinat sistemini tanımlayın veya yoğunluk "
                                 "seçeneğini kapatın."))
    d = QgsDistanceArea()
    d.setSourceCrs(layer.crs(), QgsProject.instance().transformContext())
    if not d.setEllipsoid(ELLIPSOID):
        raise PopulationError(tr("Alan hesabı için elipsoit tanımlanamadı."))
    return d


def columns_for(matches, year, density=False, names=False, area=True):
    out = [Column(field_name_for(year), tr("Nüfus {y} (kişi)").format(y=year), "int",
                  {fid: r.population for fid, r in matches.results.items()})]
    if matches.compare:
        old = matches.compare
        known = {fid: matches.unit_of(fid) for fid in matches.results}
        known = {fid: u for fid, u in known.items() if u.previous}
        out.append(Column(field_name_for(old), tr("Nüfus {y} (kişi)").format(y=old), "int",
                          {fid: u.previous for fid, u in known.items()}))
        out.append(Column(difference_name_for(old), tr("Nüfus farkı {a}-{b} (kişi)").format(a=old, b=year), "int",
                          {fid: u.population - u.previous for fid, u in known.items()}))
        out.append(Column(change_name_for(old), tr("Nüfus değişimi {a}-{b} (%)").format(a=old, b=year), "double",
                          {fid: round(u.change, 2) for fid, u in known.items()}))
    if density:
        areas, values = {}, {}
        for fid in matches.results:
            unit = matches.unit_of(fid)
            if unit.density is not None:
                areas[fid] = round(unit.area_km2, 3)
                values[fid] = round(unit.density, 2)
        if area:
            out.append(Column(AREA_FIELD, tr("Yüzölçümü (km²)"), "double", areas))
        out.append(Column(density_name_for(year), tr("Nüfus yoğunluğu {y} (kişi/km²)").format(y=year),
                          "double", values))
    if names:
        out.append(Column(NAME_FIELD, tr("TÜİK'teki adı"), "text",
                          {fid: r.label for fid, r in matches.results.items()}))
    return out


def _compatible(existing, kind):
    if kind == "text":
        return not existing.isNumeric()
    if kind == "double":
        return existing.isNumeric() and existing.typeName().lower() not in (
            "integer", "integer64", "int", "int2", "int4", "int8", "bigint", "smallint")
    return existing.isNumeric()


def check_columns(layer, columns):
    for c in columns:
        i = layer.fields().indexFromName(c.name)
        if i >= 0 and not _compatible(layer.fields().at(i), c.kind):
            raise PopulationError(tr("Katmanda '{f}' adında, türü uygun olmayan bir alan var. Alanın adını "
                                     "değiştirip yeniden deneyin.").format(f=c.name))


def is_file_open_in_project(path):
    norm = os.path.normcase(os.path.abspath(path))
    for lyr in QgsProject.instance().mapLayers().values():
        src = lyr.source().split("|")[0]
        if src and os.path.normcase(os.path.abspath(src)) == norm:
            return True
    return False


def build_new_layer(layer, columns, name, gpkg_path=None):
    check_columns(layer, columns)
    fields = QgsFields(layer.fields())
    targets = []
    for c in columns:
        i = fields.indexFromName(c.name)
        if i < 0:
            fields.append(make_field(c.name, c.kind))
            i = fields.count() - 1
        targets.append((i, c.values))
    mem = QgsMemoryProviderUtils.createMemoryLayer(name, fields, layer.wkbType(), layer.crs())
    if mem is None or not mem.isValid():
        raise PopulationError(tr("Geçici katman oluşturulamadı."))
    out = []
    for f in layer.getFeatures():
        nf = QgsFeature(fields)
        nf.setGeometry(f.geometry())
        attrs = list(f.attributes())
        while len(attrs) < fields.count():
            attrs.append(None)
        for i, values in targets:
            attrs[i] = values.get(f.id())
        nf.setAttributes(attrs)
        out.append(nf)
    ok, _ = mem.dataProvider().addFeatures(out)
    if not ok:
        raise PopulationError(tr("Objeler geçici katmana yazılamadı."))
    mem.updateExtents()
    result = _save_gpkg(mem, name, gpkg_path) if gpkg_path else mem
    for c in columns:
        i = result.fields().indexFromName(c.name)
        if i >= 0:
            result.setFieldAlias(i, c.alias)
    return result


def _save_gpkg(mem, name, gpkg_path):
    if is_file_open_in_project(gpkg_path):
        raise PopulationError(tr("Çıktı dosyası QGIS'te açık. Önce o katmanı projeden kaldırın "
                                 "veya başka bir dosya adı seçin."))
    folder = os.path.dirname(gpkg_path) or "."
    if not os.path.isdir(folder) or not os.access(folder, os.W_OK):
        raise PopulationError(tr("Çıktı klasörüne yazılamıyor."))
    opts = QgsVectorFileWriter.SaveVectorOptions()
    opts.driverName = "GPKG"
    opts.fileEncoding = "UTF-8"
    opts.layerName = name
    opts.actionOnExistingFile = QgsVectorFileWriter.ActionOnExistingFile.CreateOrOverwriteFile
    res = QgsVectorFileWriter.writeAsVectorFormatV3(
        mem, gpkg_path, QgsCoordinateTransformContext(), opts)
    err, msg = res[0], res[1]
    if err != QgsVectorFileWriter.WriterError.NoError:
        raise PopulationError(tr("GPKG yazılamadı: {m}").format(m=msg))
    written = res[2] if len(res) > 2 and res[2] else gpkg_path
    out_layer = QgsVectorLayer(f"{written}|layername={name}", name, "ogr")
    if not out_layer.isValid():
        raise PopulationError(tr("Yazılan GPKG katmanı açılamadı."))
    return out_layer


def write_into_layer(layer, columns):
    if layer.isEditable():
        raise PopulationError(tr("Katman şu anda düzenleme modunda. Önce kendi düzenlemelerinizi "
                                 "kaydedin veya iptal edin."))
    check_columns(layer, columns)
    if not layer.startEditing():
        raise PopulationError(tr("Katman düzenlenemiyor (salt okunur olabilir)."))
    try:
        targets = []
        for c in columns:
            if layer.fields().indexFromName(c.name) < 0:
                if not layer.addAttribute(make_field(c.name, c.kind)):
                    raise PopulationError(tr("Katmana yeni alan eklenemiyor. Bu veri kaynağı alan eklemeyi "
                                             "desteklemiyor olabilir. Yeni katman seçeneğini kullanın."))
                layer.updateFields()
        for c in columns:
            i = layer.fields().indexFromName(c.name)
            if i < 0:
                raise PopulationError(tr("Yeni alan oluşturulamadı."))
            targets.append((i, c.values))
        for f in layer.getFeatures():
            for i, values in targets:
                layer.changeAttributeValue(f.id(), i, values.get(f.id()))
        if not layer.commitChanges():
            raise PopulationError(tr("Değişiklikler kaydedilemedi.") + "\n" + "\n".join(layer.commitErrors()))
    except Exception:
        if layer.isEditable():
            layer.rollBack()
        raise
    return layer
