import os
import sys
import unicodedata

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from georehber_turkey_population.core import population as P
from georehber_turkey_population.core.normalize import fold, province_candidates, turkish_key

DATA_PATH = os.path.join(ROOT, "georehber_turkey_population", "data", "population.json")


@pytest.fixture(scope="module")
def data():
    return P.PopulationData.from_file(DATA_PATH)


@pytest.fixture(scope="module")
def raw():
    import json
    with open(DATA_PATH, encoding="utf-8") as f:
        return json.load(f)


def tr_upper(s):
    return s.replace("i", "İ").replace("ı", "I").upper()


def ascii_only(s):
    s = s.translate(str.maketrans("çğıöşüÇĞİÖŞÜ", "cgiosuCGIOSU"))
    s = unicodedata.normalize("NFKD", s)
    return "".join(c for c in s if not unicodedata.combining(c))


def spellings(name):
    a = ascii_only(name)
    return {name, tr_upper(name), name.lower(), a, a.upper(), a.lower(), f"  {name}  "}


@pytest.mark.parametrize("text", ["İZMİR", "İzmir", "izmir", "Izmir", "IZMIR", " izmir "])
def test_fold_izmir(text):
    assert fold(text) == "izmir"


def test_fold_misc():
    assert fold("Şanlıurfa") == fold("SANLIURFA") == fold("ŞANLIURFA") == "sanliurfa"
    assert fold("Hakkâri") == fold("Hakkari") == "hakkari"
    assert fold("K.Maraş") == "kmaras"
    assert fold(None) == ""


def test_province_candidates():
    assert "afyonkarahisar" in province_candidates("Afyon")
    assert "mersin" in province_candidates("İçel")
    assert "adana" in province_candidates("Adana İli")


def test_counts(data):
    y = data.latest_year()
    assert data.years() == [str(n) for n in range(2025, 2006, -1)]
    assert len(data.provinces) == 81
    assert data.district_count(y) == 973


def test_province_total_is_sum_of_districts(raw):
    for i, y in enumerate(raw["years"]):
        for name, p in raw["provinces"].items():
            total = sum(d["values"][i] or 0 for d in p["districts"].values())
            assert total == p["values"][i] if int(y) >= 2013 else total <= p["values"][i], (y, name)


def test_every_year_matches_every_place(data, raw):
    for i, y in enumerate(raw["years"]):
        for name, p in raw["provinces"].items():
            assert data.match(y, name).population == p["values"][i]
            for dname, d in p["districts"].items():
                r = data.match(y, name, dname, district_level=True)
                assert (r.status, r.population) == ((P.OK if d["values"][i] else P.NO_YEAR), d["values"][i])


def test_new_districts_have_no_old_population(data):
    r = data.match("2017", "Hakkari", "Derecik", district_level=True)
    assert r.status == P.NO_YEAR and not r.ok and r.district == "Derecik"
    assert data.match("2018", "Hakkari", "Derecik", district_level=True).ok
    assert data.match("2016", "Aksaray", "Sultanhanı", district_level=True).status == P.NO_YEAR
    assert data.match("2017", "Aksaray", "Sultanhanı", district_level=True).ok


@pytest.mark.parametrize("year,total", [("2007", 70_586_256), ("2024", 85_664_944), ("2025", 86_092_168)])
def test_announced_totals(data, year, total):
    assert sum(p.values[year] for p in data.provinces.values()) == total


def test_all_81_provinces_all_spellings(data, raw):
    y = data.latest_year()
    for name, p in raw["provinces"].items():
        for s in spellings(name):
            r = data.match(y, s)
            assert r.ok, (name, s)
            assert r.population == p["values"][0]
            assert r.province == name


def test_all_districts_all_spellings(data, raw):
    y = data.latest_year()
    for pname, p in raw["provinces"].items():
        for dname, d in p["districts"].items():
            for s in spellings(dname):
                r = data.match(y, tr_upper(pname), s, district_level=True)
                assert r.ok and r.population == d["values"][0], (pname, dname, s)


def test_merkez_variants(data, raw):
    y = data.latest_year()
    provs = raw["provinces"]
    with_merkez = [n for n, p in provs.items() if "Merkez" in p["districts"]]
    assert len(with_merkez) == 51
    for name in with_merkez:
        expected = provs[name]["districts"]["Merkez"]["values"][0]
        for s in (name, tr_upper(name), f"{name} Merkez", f"MERKEZ {tr_upper(name)}", "Merkez"):
            r = data.match(y, name, s, district_level=True)
            assert r.ok and r.population == expected, (name, s)
            assert r.district == "Merkez"


def test_aliases(data):
    y = data.latest_year()
    assert data.match(y, "Afyon").province == "Afyonkarahisar"
    assert data.match(y, "İÇEL").province == "Mersin"
    assert data.match(y, "K.Maraş").province == "Kahramanmaraş"


def test_failures(data):
    y = data.latest_year()
    assert data.match(y, None).status == P.EMPTY_PROVINCE
    assert data.match(y, "  ").status == P.EMPTY_PROVINCE
    assert data.match(y, "Atlantis").status == P.UNKNOWN_PROVINCE
    assert data.match(y, "Adana", "", district_level=True).status == P.EMPTY_DISTRICT
    r = data.match(y, "Adana", "Yokköy", district_level=True)
    assert r.status == P.UNKNOWN_DISTRICT and r.province == "Adana"
    assert data.match(y, "Adana", "Adana", district_level=True).status == P.UNKNOWN_DISTRICT


TR_ALPHABET = "abcçdefgğhıijklmnoöprsştuüvyz"


def tr_sort_key(name):
    return [TR_ALPHABET.index(ch) for ch in name.replace("I", "ı").replace("İ", "i").lower()]


def test_plates_cover_all_provinces(data):
    from georehber_turkey_population.core.plates import PLATES
    assert sorted(PLATES) == list(range(1, 82))
    assert {p.plate: p.name for p in data.provinces.values()} == PLATES


def test_plates_follow_historic_alphabetical_order():
    from georehber_turkey_population.core.plates import PLATES
    historic = {"Mersin": "İçel", "Kahramanmaraş": "Maraş", "Şanlıurfa": "Urfa"}
    names = [historic.get(PLATES[i], PLATES[i]) for i in range(1, 68)]
    assert names == sorted(names, key=tr_sort_key)


@pytest.mark.parametrize("value", [35, "35", " 35 ", 35.0, "35.0", "035"])
def test_plate_values(data, value):
    assert data.match(data.latest_year(), value).province == "İzmir"


@pytest.mark.parametrize("value", [0, 82, -6, 6.5, "6a", "6.5"])
def test_bad_plate_values(data, value):
    assert data.match(data.latest_year(), value).status == P.UNKNOWN_PROVINCE


def test_leading_zero_plate(data):
    y = data.latest_year()
    assert data.match(y, "06").province == "Ankara"
    assert data.match(y, 6).province == "Ankara"


def test_plate_with_district_name(data):
    r = data.match(data.latest_year(), 35, "ÖDEMİŞ", district_level=True)
    assert r.ok and r.district == "Ödemiş"


def test_all_district_codes(data, raw):
    y = data.latest_year()
    seen = set()
    for pname, item in raw["provinces"].items():
        for dname, d in item["districts"].items():
            code = d["code"]
            assert code not in seen
            seen.add(code)
            for v in (code, str(code), float(code)):
                r = data.match(y, pname, v, district_level=True)
                assert r.ok and r.district == dname and r.population == d["values"][0] and r.code == code
    assert len(seen) == data.district_count(y)


def test_district_code_from_other_province(data):
    y = data.latest_year()
    code = data.match(y, "Adana", "Aladağ", district_level=True).code
    assert code == 1757
    assert data.match(y, "İzmir", code, district_level=True).status == P.UNKNOWN_DISTRICT
    assert data.match(y, 1, code, district_level=True).district == "Aladağ"


def test_suggestions(data):
    assert data.suggest("İzmri") == "İzmir"
    assert data.suggest("Qwxz") == data.suggest(None) == data.suggest(99) == ""
    assert data.suggest("İzmir", "Bornva", True) == "Bornova"
    assert data.suggest("Manisa", "Bornova", True) == "Bornova (İzmir)"
    assert data.suggest("Hakkari", "Derecik", True) == ""


def test_turkish_order():
    names = ["Zonguldak", "İzmir", "Iğdır", "Çorum", "Bursa", "Şırnak", "Sivas", "Hatay"]
    assert sorted(names, key=turkish_key) == ["Bursa", "Çorum", "Hatay", "Iğdır", "İzmir", "Sivas", "Şırnak",
                                              "Zonguldak"]
