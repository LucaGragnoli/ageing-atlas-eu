# Atlas of Ageing in the European Union

An interactive atlas of population ageing in the regions of the European Union and the 15 districts (*municipi*) of Rome, in Italian and English.

To see it, click the link under 'About' below the description of the repository. The page opens in Italian, and a button switches it to English.

## Reproduce it

You need Python 3.8 or later and no other package.

```
python3 build.py       # rebuild index.html from data/, geo/ and template.html
python3 check.py       # confirm that the result is identical, byte for byte
python3 download.py    # download the sources again and list any difference
```

- `build.py` and `check.py` work offline. `check.py` compares every input and `index.html` with the fingerprints in `SHA256SUMS`, builds the page again, and checks that the regions add up to the national totals.
- `download.py` holds the exact query behind every figure. It changes nothing unless you add `--update`, which writes the new values into `data/`. After an update, run `build.py`. The fingerprints will then no longer match, because the data have changed.

**Eurostat revises its figures.** The tables in `data/` are the version read in December 2026, so the published atlas can always be rebuilt even if the sources change. Later, `download.py` may report differences: these are revisions, not errors in the build.

## Files

| Path | Content |
|---|---|
| `index.html` | The finished atlas |
| `template.html` | Page design, charts and text, without the data |
| `build.py` | Computes the indicators, draws the map outlines and writes `index.html` |
| `check.py` | Reproducibility and consistency checks |
| `download.py` | Source queries and comparison with the stored tables |
| `data/` | Source figures as CSV tables. Years and units are in the column names |
| `geo/` | Boundaries of European regions and Rome districts |
| `SHA256SUMS` | Fingerprints of the inputs and of `index.html` |

## Sources

- **Eurostat**: population, 2021 census, EUROPOP2025 projections, income, health and health spending. Every dataset code is in `download.py` and linked at the bottom of the page.
- **Roma Capitale**, Statistical Yearbook 2025, taken from [Roma in chiaro](https://github.com/urbe-hub/roma-in-chiaro).
- **Regional boundaries**: © EuroGeographics, processed by [Nuts2json](https://github.com/eurostat/Nuts2json).
- **Rome district boundaries**: © OpenStreetMap contributors, [ODbL](https://opendatacommons.org/licenses/odbl/) licence, taken from [quartieri-roma-2026](https://github.com/urbe-hub/quartieri-roma-2026).

---

Realized with help from Claude Code
