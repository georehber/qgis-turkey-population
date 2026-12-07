from dataclasses import dataclass

from . import layout as page_layout
from . import style
from .service import change_name_for, density_name_for, field_name_for


@dataclass
class MapOptions:
    kind: str = style.DENSITY
    method: str = style.QUANTILE
    classes: int = 5
    palette: str = "blue"
    labels: bool = True
    layout: bool = True
    frame: bool = True
    page: str = "a4l"
    lang: str = "tr"
    title: str = ""
    borders: str = ""


def make_map(layer, matches, year, opts):
    if opts.kind == style.CHANGE and not matches.compare:
        return None
    name = {style.DENSITY: density_name_for(year), style.POPULATION: field_name_for(year),
            style.CHANGE: change_name_for(matches.compare)}[opts.kind]
    units = [u for u in matches.units.values() if getattr(u, opts.kind) is not None]
    if not units:
        return None
    values = [round(getattr(u, opts.kind), 2) for u in units]
    missing = bool(matches.unmatched) or len(units) < len(matches.units)
    sizes = style.apply_style(layer, name, values, opts, missing)
    if opts.labels:
        style.apply_labels(layer, len(matches.units), page_layout.font_family(),
                           name if opts.kind == style.POPULATION else "", max(values))
    if not opts.layout:
        return None
    return page_layout.build_layout(layer, page_layout.LayoutOptions(
        title=opts.title or page_layout.default_title(
            opts.kind, year, opts.lang, _single_province(units), matches.compare),
        kind=opts.kind, year=year, compare=matches.compare, borders=opts.borders,
        page=opts.page, lang=opts.lang, frame=opts.frame, units=list(matches.units.values()),
        sizes=sizes))


def _single_province(units):
    names = {u.province for u in units}
    return names.pop() if len(names) == 1 else ""
