# Regional Cloud Carbon Intensity

A WIP web page that shows every public AWS, Google Cloud and Azure
region on a map, colored by the carbon intensity of its local electricity
grid, with a ranked list of the cleanest regions.

**Status:** up to 81 of the 134 regions in `data/regions.yaml` have **hourly data**
from free public grid sources, in Europe, the UK, the US, Ontario, Québec,
Australia, Taiwan and Brazil. The other 53 show their annual average, because
no free source covers them. The page isn't deployed yet, so there is no live
URL.

## What the page does

- One marker per cloud region, colored on a fixed blue → red scale
  (gCO₂eq/kWh), with a legend. Co-located regions are pushed apart on screen
  with a line back to their true location, so none hide each other.
- Filters by provider and continent. They apply to the map and the list,
  and are kept in the URL so a view can be shared.
- A "cleanest regions right now" ranked list. It's also the accessible,
  text-only version of the map.
- Region details on click or tap: value, what the electricity is generated
  from, how it compares with the past week and the yearly average, data time
  and source.
- "Cleaner than usual" and "Dirtier than usual" badges, for grids more than 15%
  from their 7-day average.
- A "Live only" filter.
- Honest labeling: "Updated" time, a warning when data is out of date,
  hollow markers and badges for annual-average fallbacks, estimated values
  and low-confidence mappings, and a banner on sample data.
- Works on a 380px-wide screen. Supports light and dark mode.

The page only reads a static `data/latest.json` and never calls a carbon API,
so no API key reaches the browser. The format is in
[docs/LATEST_JSON.md](docs/LATEST_JSON.md).

## Run it locally

Needs Node 22+. There are no dependencies to install.

```sh
npm run live                                  # fetch live data, then serve it (also needs Python 3.11+)
npm start                                     # annual averages only, http://127.0.0.1:8000/
npm start -- --port 3000                      # another port
npm start -- --data path/to/latest.json       # serve a specific data file
```

`npm run live` needs no API keys. It can take a few minutes, because the European
source is sometimes slow. A country that doesn't answer shows its annual average,
and running it again fills in more of them.

`npm start` serves the committed `data/latest.json` (annual averages). Add
`-- --sample` for the synthetic sample, which has live-style readings and edge
cases; the page labels it "Sample data".

## Region dataset

`data/regions.yaml` maps every public AWS, Google Cloud and Azure region to
its location and grid zones. To check it:

```sh
pip install -e ".[dev]"
python scripts/validate_regions.py
# also check zone codes and coordinates against Electricity Maps' zones:
python scripts/validate_regions.py --electricitymaps-config path/to/electricitymaps-contrib/config/zones
```

## Update the data

```sh
pip install -e ".[update]"
python scripts/update_annual_factors.py   # download Ember and eGRID into data/annual/
python scripts/build_latest.py            # write data/latest.json
```

The second script reads only committed files, so it needs no network access
or API key. Commit `data/annual/` and `data/latest.json` together.

## Tests

```sh
npm test                                             # logic
pip install pytest playwright && playwright install chromium
npm run test:browser                                 # browser, desktop and 380px
```

Python checks: `ruff check . && pytest tests/test_regions.py tests/test_annual.py tests/test_live.py`.

All of these run in CI (`.github/workflows/`).

## Layout

```
site/        static page: index.html, css/, js/ (ES modules, no build step), vendor/
data/        latest.json (what the page shows); regions.yaml (region → grid zones);
             annual/ (extracts from Ember and eGRID); sample/ synthetic latest.json used by tests
rcci/        Python package: region dataset loading, annual-average providers, snapshot builder;
             live/ has one module per live source
scripts/     build_live.py, update_annual_factors.py, build_latest.py, serve_site.mjs (npm start),
             validate_regions.py, make_sample_latest.py
docs/        LATEST_JSON.md, METHODOLOGY.md, DATA_SOURCES.md
tests/       test_regions.py, test_annual.py, test_live.py; site/ unit and browser tests
```

## Deploy

A GitHub Pages workflow publishes the page when started by hand. See
[docs/DEPLOY.md](docs/DEPLOY.md).

## Limitations

- Region locations are approximate. Providers don't publish exact data
  center sites.
- Region → grid-zone mappings are approximate, and some are marked low
  confidence.
- Grid intensity is not a cloud provider's own footprint. Renewable energy
  purchases are not reflected.
- Live values cover electricity generated on each grid, not imports.
- US and Brazilian data is published a day late.
- Annual averages for the US (EPA eGRID) count power-plant emissions only. All
  other values, live ones included, are lifecycle estimates.
- Most countries have one national figure for all their regions.
- Québec's data is licensed for non-commercial use only.

See [docs/METHODOLOGY.md](docs/METHODOLOGY.md) and
[docs/DATA_SOURCES.md](docs/DATA_SOURCES.md).
