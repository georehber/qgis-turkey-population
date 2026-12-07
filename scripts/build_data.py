import csv
import json
import os
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
from georehber_turkey_population.core.population import PopulationData

OUT = os.path.join(ROOT, "georehber_turkey_population", "data", "population.json")
SOURCE = "TÜİK, Adrese Dayalı Nüfus Kayıt Sistemi (ADNKS)"
ROW = re.compile(r"^(?P<il>.+?)\((?P<ilce>.+)\)-(?P<code>\d+)$")


def read_csv(path, years):
    year = None
    with open(path, "r", encoding="utf-8-sig", newline="") as f:
        for row in csv.reader(f, delimiter="|"):
            if len(row) < 3:
                continue
            if row[0].strip().isdigit():
                year = row[0].strip()
            m = ROW.match(row[1].strip())
            if not m:
                continue
            if year is None:
                raise SystemExit(f"{path}: district row before any year: {row}")
            pop_text = row[2].strip()
            if not pop_text:
                continue
            pop = int(round(float(pop_text)))
            il, ilce = m.group("il").strip(), m.group("ilce").strip()
            prov = years.setdefault(year, {}).setdefault(il, {"total": 0, "districts": {}, "codes": {}})
            if ilce in prov["districts"]:
                raise SystemExit(f"{path}: duplicate district {il}/{ilce} in {year}")
            prov["districts"][ilce] = pop
            prov["codes"][ilce] = int(m.group("code"))
            prov["total"] += pop


def main(paths):
    if not paths:
        raise SystemExit(__doc__)
    years = {}
    for p in paths:
        read_csv(p, years)
    payload = {
        "source": SOURCE,
        "years": {
            y: {"provinces": dict(sorted(provs.items()))}
            for y, provs in sorted(years.items())
        },
    }
    data = PopulationData(payload)
    for y in data.years():
        print(f"{y}: {data.province_count(y)} il, {data.district_count(y)} ilçe, "
              f"toplam {sum(p['total'] for p in years[y].values()):,}")
    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    with open(OUT, "w", encoding="utf-8", newline="\n") as f:
        json.dump(payload, f, ensure_ascii=False, indent=1, sort_keys=False)
        f.write("\n")
    print("Yazıldı:", OUT, os.path.getsize(OUT), "bayt")


if __name__ == "__main__":
    main(sys.argv[1:])
