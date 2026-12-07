import json
import re
from dataclasses import dataclass
from difflib import get_close_matches

from .normalize import fold, province_candidates

OK = "ok"
EMPTY_PROVINCE = "empty_province"
UNKNOWN_PROVINCE = "unknown_province"
EMPTY_DISTRICT = "empty_district"
UNKNOWN_DISTRICT = "unknown_district"
NO_YEAR = "no_year"

MERKEZ = "merkez"


@dataclass
class MatchResult:
    status: str
    population: object = None
    province: str = ""
    district: str = ""
    code: int = 0

    @property
    def ok(self):
        return self.status == OK

    @property
    def unit(self):
        return self.province, self.district

    @property
    def label(self):
        if fold(self.district) == MERKEZ:
            return f"{self.province} {self.district}"
        return self.district or self.province


@dataclass
class District:
    name: str
    code: int
    values: dict


class Province:
    def __init__(self, name, item, years):
        self.name = name
        self.plate = int(item["plate"])
        self.values = dict(zip(years, item["values"]))
        self.districts = {}
        self.codes = {}
        for dname, d in item["districts"].items():
            district = District(dname, int(d["code"]), dict(zip(years, d["values"])))
            key = fold(dname)
            if key in self.districts or district.code in self.codes:
                raise ValueError(f"Duplicate district {dname} in {name}")
            self.districts[key] = district
            self.codes[district.code] = district

    def find(self, value):
        code = as_code(value)
        if code is not None:
            return self.codes.get(code)
        key = fold(value)
        if key in self.districts:
            return self.districts[key]
        own = fold(self.name)
        if MERKEZ in self.districts:
            if key in (own, own + MERKEZ, MERKEZ + own) or own in province_candidates(value):
                return self.districts[MERKEZ]
        return None


class PopulationData:

    def __init__(self, payload):
        self.source = payload.get("source", "")
        self._years = [str(y) for y in payload["years"]]
        if not self._years:
            raise ValueError("No population years in data")
        self.provinces = {}
        self._plates = {}
        for name, item in payload["provinces"].items():
            p = Province(name, item, self._years)
            if fold(name) in self.provinces or p.plate in self._plates:
                raise ValueError(f"Duplicate province {name}")
            self.provinces[fold(name)] = p
            self._plates[p.plate] = p

    @classmethod
    def from_file(cls, path):
        with open(path, "r", encoding="utf-8") as f:
            return cls(json.load(f))

    def years(self):
        return sorted(self._years, reverse=True)

    def latest_year(self):
        return self.years()[0]

    def district_count(self, year):
        return sum(1 for p in self.provinces.values() for d in p.districts.values() if d.values[str(year)])

    def find_province(self, value):
        code = as_code(value)
        if code is not None:
            return self._plates.get(code)
        for key in province_candidates(value):
            if key in self.provinces:
                return self.provinces[key]
        return None

    def match(self, year, province_value, district_value=None, district_level=False):
        if _blank(province_value):
            return MatchResult(EMPTY_PROVINCE)
        p = self.find_province(province_value)
        if p is None:
            return MatchResult(UNKNOWN_PROVINCE)
        if not district_level:
            return MatchResult(OK, p.values[str(year)], p.name, code=p.plate)
        if _blank(district_value):
            return MatchResult(EMPTY_DISTRICT, province=p.name)
        d = p.find(district_value)
        if d is None:
            return MatchResult(UNKNOWN_DISTRICT, province=p.name)
        population = d.values[str(year)]
        status = OK if population else NO_YEAR
        return MatchResult(status, population, p.name, d.name, d.code)

    def suggest(self, province_value, district_value=None, district_level=False):
        if _blank(province_value):
            return ""
        p = self.find_province(province_value)
        if p is None:
            if as_code(province_value) is not None:
                return ""
            near = get_close_matches(fold(province_value), list(self.provinces), 1, 0.7)
            return self.provinces[near[0]].name if near else ""
        if not district_level or _blank(district_value) or as_code(district_value) is not None:
            return ""
        if p.find(district_value) is not None:
            return ""
        key = fold(district_value)
        others = [q for q in self.provinces.values() if key in q.districts and key != MERKEZ]
        if len(others) == 1:
            return f"{others[0].districts[key].name} ({others[0].name})"
        near = get_close_matches(key, list(p.districts), 1, 0.7)
        return p.districts[near[0]].name if near else ""


_CODE = re.compile(r"^\d+(?:\.0+)?$")


def as_code(value):
    if value is None or isinstance(value, bool):
        return None
    if isinstance(value, int):
        return value
    if isinstance(value, float):
        return int(value) if value.is_integer() else None
    s = str(value).strip()
    if _CODE.match(s):
        return int(float(s))
    return None


def _blank(value):
    return value is None or str(value).strip() == "" or str(value) == "NULL"
