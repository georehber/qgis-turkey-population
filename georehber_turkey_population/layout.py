import os
from dataclasses import dataclass, field

from qgis.core import (
    Qgis,
    QgsCoordinateReferenceSystem,
    QgsCoordinateTransform,
    QgsFillSymbol,
    QgsFontUtils,
    QgsLayoutExporter,
    QgsLayoutItemLabel,
    QgsLayoutItemLegend,
    QgsLayoutItemMap,
    QgsLayoutItemPage,
    QgsLayoutItemPicture,
    QgsLayoutItemScaleBar,
    QgsLayoutItemShape,
    QgsLayoutPoint,
    QgsLayoutSize,
    QgsLegendRenderer,
    QgsLegendStyle,
    QgsMapLayerLegendUtils,
    QgsMapRendererCustomPainterJob,
    QgsMapSettings,
    QgsPrintLayout,
    QgsProject,
    QgsRectangle,
    QgsTextFormat,
)
from qgis.PyQt.QtCore import QSize, QSizeF, Qt
from qgis.PyQt.QtGui import QColor, QFont, QImage, QPainter

from .common import ICON_DIR
from .core import classes
from .core.placement import Mask, Rect, place
from .style import DIAMETER, circle_marker

MM = Qgis.LayoutUnit.Millimeters
NAVY = "#1D3F8F"
FONTS = ("Segoe UI", "Open Sans", "Noto Sans", "DejaVu Sans", "Arial", "Helvetica")
NORTH_SVG = {"tr": "north_arrow_tr.svg", "en": "north_arrow.svg"}
CELL = 0.5
MASK_MARGIN = 12.0
WISHES = (("bl", "tl", "br", "tr"), ("bl", "br", "tr", "tl"), ("br", "bl", "tr", "tl"), ("br", "bl", "tr", "tl"))

PAGES = {
    "a4l": ("A4", True, 297.0, 210.0, 1.0),
    "a4p": ("A4", False, 210.0, 297.0, 1.0),
    "a3l": ("A3", True, 420.0, 297.0, 1.25),
    "a3p": ("A3", False, 297.0, 420.0, 1.25),
}

WORDS = {
    "tr": {"legend": "Lejant", "info": "Özet", "population": "Nüfus", "area": "Yüzölçümü",
           "density": "Yoğunluk", "max": "En yüksek", "min": "En düşük", "per": "kişi/km²",
           "scale": "Ölçek", "data": "Veri", "borders": "Sınırlar", "projection": "İzdüşüm",
           "laea": "Lambert eşit alanlı azimutal", "map": "Ana harita", "north": "Yön oku",
           "bar": "Ölçek çubuğu", "frame": "Dış çerçeve", "source": "TÜİK, ADNKS {y}",
           "title_density": "Nüfus Yoğunluğu, {y}", "title_population": "Nüfus, {y}",
           "of_population": "{p} Nüfusu, {y}",
           "title_change": "Nüfus Değişimi, {c}-{y}", "legend_change": "Değişim (%)", "change": "Değişim",
           "legend_density": "Kişi/km²", "legend_population": "Nüfus (kişi)", "n": "K", "s": "G", "e": "D",
           "w": "B"},
    "en": {"legend": "Legend", "info": "Summary", "population": "Population", "area": "Area",
           "density": "Density", "max": "Highest", "min": "Lowest", "per": "people/km²",
           "scale": "Scale", "data": "Data", "borders": "Boundaries", "projection": "Projection",
           "laea": "Lambert azimuthal equal-area", "map": "Main map", "north": "North arrow",
           "bar": "Scale bar", "frame": "Outer frame", "source": "TurkStat (TÜİK), ABPRS {y}",
           "title_density": "Population Density, {y}", "title_population": "Population, {y}",
           "title_change": "Population Change, {c}-{y}", "legend_change": "Change (%)", "change": "Change",
           "legend_density": "People/km²", "legend_population": "Population", "n": "N", "s": "S", "e": "E",
           "w": "W"},
}


@dataclass
class LayoutOptions:
    title: str
    kind: str
    year: str
    borders: str
    compare: str = ""
    page: str = "a4l"
    lang: str = "tr"
    frame: bool = True
    units: list = field(default_factory=list)
    sizes: list = field(default_factory=list)


def font_family():
    for name in FONTS:
        if QgsFontUtils.fontFamilyOnSystem(name):
            return name
    return QFont().family()


def default_title(kind, year, lang, province="", compare=""):
    title = WORDS[lang]["title_" + kind].format(y=year, c=compare)
    if not province:
        return title
    return WORDS[lang].get("of_" + kind, "{p} " + title).format(p=province, y=year)


def map_crs(layer):
    wgs = QgsCoordinateReferenceSystem("EPSG:4326")
    box = QgsCoordinateTransform(layer.crs(), wgs, QgsProject.instance()).transformBoundingBox(layer.extent())
    center = box.center()
    lat, lon = round(center.y() * 2) / 2, round(center.x() * 2) / 2
    crs = QgsCoordinateReferenceSystem.fromProj(
        f"+proj=laea +lat_0={lat} +lon_0={lon} +x_0=0 +y_0=0 +datum=WGS84 +units=m +no_defs +type=crs")
    return crs, lat, lon


class _Builder:
    def __init__(self, opts):
        self.o = opts
        self.w = WORDS[opts.lang]
        size, landscape, self.pw, self.ph, self.k = PAGES[opts.page]
        self.font = font_family()
        self.project = QgsProject.instance()
        self.layout = QgsPrintLayout(self.project)
        self.layout.initializeDefaults()
        self.layout.setName(classes.free_name(
            opts.title, {lay.name() for lay in self.project.layoutManager().printLayouts()}))
        orientation = QgsLayoutItemPage.Orientation
        self.layout.pageCollection().page(0).setPageSize(
            size, orientation.Landscape if landscape else orientation.Portrait)

    def fmt(self, size, bold=False, color="#202020"):
        f = QgsTextFormat()
        font = QFont(self.font)
        font.setBold(bold)
        f.setFont(font)
        f.setSize(size * self.k)
        f.setSizeUnit(Qgis.RenderUnit.Points)
        f.setColor(QColor(color))
        return f

    @staticmethod
    def place(item, x, y, w, h):
        item.attemptMove(QgsLayoutPoint(x, y, MM))
        item.attemptResize(QgsLayoutSize(w, h, MM))

    @staticmethod
    def move(item, x, y):
        item.attemptMove(QgsLayoutPoint(x, y, MM))

    def label(self, text, fmt, name=""):
        lab = QgsLayoutItemLabel(self.layout)
        lab.setText(text)
        lab.setTextFormat(fmt)
        lab.setHAlign(Qt.AlignmentFlag.AlignLeft)
        lab.setVAlign(Qt.AlignmentFlag.AlignTop)
        lab.setMarginX(0)
        lab.setMarginY(0)
        if name:
            lab.setId(name)
        self.layout.addLayoutItem(lab)
        size = lab.sizeForText()
        lab.attemptResize(QgsLayoutSize(size.width() + 1.5, size.height() + 0.5, MM))
        return lab

    def build(self, layer):
        k, o = self.k, self.o
        inset = 5.0 * k if o.frame else 0.0
        sheet = Rect(inset, inset, self.pw - 2 * inset, self.ph - 2 * inset)
        pad = 6.0 * k if o.frame else 10.0 * k
        area = Rect(sheet.x + pad, sheet.y + pad, sheet.w - 2 * pad, sheet.h - 2 * pad)
        near = 3.0 * k
        room = Rect(sheet.x + near, sheet.y + near, sheet.w - 2 * near, sheet.h - 2 * near)
        crs, lat, lon = map_crs(layer)
        extent = QgsCoordinateTransform(layer.crs(), crs, self.project).transformBoundingBox(layer.extent())

        main = self.map_item(layer, crs, sheet)
        if o.frame:
            self.frame(sheet)
        title = self.label(o.title, self.fmt(classes.title_font_size(o.title, area.w / k), True, NAVY))
        legend = self.legend(layer, main)
        info, info_size = self.info()
        credit = self.credit(lat, lon)
        blocks = [legend_size(legend), info_size, (62.0 * k, 17.0 * k), size_of(credit)]
        scale, origin, places = fit(layer, crs, extent, room, area, size_of(title), blocks, 6.0 * k)

        meters = scale / 1000
        left, top = origin[0] + sheet.x * meters, origin[1] - sheet.y * meters
        main.setExtent(QgsRectangle(left, top - sheet.h * meters, left + sheet.w * meters, top))
        self.move(title, area.x, area.y)
        self.move(legend, places[0].x, places[0].y)
        for item, dx, dy in info:
            self.move(item, places[1].x + dx, places[1].y + dy)
        self.tools(main, places[2], abs(places[2].right - area.right) < 0.1)
        self.move(credit, places[3].x, places[3].y)
        self.project.layoutManager().addLayout(self.layout)
        return self.layout

    def map_item(self, layer, crs, sheet):
        item = QgsLayoutItemMap(self.layout)
        item.setId(self.w["map"])
        self.layout.addLayoutItem(item)
        self.place(item, sheet.x, sheet.y, sheet.w, sheet.h)
        item.setCrs(crs)
        item.setLayers([layer])
        item.setKeepLayerSet(True)
        item.setFrameEnabled(False)
        item.setBackgroundColor(QColor("#FFFFFF"))
        return item

    def frame(self, sheet):
        shape = QgsLayoutItemShape(self.layout)
        shape.setId(self.w["frame"])
        shape.setShapeType(QgsLayoutItemShape.Shape.Rectangle)
        shape.setSymbol(QgsFillSymbol.createSimple({
            "color": "0,0,0,0", "style": "no", "outline_color": "#404040",
            "outline_width": "0.5", "outline_width_unit": "MM", "joinstyle": "miter"}))
        self.layout.addLayoutItem(shape)
        self.place(shape, sheet.x, sheet.y, sheet.w, sheet.h)
        shape.setLocked(True)

    def legend(self, layer, main):
        circles = self.o.kind == "population"
        legend = QgsLayoutItemLegend(self.layout)
        legend.setId(self.w["legend"])
        legend.setTitle(self.w["legend"])
        self.layout.addLayoutItem(legend)
        legend.setLinkedMap(main)
        legend.setAutoUpdateModel(False)
        root = legend.model().rootGroup()
        root.removeAllChildren()
        node = root.addLayer(layer)
        node.setCustomProperty("legend/title-label", self.w["legend_" + self.o.kind])
        for i, size in enumerate(self.o.sizes):
            QgsMapLayerLegendUtils.setLegendNodeCustomSymbol(node, i, circle_marker(size))
            QgsMapLayerLegendUtils.setLegendNodeSymbolSize(node, i, QSizeF(DIAMETER, max(size, 3.2)))
        legend.model().refreshLayerLegend(node)
        legend.setResizeToContents(True)
        for kind, fmt in ((QgsLegendStyle.Style.Title, self.fmt(11, True)),
                          (QgsLegendStyle.Style.Subgroup, self.fmt(8.5, True)),
                          (QgsLegendStyle.Style.SymbolLabel, self.fmt(8.5))):
            st = legend.style(kind)
            st.setTextFormat(fmt)
            legend.setStyle(kind, st)
        legend.setBoxSpace(0)
        legend.setSymbolWidth(DIAMETER if circles else 6 * self.k)
        legend.setSymbolHeight(3.6 * self.k)
        legend.setStyleMargin(QgsLegendStyle.Style.Symbol, QgsLegendStyle.Side.Top, (0.8 if circles else 1.5) * self.k)
        legend.setStyleMargin(QgsLegendStyle.Style.Subgroup, QgsLegendStyle.Side.Top, 2.0 * self.k)
        legend.setStyleMargin(QgsLegendStyle.Style.Title, QgsLegendStyle.Side.Bottom, 1.0 * self.k)
        legend.setWrapString("")
        legend.updateLegend()
        legend.setBackgroundEnabled(False)
        return legend

    def signed(self, value):
        text = classes.format_number(abs(value), self.o.lang, 1)
        sign = "" if text == "0" else "+" if value > 0 else "−"
        return f"{sign}%{text}" if self.o.lang == "tr" else f"{sign}{text}%"

    def info(self):
        o, k = self.o, self.k

        def number(v, d=0):
            return classes.format_number(v, o.lang, d)

        people = sum(u.population for u in o.units)
        area = sum(u.area_km2 for u in o.units)
        rows = [(self.w["population"], number(people))]
        if o.kind == "change":
            rows[0] = (f"{self.w['population']} {o.year}", number(people))
            if all(u.previous for u in o.units):
                before = sum(u.previous for u in o.units)
                rows.append((f"{self.w['population']} {o.compare}", number(before)))
                rows.append((self.w["change"], self.signed((people / before - 1) * 100)))
        elif area > 0:
            rows.append((self.w["area"], f"{number(area)} km²"))
            rows.append((self.w["density"], f"{number(people / area, 1)} {self.w['per']}"))
        ranked = sorted((u for u in o.units if getattr(u, o.kind) is not None), key=lambda u: getattr(u, o.kind))
        if len(ranked) > 1:
            for name, u in (("max", ranked[-1]), ("min", ranked[0])):
                value = getattr(u, o.kind)
                text = self.signed(value) if o.kind == "change" else number(
                    value, 1 if o.kind == "density" and value < 100 else 0)
                rows.append((self.w[name], f"{u.label} ({text})"))
        head = self.label(self.w["info"], self.fmt(11, True), self.w["info"])
        names = self.label("\n".join(r[0] for r in rows), self.fmt(8.5, False, "#505050"))
        texts = self.label("\n".join(r[1] for r in rows), self.fmt(8.5))
        (w1, h1), (w2, _), (w0, _) = size_of(names), size_of(texts), size_of(head)
        return [(head, 0, 0), (names, 0, 6.5 * k), (texts, w1 + 2 * k, 6.5 * k)], (
            max(w0, w1 + 2 * k + w2), 6.5 * k + h1)

    def tools(self, main, spot, to_right):
        k, o, x, y = self.k, self.o, spot.x, spot.y
        north = QgsLayoutItemPicture(self.layout)
        north.setId(self.w["north"])
        north.setPicturePath(os.path.join(ICON_DIR, NORTH_SVG[o.lang]), Qgis.PictureFormat.SVG)
        north.setResizeMode(QgsLayoutItemPicture.ResizeMode.Zoom)
        north.setLinkedMap(main)
        self.layout.addLayoutItem(north)
        self.place(north, x, y, 9 * k, 16.5 * k)
        name = self.w["map"]
        number = f"format_number(map_get(item_variables('{name}'), 'map_scale'), 0, '{o.lang}')"
        scale = self.label(f"{self.w['scale']} 1:[% {number} %]", self.fmt(8.5, True), self.w["scale"])
        text_width = scale.sizeForText().width() + 1.5
        self.place(scale, x + 14 * k, y, max(text_width, 1), 5 * k)
        meters_per_mm = main.extent().width() / main.rect().width()
        segment = classes.nice_length(meters_per_mm * 18 * k)
        km = segment >= 1000
        sb = QgsLayoutItemScaleBar(self.layout)
        sb.setId(self.w["bar"])
        self.layout.addLayoutItem(sb)
        sb.setLinkedMap(main)
        sb.setStyle("Single Box")
        sb.setUnits(Qgis.DistanceUnit.Kilometers if km else Qgis.DistanceUnit.Meters)
        sb.setUnitLabel(" km" if km else " m")
        sb.setSegmentSizeMode(Qgis.ScaleBarSegmentSizeMode.Fixed)
        sb.setUnitsPerSegment(segment / 1000 if km else segment)
        sb.setNumberOfSegments(2)
        sb.setNumberOfSegmentsLeft(0)
        sb.setHeight(1.8 * k)
        sb.setLabelBarSpace(1.2 * k)
        sb.setBoxContentSpace(0)
        sb.setTextFormat(self.fmt(8))
        sb.update()
        self.move(sb, x + 14 * k, y + 7.5 * k)
        if to_right:
            slack = max(spot.w - 14 * k - max(text_width, size_of(sb)[0]), 0)
            for item in (north, scale, sb):
                self.move(item, item.pagePos().x() + slack, item.pagePos().y())

    def credit(self, lat, lon):
        o, w = self.o, self.w
        center = "{}°{} {}°{}".format(classes.format_number(abs(lat), o.lang), w["n"] if lat >= 0 else w["s"],
                                      classes.format_number(abs(lon), o.lang), w["e"] if lon >= 0 else w["w"])
        years = f"{o.compare}, {o.year}" if o.kind == "change" else o.year
        borders = o.borders if len(o.borders) <= 48 else o.borders[:47] + "…"
        lines = (f"{w['data']}: {w['source'].format(y=years)}", f"{w['borders']}: {borders}",
                 f"{w['projection']}: {w['laea']}, {center}")
        return self.label("\n".join(lines), self.fmt(7, False, "#505050"), w["data"])


def size_of(item):
    size = item.sizeWithUnits()
    return size.width(), size.height()


def legend_size(legend):
    size = QgsLegendRenderer(legend.model(), legend.legendSettings()).minimumSize()
    return size.width() + 1, size.height() + 1


def drawn_mask(layer, crs, extent, scale):
    margin = MASK_MARGIN * scale / 1000
    box = QgsRectangle(extent)
    box.grow(margin)
    settings = QgsMapSettings()
    settings.setLayers([layer])
    settings.setDestinationCrs(crs)
    settings.setTransformContext(QgsProject.instance().transformContext())
    settings.setBackgroundColor(QColor(0, 0, 0, 0))
    settings.setOutputDpi(25.4 / CELL)
    width = max(int(box.width() / scale * 1000 / CELL), 1)
    height = max(int(box.height() / scale * 1000 / CELL), 1)
    settings.setOutputSize(QSize(width, height))
    settings.setExtent(box)
    image = QImage(width, height, QImage.Format.Format_ARGB32_Premultiplied)
    image.fill(0)
    painter = QPainter(image)
    QgsMapRendererCustomPainterJob(settings, painter).renderSynchronously()
    painter.end()
    image = image.convertToFormat(QImage.Format.Format_Alpha8)
    step = image.bytesPerLine()
    bits = image.constBits()
    bits.setsize(step * height)
    raw = bytes(bits)
    real = settings.visibleExtent()
    return Mask([raw[i * step:i * step + width] for i in range(height)], CELL), real.xMinimum(), real.yMaximum()


def fit(layer, crs, extent, room, area, title, blocks, gap):
    scale = classes.nice_scale(max(extent.width() / room.w, extent.height() / room.h) * 1000)
    while True:
        mask, west, north = drawn_mask(layer, crs, extent, scale)
        found = place(mask, room, area, title, blocks, WISHES, gap)
        if found:
            (x, y), places = found
            meters = scale / 1000
            return scale, (west + (mask.left - x) * meters, north - (mask.top - y) * meters), places
        scale = classes.nice_scale(scale * 1.01)


def build_layout(layer, opts):
    return _Builder(opts).build(layer)


def export_png(layout, path, dpi=300):
    settings = QgsLayoutExporter.ImageExportSettings()
    settings.dpi = dpi
    return QgsLayoutExporter(layout).exportToImage(path, settings) == QgsLayoutExporter.ExportResult.Success
