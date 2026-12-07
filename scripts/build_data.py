import csv
import json
import os
import re
import sys
import urllib.request

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
from georehber_turkey_population.core.plates import PLATES
from georehber_turkey_population.core.population import PopulationData

RAW = os.path.join(ROOT, "data-raw")
OUT = os.path.join(ROOT, "georehber_turkey_population", "data", "population.json")
SOURCE = "TÜİK, Adrese Dayalı Nüfus Kayıt Sistemi (ADNKS)"
URL = ("https://cip.tuik.gov.tr/Home/GetMapData?kaynak=medas&gostergeNo=ADNKS-GK137473-O29001"
       "&period=yillik&kayitSayisi=50&duzey=")
ROW = re.compile(r"^(?P<il>.+?)\((?P<ilce>.+)\)-(?P<code>\d+)$")


def fetch():
    for level, name in ((3, "tuik_il.json"), (4, "tuik_ilce.json")):
        with urllib.request.urlopen(URL + str(level), timeout=60) as r:
            content = r.read()
        json.loads(content)
        with open(os.path.join(RAW, name), "wb") as f:
            f.write(content)


def names():
    out = {}
    with open(os.path.join(RAW, "adnks_2024.csv"), encoding="utf-8-sig", newline="") as f:
        for row in csv.reader(f, delimiter="|"):
            m = ROW.match(row[1].strip()) if len(row) > 2 else None
            if m:
                out[int(m.group("code"))] = (m.group("il").strip(), m.group("ilce").strip(),
                                             int(float(row[2])))
    return out


def table(name):
    with open(os.path.join(RAW, name), encoding="utf-8") as f:
        raw = json.load(f)
    rows = {int(r["duzeyKodu"]): [int(v) if v else None for v in r["veri"]] for r in raw["veriler"]}
    return raw["tarihler"], rows


def main():
    if "--indir" in sys.argv:
        fetch()
    years, provinces = table("tuik_il.json")
    district_years, districts = table("tuik_ilce.json")
    assert years == district_years and sorted(provinces) == list(range(1, 82))
    known = names()
    current = {c for c, v in districts.items() if v[0]}
    if current != set(known):
        raise SystemExit(f"Yeni veya kaldırılmış ilçe kodu: {sorted(current ^ set(known))}")
    i24 = years.index("2024")
    for code, (_, _, population) in known.items():
        assert districts[code][i24] == population, code
    for i, y in enumerate(years):
        a, b = sum(v[i] or 0 for v in districts.values()), sum(v[i] for v in provinces.values())
        assert a == b, y
        print(y, f"{b:,}", sum(1 for c in known if districts[c][i]), "ilçe")
    payload = {"source": SOURCE, "years": years, "provinces": {}}
    for plate, name in sorted(PLATES.items(), key=lambda p: p[1]):
        payload["provinces"][name] = {
            "plate": plate, "values": provinces[plate],
            "districts": {d: {"code": c, "values": districts[c]}
                          for c, (p, d, _) in known.items() if p == name}}
    for i, y in enumerate(years):
        for name, p in payload["provinces"].items():
            total = sum(d["values"][i] or 0 for d in p["districts"].values())
            assert total <= p["values"][i], (y, name)
            assert int(y) < 2013 or total == p["values"][i], (y, name)
    PopulationData(payload)
    with open(OUT, "w", encoding="utf-8", newline="\n") as f:
        json.dump(payload, f, ensure_ascii=False, separators=(",", ":"))
        f.write("\n")
    print(OUT, os.path.getsize(OUT))


if __name__ == "__main__":
    main()
