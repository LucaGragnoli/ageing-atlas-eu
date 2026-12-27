"""Check that the atlas is reproducible and that its tables are consistent.

    python3 check.py

1. Every input file and index.html must match the fingerprints in SHA256SUMS.
2. Building the page again must give exactly the index.html in this folder.
3. Regions must add up to the national totals.

Small census gaps are expected, because Eurostat rounds and adjusts regional
census figures. Regions with a missing value are left out of the sums.
"""
import hashlib
import sys
from collections import defaultdict

from build import ROOT, render, table


def content(path):
    # Git on Windows may change line endings; the content is what counts.
    return (ROOT / path).read_bytes().replace(b"\r\n", b"\n")


failed = False
for line in (ROOT / "SHA256SUMS").read_text(encoding="utf-8").splitlines():
    expected, path = line.split(maxsplit=1)
    if hashlib.sha256(content(path)).hexdigest() != expected:
        failed = True
        print("CHANGED", path)
print("Fingerprints:", "some files have changed" if failed else "all files match")

same = render()[0].replace(b"\r\n", b"\n") == content("index.html")
failed |= not same
print("Rebuild:", "identical to index.html, byte for byte" if same else "DIFFERENT from index.html")
print()

countries = {r["country"]: r for r in table("countries.csv")}
regions, census = table("regions.csv"), table("census_2021_nuts2.csv")
country_of = {r["nuts2"]: r["country"] for r in regions}

CHECKS = [
    ("Population 2025", regions, "population_2025", "population_2025"),
    ("Aged 75+ 2025", regions, "population_75plus_2025", "people_75plus_2025"),
    ("Aged 65-84 2021", census, "people_65_84", "people_65_84_2021"),
    ("Aged 85+ 2021", census, "people_85plus", "people_85plus_2021"),
    ("Alone 65-84 2021", census, "alone_65_84", "alone_65_84_2021"),
    ("Alone 85+ 2021", census, "alone_85plus", "alone_85plus_2021"),
]
nuts3 = [{"country": country_of[r["nuts2"]], **r} for r in table("projection_75plus_2050_nuts3.csv")]
CHECKS.append(("Aged 75+ 2050", nuts3, "people_75plus_2050", "people_75plus_2050"))

worst = 0
for label, rows, column, national in CHECKS:
    total = defaultdict(int)
    for r in rows:
        total[r["country"]] += r[column] or 0
    gaps = {k: total[k] - countries[k][national] for k in countries if total[k] != countries[k][national]}
    largest = max((abs(g) / countries[k][national] for k, g in gaps.items()), default=0)
    worst = max(worst, largest)
    print(f"{label:18} largest gap {100 * largest:.3f}%  {gaps or 'exact'}")

failed |= worst >= 0.005
print("\nFAILED" if failed else "\nOK: the atlas is reproduced exactly")
sys.exit(failed)
