import json

from qgis.core import Qgis, QgsGeometry, QgsPointXY


class Boundaries:
    def __init__(self, payload):
        self.source = payload["source"]
        self._grid = payload["grid"]
        self._arcs = payload["arcs"]
        self._districts = {int(c): p for c, p in payload["districts"].items()}
        self._cache = {}

    @classmethod
    def from_file(cls, path):
        with open(path, encoding="utf-8") as f:
            return cls(json.load(f))

    def codes(self):
        return set(self._districts)

    def _points(self, i):
        if i < 0:
            return self._points(~i)[::-1]
        if i not in self._cache:
            x = y = 0
            out = []
            flat = self._arcs[i]
            for dx, dy in zip(flat[::2], flat[1::2]):
                x, y = x + dx, y + dy
                out.append(QgsPointXY(x / self._grid, y / self._grid))
            self._cache[i] = out
        return self._cache[i]

    def _ring(self, arcs):
        out = []
        for i in arcs:
            part = self._points(i)
            out.extend(part if not out else part[1:])
        return out

    def district(self, code):
        shape = QgsGeometry.fromMultiPolygonXY(
            [[self._ring(r) for r in polygon] for polygon in self._districts[code]])
        return shape if shape.isGeosValid() else _polygons(shape.makeValid())

    def province(self, codes):
        return _polygons(QgsGeometry.unaryUnion([self.district(c) for c in codes]))


def _polygons(geometry):
    geometry.convertGeometryCollectionToSubclass(Qgis.GeometryType.Polygon)
    geometry.convertToMultiType()
    return geometry
