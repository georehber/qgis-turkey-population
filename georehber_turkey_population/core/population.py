import json
import re
from dataclasses import dataclass

from .normalize import fold, province_candidates
from .plates import PLATES

OK = "ok"
EMPTY_PROVINCE = "empty_province"
UNKNOWN_PROVINCE = "unknown_province"
EMPTY_DISTRICT = "empty_district"
UNKNOWN_DISTRICT = "unknown_district"

MERKEZ = "merkez"


@dataclass
class MatchResult:
    status: str
    population: object = None
    province: str = ""
    district: str = ""

    @property
    def ok(self):
        return self.status == OK


class _Year:
    def __init__(self, provinces):
        self.provinces = {}
        for name, item in provinces.items():
            districts = {}
            codes = {}
            raw_codes = item.get("codes", {})
            for dname, pop in item["districts"].items():
                key = fold(dname)
                if key in districts:
                    raise ValueError(f"Duplicate district key {key!r} in {name}")
                districts[key] = (dname, int(pop))
                if dname in raw_codes:
                    code = int(raw_codes[dname])
                    if code in codes:
                        raise ValueError(f"Duplicate district code {code} in {name}")
                    codes[code] = (dname, int(pop))
            pkey = fold(name)
            if pkey in self.provinces:
                raise ValueError(f"Duplicate province key {pkey!r}")
            self.provinces[pkey] = (name, int(item["total"]), districts, codes)
        self.plates = {}
        for plate, name in PLATES.items():
            hit = self.provinces.get(fold(name))
            if hit is not None:
                self.plates[plate] = hit

    def find_province(self, value):
        code = as_code(value)
        if code is not None:
            return self.plates.get(code)
        for key in province_candidates(value):
            if key in self.provinces:
                return self.provinces[key]
        return None


class PopulationData:

    def __init__(self, payload):
        self.source = payload.get("source", "")
        self._years = {str(y): _Year(v["provinces"]) for y, v in payload["years"].items()}
        if not self._years:
            raise ValueError("No population years in data")

    @classmethod
    def from_file(cls, path):
        with open(path, "r", encoding="utf-8") as f:
            return cls(json.load(f))

    def years(self):
        return sorted(self._years, reverse=True)

    def latest_year(self):
        return self.years()[0]

    def province_count(self, year):
        return len(self._years[str(year)].provinces)

    def district_count(self, year):
        return sum(len(p[2]) for p in self._years[str(year)].provinces.values())

    def match(self, year, province_value, district_value=None, district_level=False):
        y = self._years[str(year)]
        if _blank(province_value):
            return MatchResult(EMPTY_PROVINCE)
        prov = y.find_province(province_value)
        if prov is None:
            return MatchResult(UNKNOWN_PROVINCE)
        pname, ptotal, districts, codes = prov
        if not district_level:
            return MatchResult(OK, ptotal, pname)
        if _blank(district_value):
            return MatchResult(EMPTY_DISTRICT, province=pname)
        hit = _find_district(districts, codes, pname, district_value)
        if hit is None:
            return MatchResult(UNKNOWN_DISTRICT, province=pname)
        dname, dpop = hit
        return MatchResult(OK, dpop, pname, dname)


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


def _find_district(districts, codes, province_name, value):
    code = as_code(value)
    if code is not None:
        return codes.get(code)
    key = fold(value)
    if key in districts:
        return districts[key]
    if MERKEZ in districts:
        p = fold(province_name)
        if key in (p, p + MERKEZ, MERKEZ + p):
            return districts[MERKEZ]
        for alias in province_candidates(value):
            if alias == p:
                return districts[MERKEZ]
    return None
