"""Download every source again and compare it with the tables in data/ and geo/.

    python3 download.py            compare only, change nothing
    python3 download.py --update   also write the downloaded values into data/

Eurostat revises its figures, so differences can appear over time. The files
in this repository are the versions the published atlas was built from.
Needs an internet connection and no package outside the standard library.
"""
import csv
import hashlib
import json
import sys
import urllib.parse
import urllib.request

from build import ROOT, table

API = "https://ec.europa.eu/eurostat/api/dissemination/statistics/1.0/data/"
RAW = "https://raw.githubusercontent.com/"
NUTS2JSON = RAW + "eurostat/Nuts2json/2df203e9ababad5d88f7de8e81808975aa55f55b/pub/v2/2024/3035/20M/2.json"
ROME_BOUNDARIES = RAW + "urbe-hub/quartieri-roma-2026/b77681bb7202492aa0ed8084f8fca3af0ba5e08d/data/municipi-roma.geojson"
ROME_YEARBOOK = RAW + "urbe-hub/roma-in-chiaro/abaf917a23f97fad97946ca4fb79f6333d7b4f87/data/snapshot/profilo_annuario.json"


def get(url):
    request = urllib.request.Request(url, headers={"User-Agent": "ageing-atlas"})
    with urllib.request.urlopen(request, timeout=180) as response:
        return response.read()


def eurostat(dataset, **query):
    """Return {(geo, year): value} in Eurostat's own order. One code per other dimension."""
    params = [("format", "JSON"), ("lang", "EN")]
    for key, value in query.items():
        params += [(key, v) for v in (value if isinstance(value, (list, tuple)) else [value])]
    data = json.loads(get(API + dataset + "?" + urllib.parse.urlencode(params)))
    if "error" in data:
        raise SystemExit(f"{dataset}: {data['error']}")
    names, sizes = data["id"], data["size"]
    loose = [n for n, s in zip(names, sizes) if s != 1 and n not in ("geo", "time")]
    if loose:
        raise SystemExit(f"{dataset}: choose one code for {loose}")
    geo, time = (data["dimension"][d]["category"]["index"] for d in ("geo", "time"))
    out = {}
    for g, i in geo.items():
        for t, j in time.items():
            # geo and time are the last two dimensions of every dataset used here
            value = data["value"].get(str(i * len(time) + j))
            if value is not None:
                out[g, int(t)] = value
    return out


# --- What each column is ------------------------------------------------------

CENSUS = dict(isced11="TOTAL", unit="NR", time=2021)
SPENDING = dict(unit="PC_CHE", time=2024)
HOUSEWORK = dict(isced11="TOTAL", hlth_pb="TOTAL", sex="T", age="Y_GE65", unit="PC", time=2019)
FAMILY = dict(isced11="TOTAL", pers_cat="FAM_REL", age="Y_GE75", sex="T", unit="PC", time=2022)
INTERNET = dict(indic_is="I_IU3", ind_type="Y65_74", unit="PC_IND")
HEALTHY = dict(sex="T", unit="YR", time=2024)

REGION_COLUMNS = {
    "population_2025": ("demo_r_pjangroup", dict(sex="T", unit="NR", age="TOTAL", time=2025)),
    "population_75plus_2025": ("demo_r_pjangroup", dict(sex="T", unit="NR", age="Y_GE75", time=2025)),
    "land_area_km2_2026": ("reg_area3", dict(landuse="L0008", unit="KM2", time=2026)),
    "net_income_pps_2023": ("nama_10r_2hhinc", dict(na_item="B6N", direct="BAL", unit="PPS_EU27_2020_HAB", time=2023)),
}
STUDENTS = dict(isced11="ED5-8", sex="T", unit="NR")
# Latest figure published where 2024 is missing. Berlin and Hamburg are listed
# under their federal state, two Dutch provinces under their former code.
STUDENT_SOURCE = {"DE30": ("DE3", 2020), "DE60": ("DE6", 2020),
                  "NL32": ("NL32", 2021), "NL35": ("NL31", 2021), "NL36": ("NL33", 2021)}

CENSUS_COLUMNS = {
    "people_65_84": dict(hhstatus="TOTAL", age="Y65-84", sex="T"),
    "people_85plus": dict(hhstatus="TOTAL", age="Y_GE85", sex="T"),
    "alone_65_84": dict(hhstatus="P1", age="Y65-84", sex="T"),
    "alone_85plus": dict(hhstatus="P1", age="Y_GE85", sex="T"),
}
MEN_COLUMNS = {
    "men_65_84": dict(hhstatus="TOTAL", age="Y65-84", sex="M"),
    "men_85plus": dict(hhstatus="TOTAL", age="Y_GE85", sex="M"),
    "men_alone_65_84": dict(hhstatus="P1", age="Y65-84", sex="M"),
    "men_alone_85plus": dict(hhstatus="P1", age="Y_GE85", sex="M"),
}
COUNTRY_COLUMNS = {
    "population_2025": REGION_COLUMNS["population_2025"],
    "people_75plus_2025": REGION_COLUMNS["population_75plus_2025"],
    "people_75plus_2050": ("proj_25np", dict(projection="BSL", sex="T", unit="PER", age="Y_GE75", time=2050)),
    **{f"{c}_2021": ("cens_21he_r2", {**CENSUS, **q}) for c, q in {**CENSUS_COLUMNS, **MEN_COLUMNS}.items()},
    "sees_family_daily_75plus_pct_2022": ("ilc_scp09", dict(FAMILY, frequenc="DAY")),
    "sees_family_weekly_75plus_pct_2022": ("ilc_scp09", dict(FAMILY, frequenc="WEEK")),
    "hourly_labour_cost_eur_2025": ("lc_lci_lev", dict(lcstruct="D1_D4_MD5", nace_r2="Q", unit="EUR", time=2025)),
    "housework_difficulty_moderate_pct_2019": ("hlth_ehis_ha1e", dict(HOUSEWORK, lev_limit="MOD")),
    "housework_difficulty_severe_pct_2019": ("hlth_ehis_ha1e", dict(HOUSEWORK, lev_limit="SEV")),
    "housework_difficulty_any_pct_2019": ("hlth_ehis_ha1e", dict(HOUSEWORK, lev_limit="LTD")),
    "home_care_75plus_pct_2019": ("hlth_ehis_am7e", dict(isced11="TOTAL", sex="T", age="Y_GE75", unit="PC", time=2019)),
    "median_income_65plus_pps_2025": ("ilc_di03", dict(statinfo="MED_EI", unit="PPS", sex="T", age="Y_GE65", time=2025)),
    "internet_65_74_pct_2016": ("isoc_ci_ifp_iu", dict(INTERNET, time=2016)),
    "internet_65_74_pct_2026": ("isoc_ci_ifp_iu", dict(INTERNET, time=2026)),
    "health_spending_government_pct_2024": ("hlth_sha11_hf", dict(SPENDING, icha11_hf="HF11")),
    "health_spending_compulsory_insurance_pct_2024": ("hlth_sha11_hf", dict(SPENDING, icha11_hf="HF12_13")),
    "health_spending_out_of_pocket_pct_2024": ("hlth_sha11_hf", dict(SPENDING, icha11_hf="HF3")),
    "long_term_care_pct_gdp_2024": ("hlth_sha11_hc", dict(icha11_hc="HC3", unit="PC_GDP", time=2024)),
    "unmet_medical_need_65plus_pct_2025": ("hlth_silc_08", dict(reason="TXP_TFAR_WLIST", age="Y_GE65", sex="T",
                                                                quant_inc="TOTAL", unit="PC", time=2025)),
    "healthy_life_years_at_65_2024": ("hlth_hlye", dict(HEALTHY, hlth_hle="HLY_Y65")),
    "life_expectancy_at_65_2024": ("hlth_hlye", dict(HEALTHY, hlth_hle="LE_Y65")),
}
ONE_DECIMAL = {"internet_65_74_pct_2016", "internet_65_74_pct_2026"}  # published with two
ROME_COLUMNS = {"residents_2024": "residenti_2024", "residents_65plus": "residenti_65_e_oltre", "area_km2": "superficie_kmq",
                "mean_taxable_income_eur_2023": "reddito_imponibile_medio_eur", "older_people_assisted": "anziani_assistiti"}


# --- Comparison ---------------------------------------------------------------

class Report:
    def __init__(self):
        self.cells = self.changed = 0

    def cell(self, place, row, column, new):
        """Compare one cell with the download and put the new value in the row."""
        if isinstance(new, float) and new.is_integer():
            new = int(new)
        self.cells += 1
        if new != row[column]:
            self.changed += 1
            print(f"  {place} {column}: stored {row[column]}, downloaded {new}")
            row[column] = new


def save(name, rows):
    with open(ROOT / "data" / name, "w", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(f, rows[0], lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)


def main(update):
    report, tables = Report(), {}

    print("Regions")
    rows = tables["regions.csv"] = table("regions.csv")
    for column, (dataset, query) in REGION_COLUMNS.items():
        values = eurostat(dataset, geoLevel="nuts2", **query)
        for r in rows:
            report.cell(r["nuts2"], r, column, values.get((r["nuts2"], query["time"])))
    values = eurostat("educ_uoe_enrt06", geoLevel="nuts2", time=2024, **STUDENTS)
    for code, year in STUDENT_SOURCE.values():
        values.update(eurostat("educ_uoe_enrt06", geo=code, time=year, **STUDENTS))
    for r in rows:
        source = STUDENT_SOURCE.get(r["nuts2"], (r["nuts2"], 2024))
        report.cell(r["nuts2"], r, "tertiary_students_2024", values.get(source))

    print("2021 census")
    rows = tables["census_2021_nuts2.csv"] = table("census_2021_nuts2.csv")
    for column, query in CENSUS_COLUMNS.items():
        values = eurostat("cens_21he_r2", geoLevel="nuts2", **CENSUS, **query)
        for r in rows:
            report.cell(r["nuts2"], r, column, values.get((r["nuts2"], 2021)))

    print("Countries")
    rows = tables["countries.csv"] = table("countries.csv")
    for column, (dataset, query) in COUNTRY_COLUMNS.items():
        values = eurostat(dataset, geoLevel="country", **query)
        for r in rows:
            value = values.get((r["country"], query["time"]))
            if value is not None and column in ONE_DECIMAL:
                value = round(value, 1)
            report.cell(r["country"], r, column, value)

    print("Projections")
    rows = tables["projections_national.csv"] = table("projections_national.csv")
    places = {r["country"]: {"EU": "EU27_2020"}.get(r["country"], r["country"]) for r in rows}
    years = sorted({r["year"] for r in rows})
    for column, age in (("population", "TOTAL"), ("people_75plus", "Y_GE75")):
        values = eurostat("proj_25np", projection="BSL", sex="T", unit="PER", age=age, time=years, geo=list(places.values()))
        for r in rows:
            report.cell(f"{r['country']} {r['year']}", r, column, values.get((places[r["country"]], r["year"])))
    rows = tables["projection_75plus_2050_nuts3.csv"] = table("projection_75plus_2050_nuts3.csv")
    values = eurostat("proj_25rp5", projection="BSL", sex="T", unit="PER", age="Y_GE75", time=2050, geoLevel="nuts3")
    areas = {}
    for (code, _), value in values.items():
        areas.setdefault(code[:4], []).append(value)
    for r in rows:
        found = areas.get(r["nuts2"], [])
        value = found[r["nuts3_order"] - 1] if r["nuts3_order"] <= len(found) else None
        report.cell(f"{r['nuts2']} area {r['nuts3_order']}", r, "people_75plus_2050", value)

    print("Rome")
    rows = tables["rome_districts.csv"] = table("rome_districts.csv")
    yearbook = json.loads(get(ROME_YEARBOOK))["municipi"]
    for r in rows:
        for column, key in ROME_COLUMNS.items():
            value = yearbook[str(r["district"])][key]
            report.cell(f"District {r['roman']}", r, column, round(value) if column.startswith("mean") else value)

    print("Boundaries")
    for name, url in (("nuts2_2024.json", NUTS2JSON), ("rome_districts.geojson", ROME_BOUNDARIES)):
        same = hashlib.sha256(get(url)).digest() == hashlib.sha256((ROOT / "geo" / name).read_bytes()).digest()
        report.cells += 1
        report.changed += not same
        print(f"  {name}: {'identical' if same else 'DIFFERENT'}")

    print(f"\n{report.cells} values checked, {report.changed} different")
    if update and report.changed:
        for name, rows in tables.items():
            save(name, rows)
        print("Tables updated. Run build.py to make the new page.")
    return 1 if report.changed and not update else 0


if __name__ == "__main__":
    sys.exit(main("--update" in sys.argv[1:]))
