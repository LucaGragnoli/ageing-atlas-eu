"""Build index.html, the Atlas of Ageing in Europe.

    python3 build.py

Reads the tables in data/ and the boundaries in geo/, computes the indicators,
draws the map outlines as SVG paths and writes everything into template.html.
Needs Python 3.8 or later and no other package.
"""
import csv
import json
import math
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parent

# Map window in EPSG:3035 metres. The map is 1000 units wide.
X0, Y0, X1, Y1 = 2.55e6, 1.38e6, 6.55e6, 5.42e6
SCALE = 1000 / (X1 - X0)
MARGIN = 2e5              # keep outlines this far outside the window
MIN_CONTEXT_AREA = 3e8    # drop tiny islands of non-EU countries, m2

# Regions too far away to draw: they have data but no outline.
OFF_MAP = {"FRY1", "FRY2", "FRY3", "FRY4", "FRY5", "PT20", "PT30", "ES70", "ES63", "ES64"}

# The 2021 census uses older region codes. Dutch regions were only renamed.
# Portuguese regions were redrawn, so their figures are estimates (see below).
CENSUS_CODE = {"NL35": "NL31", "NL36": "NL33",
               "PT19": "PT16", "PT1D": "PT16", "PT1A": "PT17", "PT1B": "PT17", "PT1C": "PT18"}

REGION_NAME = {"BE10": "Bruxelles-Capitale", "ITH1": "Alto Adige", "ITH2": "Trentino", "ITC2": "Valle d'Aosta"}


def number(text):
    if text == "":
        return None
    try:
        return int(text)
    except ValueError:
        try:
            return float(text)
        except ValueError:
            return text


def table(name):
    with open(ROOT / "data" / name, encoding="utf-8", newline="") as f:
        return [{k: number(v) for k, v in row.items()} for row in csv.DictReader(f)]


def pct(a, b):
    return round(100 * a / b, 1)


def svg_ring(points):
    return "M" + "L".join(f"{x:g} {y:g}" for x, y in points) + "Z"


def ring_area(ring):
    return abs(sum(a[0] * b[1] - b[0] * a[1] for a, b in zip(ring, ring[1:] + ring[:1]))) / 2


# --- European boundaries (TopoJSON) ------------------------------------------

class Topology:
    def __init__(self, path):
        self.data = json.loads(path.read_text(encoding="utf-8"))
        (sx, sy), (tx, ty) = self.data["transform"]["scale"], self.data["transform"]["translate"]
        self.arcs = []
        for arc in self.data["arcs"]:
            x = y = 0
            points = []
            for dx, dy, *_ in arc:
                x, y = x + dx, y + dy
                points.append((x * sx + tx, y * sy + ty))
            self.arcs.append(points)

    def geometries(self, layer):
        return self.data["objects"][layer]["geometries"]

    def ring(self, indexes):
        ring = []
        for i in indexes:
            arc = self.arcs[i] if i >= 0 else self.arcs[~i][::-1]
            ring += arc[1:] if ring else arc
        return ring

    def path(self, geometry, min_area=0):
        """SVG path of a geometry, rounded to 0.1 map units."""
        arcs = geometry.get("arcs", [])
        polygons = [arcs] if geometry["type"] == "Polygon" else arcs
        out = ""
        for polygon in polygons:
            for ring in map(self.ring, polygon):
                visible = any(X0 - MARGIN < x < X1 + MARGIN and Y0 - MARGIN < y < Y1 + MARGIN for x, y in ring)
                if not visible or ring_area(ring) < min_area:
                    continue
                points = []
                for x, y in ring:
                    p = (round((x - X0) * SCALE, 1), round((Y1 - y) * SCALE, 1))
                    if not points or points[-1] != p:
                        points.append(p)
                if len(points) > 3:
                    out += svg_ring(points)
        return out


# --- Regions -----------------------------------------------------------------

def build_regions(shapes):
    census = {r["nuts2"]: r for r in table("census_2021_nuts2.csv")}
    future = defaultdict(int)
    for r in table("projection_75plus_2050_nuts3.csv"):
        future[r["nuts2"]] += r["people_75plus_2050"]
    rows = table("regions.csv")
    over75 = {r["nuts2"]: r["population_75plus_2025"] for r in rows}

    def older(code):
        c = census[code]
        return c["people_65_84"] and c["people_65_84"] + c["people_85plus"]

    def alone(code):
        c = census[code]
        return c["alone_65_84"] + c["alone_85plus"]

    # Portugal, redrawn regions. PT17 was split into PT1A and PT1B; PT16 and
    # PT18 became PT19, PT1C and PT1D. People living alone are shared out by
    # population aged 75+, and the rate is that of the old area.
    split = {}
    for old, new in ((["PT17"], ["PT1A", "PT1B"]), (["PT16", "PT18"], ["PT19", "PT1C", "PT1D"])):
        total, base = sum(map(alone, old)), sum(map(older, old))
        for code in new:
            split[code] = (total * over75[code] / sum(over75[c] for c in new), total / base)

    regions = []
    for r in rows:
        code = r["nuts2"]
        old = CENSUS_CODE.get(code, code)
        if code in split:
            living_alone, rate = split[code]
        elif older(old):
            living_alone = alone(old)
            rate = living_alone / older(old)
        else:
            living_alone = rate = None
        shape = shapes.get(code)
        name = REGION_NAME.get(code) or (shape or {"properties": {}})["properties"].get("na") or r["city_it"]
        c85 = census[old] if code not in split else None
        regions.append({
            "id": code, "n": name, "c": r["country"], "city": r["city_it"],
            "pop": r["population_2025"], "p75": over75[code], "p50": future[code],
            "alone": living_alone and round(living_alone), "rate": rate and round(100 * rate, 1),
            "km": r["land_area_km2_2026"], "inc": r["net_income_pps_2023"], "stu": r["tertiary_students_2024"],
            "est": int(code in split),
            "d": TOPO.path(shape) if shape and code not in OFF_MAP else "",
            "r85": pct(c85["alone_85plus"], c85["people_85plus"]) if c85 and c85["alone_85plus"] else None,
            "en": r["city_en"],
        })
    return regions


# --- Countries and the EU ----------------------------------------------------

# Output key: column of data/countries.csv copied as it is.
COPIED = {
    "dif": "housework_difficulty_any_pct_2019", "mod": "housework_difficulty_moderate_pct_2019",
    "sev": "housework_difficulty_severe_pct_2019", "hc": "home_care_75plus_pct_2019",
    "pps": "median_income_65plus_pps_2025", "i0": "internet_65_74_pct_2016", "i1": "internet_65_74_pct_2026",
    "gov": "health_spending_government_pct_2024", "ins": "health_spending_compulsory_insurance_pct_2024",
    "oop": "health_spending_out_of_pocket_pct_2024", "ltc": "long_term_care_pct_gdp_2024",
    "un": "unmet_medical_need_65plus_pct_2025", "hly": "healthy_life_years_at_65_2024",
    "le": "life_expectancy_at_65_2024",
}


def living_alone_shares(r):
    """Share living alone: men, women, ages 65-84 and 85+."""
    men, men_alone = r["men_65_84_2021"] + r["men_85plus_2021"], r["men_alone_65_84_2021"] + r["men_alone_85plus_2021"]
    everyone = r["people_65_84_2021"] + r["people_85plus_2021"]
    everyone_alone = r["alone_65_84_2021"] + r["alone_85plus_2021"]
    return {"m": pct(men_alone, men), "f": pct(everyone_alone - men_alone, everyone - men),
            "y": pct(r["alone_65_84_2021"], r["people_65_84_2021"]),
            "o": pct(r["alone_85plus_2021"], r["people_85plus_2021"])}


def build_countries(shapes):
    rows = table("countries.csv")
    out = []
    for r in rows:
        daily, weekly = r["sees_family_daily_75plus_pct_2022"], r["sees_family_weekly_75plus_pct_2022"]
        alone = r["alone_65_84_2021"] + r["alone_85plus_2021"]
        out.append({
            "id": r["country"], "en": r["name_en"], "n": r["name_it"],
            "far": None if daily is None else round(100 - daily - weekly, 1),
            "lc": r["hourly_labour_cost_eur_2025"],
            "alone": pct(alone, r["people_65_84_2021"] + r["people_85plus_2021"]),
            "n75": r["people_75plus_2025"], "n50": r["people_75plus_2050"], "al": alone,
            **living_alone_shares(r), **{k: r[c] for k, c in COPIED.items()},
        })

    total = {k: sum(r[k] for r in rows) for k in rows[0] if k.endswith("_2021")}
    alone = total["alone_65_84_2021"] + total["alone_85plus_2021"]
    men_alone = total["men_alone_65_84_2021"] + total["men_alone_85plus_2021"]
    years, series = [], defaultdict(list)
    for r in table("projections_national.csv"):
        if r["year"] not in years:
            years.append(r["year"])
        series[r["country"]].append(pct(r["people_75plus"], r["population"]))
    out.append({"id": "EU", "years": years, "series": series, **living_alone_shares(total),
                "wshare": pct(alone - men_alone, alone)})

    # Neighbouring countries, drawn in grey for context.
    eu = {r["country"] for r in rows}
    neighbours = "".join(TOPO.path(g, MIN_CONTEXT_AREA) for g in TOPO.geometries("cntrg") if g.get("arcs"))
    neighbours += "".join(TOPO.path(g, MIN_CONTEXT_AREA) for code, g in shapes.items() if code[:2] not in eu)
    out.append({"id": "ctx", "d": neighbours})
    return out


# --- Rome --------------------------------------------------------------------

def build_rome():
    data = {r["district"]: r for r in table("rome_districts.csv")}
    features = json.loads((ROOT / "geo" / "rome_districts.geojson").read_text(encoding="utf-8"))["features"]

    def polygons(f):
        g = f["geometry"]
        return [g["coordinates"]] if g["type"] == "Polygon" else g["coordinates"]

    points = [p for f in features for polygon in polygons(f) for ring in polygon for p in ring]
    west, east = min(p[0] for p in points), max(p[0] for p in points)
    north = max(p[1] for p in points)
    shrink = math.cos(math.radians(41.9))  # degrees of longitude are shorter than degrees of latitude
    scale = 1000 / ((east - west) * shrink)

    out = []
    for f in sorted(features, key=lambda f: f["properties"]["municipio"]):
        r = data[f["properties"]["municipio"]]
        path, label = "", (0, 0, 0)
        for polygon in polygons(f):
            for ring in polygon:
                q = [(round((x - west) * shrink * scale, 1), round((north - y) * scale, 1)) for x, y in ring]
                path += svg_ring(q)
                # The label goes on the centroid of the largest ring.
                cross = [(a, b, a[0] * b[1] - b[0] * a[1]) for a, b in zip(q, q[1:] + q[:1])]
                area = sum(c for _, _, c in cross) / 2
                cx = sum((a[0] + b[0]) * c for a, b, c in cross) / 6 / area
                cy = sum((a[1] + b[1]) * c for a, b, c in cross) / 6 / area
                if abs(area) > label[0]:
                    label = (abs(area), round(cx), round(cy))
        out.append({"n": r["district"], "r": r["roman"], "w": r["areas"], "pop": r["residents_2024"],
                    "old": r["residents_65plus"], "km": r["area_km2"], "inc": r["mean_taxable_income_eur_2023"],
                    "ass": r["older_people_assisted"], "x": label[1], "y": label[2], "d": path})
    return out


def render():
    """Return the finished page and the data in it."""
    global TOPO
    TOPO = Topology(ROOT / "geo" / "nuts2_2024.json")
    shapes = {g["properties"]["id"]: g for g in TOPO.geometries("nutsrg")}
    data = [build_regions(shapes), build_countries(shapes), build_rome()]
    text = json.dumps(data, ensure_ascii=False, separators=(",", ":")).replace("</", "<\\/")
    page = (ROOT / "template.html").read_text(encoding="utf-8").replace("/*DATA*/", text)
    return page.encode("utf-8"), data


def main():
    page, data = render()
    (ROOT / "index.html").write_bytes(page)
    print(f"index.html written: {len(data[0])} regions, {len(data[1]) - 2} countries, {len(data[2])} Rome districts")


if __name__ == "__main__":
    main()
