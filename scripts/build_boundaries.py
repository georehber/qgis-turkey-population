import json
import math
import os
import sys

from qgis.core import QgsFeature, QgsGeometry, QgsJsonUtils, QgsPointXY, QgsSpatialIndex

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
from georehber_turkey_population.boundaries import Boundaries
from georehber_turkey_population.core.population import PopulationData

DATA = os.path.join(ROOT, "georehber_turkey_population", "data")
SOURCE = "OpenStreetMap, geoBoundaries (gbOpen TUR ADM2, 2021)"
LICENSE = "ODbL 1.0, https://opendatacommons.org/licenses/odbl/1-0/"
OTHER_NAMES = {
    "Karakeçeli": "Karakeçili", "Giresun District": "Merkez", "Rize merkezi": "Merkez",
    "Afyonkarahisar (Merkez İlçe)": "Merkez", "Gediz Merkez": "Gediz", "Imbros": "Gökçeada",
    "Prince Islands": "Adalar",
}
GRID = 10000
TOLERANCE_M = 90.0
MIN_ISLAND_KM2 = 0.15


def absolute(arc, scale, shift):
    x = y = 0
    out = []
    for dx, dy in arc:
        x, y = x + dx, y + dy
        out.append((x * scale[0] + shift[0], y * scale[1] + shift[1]))
    return out


def simplify(points):
    if len(points) < 3:
        return points
    metric = [(x * 111320 * math.cos(math.radians(39)), y * 110950) for x, y in points]
    keep = {0, len(points) - 1}
    stack = [(0, len(points) - 1)]
    if points[0] == points[-1]:
        far = max(range(len(points)), key=lambda i: math.dist(metric[i], metric[0]))
        keep.add(far)
        stack = [(0, far), (far, len(points) - 1)]
        for a, b in stack:
            if b - a > 1:
                keep.add(max(range(a + 1, b), key=lambda i: distance(metric[i], metric[a], metric[b])))
    while stack:
        a, b = stack.pop()
        if b - a < 2:
            continue
        i = max(range(a + 1, b), key=lambda j: distance(metric[j], metric[a], metric[b]))
        if distance(metric[i], metric[a], metric[b]) > TOLERANCE_M:
            keep.add(i)
            stack += [(a, i), (i, b)]
    return [points[i] for i in sorted(keep)]


def distance(p, a, b):
    dx, dy = b[0] - a[0], b[1] - a[1]
    n = dx * dx + dy * dy
    t = 0 if n == 0 else max(0, min(1, ((p[0] - a[0]) * dx + (p[1] - a[1]) * dy) / n))
    return math.dist(p, (a[0] + t * dx, a[1] + t * dy))


def quantize(points):
    out = []
    for x, y in points:
        q = (round(x * GRID), round(y * GRID))
        if not out or out[-1] != q:
            out.append(q)
    return out


def ring_points(arcs, ring):
    out = []
    for i in ring:
        part = arcs[i] if i >= 0 else arcs[~i][::-1]
        out += part if not out else part[1:]
    return out


def ring_area_km2(points):
    s = sum(a[0] * b[1] - b[0] * a[1] for a, b in zip(points, points[1:]))
    return abs(s) / 2 / GRID ** 2 * 110.95 * 111.32 * math.cos(math.radians(39))


def province_finder(path):
    with open(path, encoding="utf-8") as f:
        items = [(x["properties"]["shapeName"], QgsJsonUtils.geometryFromGeoJson(json.dumps(x["geometry"])))
                 for x in json.load(f)["features"]]
    index = QgsSpatialIndex()
    for i, (_, g) in enumerate(items):
        feature = QgsFeature(i)
        feature.setGeometry(g)
        index.addFeature(feature)

    def find(point):
        for i in index.intersects(point.boundingBox()):
            if items[i][1].contains(point):
                return items[i][0]
        return None
    return find


def main(topology_path, provinces_path):
    population = PopulationData.from_file(os.path.join(DATA, "population.json"))
    find = province_finder(provinces_path)
    with open(topology_path, encoding="utf-8") as f:
        topo = json.load(f)
    t = topo["transform"]
    full = [absolute(a, t["scale"], t["translate"]) for a in topo["arcs"]]
    arcs = [quantize(simplify(a)) for a in full]
    districts = {}
    for g in next(iter(topo["objects"].values()))["geometries"]:
        polygons = [g["arcs"]] if g["type"] == "Polygon" else g["arcs"]
        shapes = [[ring_points(full, r) for r in p] for p in polygons]
        geometry = QgsGeometry.fromMultiPolygonXY([[[QgsPointXY(*q) for q in r] for r in p] for p in shapes])
        name = g["properties"]["shapeName"]
        province = find(geometry.pointOnSurface())
        hit = population.match(population.latest_year(), province, OTHER_NAMES.get(name, name), True)
        if not hit.ok or hit.code in districts:
            raise SystemExit(f"Eşleşmedi: {name} {province}")
        areas = [ring_area_km2(ring_points(arcs, p[0])) for p in polygons]
        kept = [i for i, a in enumerate(areas) if a >= MIN_ISLAND_KM2 or a == max(areas)]
        districts[hit.code] = [[r for j, r in enumerate(polygons[i])
                                if len(ring_points(arcs, r)) > 3 and (j == 0 or ring_area_km2(
                                    ring_points(arcs, r)) > 0)] for i in kept]
    if len(districts) != population.district_count(population.latest_year()):
        raise SystemExit(f"Eksik ilçe: {len(districts)}")
    used = sorted({i if i >= 0 else ~i for p in districts.values() for q in p for r in q for i in r})
    order = {old: new for new, old in enumerate(used)}
    payload = {
        "source": SOURCE, "license": LICENSE, "grid": GRID, "arcs": [_delta(arcs[i]) for i in used],
        "districts": {str(c): [[[order[i] if i >= 0 else ~order[~i] for i in r] for r in q] for q in p]
                      for c, p in sorted(districts.items())}}
    out = os.path.join(DATA, "boundaries.json")
    with open(out, "w", encoding="utf-8", newline="\n") as f:
        json.dump(payload, f, ensure_ascii=False, separators=(",", ":"))
        f.write("\n")
    shapes = Boundaries.from_file(out)
    invalid = [c for c in districts if not shapes.district(c).isGeosValid()]
    print(os.path.getsize(out), "bayt", sum(len(arcs[i]) for i in used), "nokta", "geçersiz:", invalid)


def _delta(points):
    out, x, y = [], 0, 0
    for a, b in points:
        out += [a - x, b - y]
        x, y = a, b
    return out


if __name__ == "__main__":
    main(*sys.argv[1:3])
