from qgis.core import (
    Qgis,
    QgsClassificationJenks,
    QgsFillSymbol,
    QgsGeometryGeneratorSymbolLayer,
    QgsGraduatedSymbolRenderer,
    QgsMarkerSymbol,
    QgsPalLayerSettings,
    QgsProperty,
    QgsRendererRange,
    QgsRuleBasedRenderer,
    QgsSimpleFillSymbolLayer,
    QgsTextBufferSettings,
    QgsTextFormat,
    QgsVectorLayerSimpleLabeling,
)
from qgis.PyQt.QtCore import Qt
from qgis.PyQt.QtGui import QColor, QFont

from .core import classes
from .service import NAME_FIELD

DENSITY, POPULATION, CHANGE = "density", "population", "change"
QUANTILE, JENKS = "quantile", "jenks"
CENTER = "point_on_surface($geometry)"
DIAMETER = 14.0
NO_DATA = {"tr": "Veri yok", "en": "No data"}


def limits_for(values, count, method):
    count = min(count, len(set(values)))
    if method == JENKS and count > 1:
        ranges = QgsClassificationJenks().classes([float(v) for v in values], count)
        breaks = [r.upperBound() for r in ranges][:-1]
    else:
        breaks = classes.quantile_breaks(values, count)
    return classes.class_limits(values, breaks)


def _fill(color, outline, width):
    return QgsFillSymbol.createSimple({
        "color": color, "outline_color": outline, "outline_width": str(width), "outline_width_unit": "MM",
        "joinstyle": "round"})


def circle_marker(size, expression=""):
    marker = QgsMarkerSymbol.createSimple({
        "name": "circle", "color": "0,74,173,190", "outline_color": "#FFFFFF", "outline_width": "0.2",
        "size": f"{size:.2f}", "size_unit": "MM"})
    if expression:
        marker.setDataDefinedSize(QgsProperty.fromExpression(expression))
    return marker


def _circle_symbol(size, expression, base_width, level):
    base = QgsSimpleFillSymbolLayer(QColor("#F1F2EE"), Qt.BrushStyle.SolidPattern, QColor("#A9ADA5"),
                                    Qt.PenStyle.SolidLine, base_width)
    base.setRenderingPass(0)
    point = QgsGeometryGeneratorSymbolLayer.create({"geometryModifier": CENTER, "SymbolType": "Marker"})
    point.setSubSymbol(circle_marker(size, expression))
    point.setRenderingPass(level)
    symbol = QgsFillSymbol()
    symbol.changeSymbolLayer(0, base)
    symbol.appendSymbolLayer(point)
    return symbol


def size_expression(field, biggest):
    return f'{DIAMETER} * sqrt("{field}" / {float(biggest)})'


def _circle_classes(field, values, lang, width):
    biggest = max(values)
    refs = classes.reference_values(biggest)
    limits = [0] + refs[:-1] + [biggest]
    sizes = [classes.circle_size(r, biggest, DIAMETER) for r in refs]
    symbols = [_circle_symbol(s, size_expression(field, biggest), width, len(refs) - i)
               for i, s in enumerate(sizes)]
    return limits, symbols, [classes.format_number(r, lang, 0) for r in refs], sizes


def _colour_classes(values, count, method, palette, lang, width):
    limits = limits_for(values, count, method)
    outline = "#FFFFFF" if palette != "gray" else "#6E6E6E"
    symbols = [_fill("{},{},{}".format(*c), outline, width) for c in classes.ramp_colors(len(limits) - 1, palette)]
    return limits, symbols, classes.class_labels(limits, lang), []


def _change_classes(values, lang, width):
    found = classes.change_classes(values)
    limits = [found[0][0]] + [c[1] for c in found]
    symbols = [_fill("{},{},{}".format(*c[2]), "#FFFFFF", width) for c in found]
    return limits, symbols, [classes.change_label(c[0], c[1], c[3], c[4], lang) for c in found], []


def apply_style(layer, field, values, opts, has_missing):
    width = 0.1 if layer.featureCount() > 200 else 0.2
    if opts.kind == POPULATION:
        limits, symbols, labels, sizes = _circle_classes(field, values, opts.lang, width)
    elif opts.kind == CHANGE:
        limits, symbols, labels, sizes = _change_classes(values, opts.lang, width)
    else:
        limits, symbols, labels, sizes = _colour_classes(
            values, opts.classes, opts.method, opts.palette, opts.lang, width)
    if has_missing:
        root = QgsRuleBasedRenderer.Rule(None)
        for i, (symbol, label) in enumerate(zip(symbols, labels)):
            op = ">=" if i == 0 else ">"
            expr = f'"{field}" {op} {limits[i]} AND "{field}" <= {limits[i + 1]}'
            root.appendChild(QgsRuleBasedRenderer.Rule(symbol, 0, 0, expr, label))
        empty = QgsFillSymbol.createSimple({"color": "#D9D9D9", "style": "b_diagonal", "outline_color": "#A0A0A0",
                                            "outline_width": str(width)})
        root.appendChild(QgsRuleBasedRenderer.Rule(empty, 0, 0, f'"{field}" IS NULL', NO_DATA[opts.lang]))
        renderer = QgsRuleBasedRenderer(root)
    else:
        ranges = [QgsRendererRange(float(limits[i]), float(limits[i + 1]), s, labels[i])
                  for i, s in enumerate(symbols)]
        renderer = QgsGraduatedSymbolRenderer(field, ranges)
    renderer.setUsingSymbolLevels(opts.kind == POPULATION)
    layer.setRenderer(renderer)
    layer.triggerRepaint()
    return sizes


def apply_labels(layer, units, font, size_field="", biggest=0):
    settings = QgsPalLayerSettings()
    settings.fieldName = NAME_FIELD
    settings.enabled = True
    if size_field:
        settings.geometryGeneratorEnabled = True
        settings.geometryGenerator = CENTER
        settings.geometryGeneratorType = Qgis.GeometryType.Point
        settings.placement = Qgis.LabelPlacement.OverPoint
        settings.offsetUnits = Qgis.RenderUnit.Millimeters
        settings.pointSettings().setQuadrant(Qgis.LabelQuadrantPosition.Below)
        properties = settings.dataDefinedProperties()
        properties.setProperty(QgsPalLayerSettings.Property.OffsetXY, QgsProperty.fromExpression(
            f"'0,' || to_string(0.2 + ({size_expression(size_field, biggest)}) / 2)"))
        settings.setDataDefinedProperties(properties)
    else:
        settings.placement = Qgis.LabelPlacement.Horizontal
    fmt = QgsTextFormat()
    fmt.setFont(QFont(font))
    fmt.setSize(8 if units <= 20 else 6.5 if units <= 45 else 5.5)
    fmt.setSizeUnit(Qgis.RenderUnit.Points)
    fmt.setColor(QColor("#1A1A1A"))
    buffer = QgsTextBufferSettings()
    buffer.setEnabled(True)
    buffer.setSize(0.6)
    buffer.setSizeUnit(Qgis.RenderUnit.Millimeters)
    buffer.setColor(QColor(255, 255, 255, 215))
    fmt.setBuffer(buffer)
    settings.setFormat(fmt)
    layer.setLabeling(QgsVectorLayerSimpleLabeling(settings))
    layer.setLabelsEnabled(True)
