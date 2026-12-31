# Regional Cloud Carbon Intensity

A WIP web page that shows every public AWS, Google Cloud and Azure
region on a map, colored by the carbon intensity of its local electricity
grid, with a ranked list of the cleanest regions.

**Status:** the page shows **annual averages** (not live data) for 133 of the
134 regions in `data/regions.yaml`: EPA eGRID for US regions and Ember for
all others. Live data, scheduled refresh and deployment are still to do, so
there is no live URL yet.

## What the page does

- One marker per cloud region, colored on a fixed blue → red scale
  (gCO₂eq/kWh), with a legend. Co-located regions are pushed apart on screen
  with a line back to their true location, so none hide each other.
- Filters by provider and continent. They apply to the map and the list,
  and are kept in the URL so a view can be shared.
- A "cleanest regions right now" ranked list. It's also the accessible,
  text-only version of the map.
- Region details on click or tap: region code, location, grid zone, value,
  signal type, data time and source.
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
npm start                                     # http://127.0.0.1:8000/
npm start -- --port 3000                      # another port
npm start -- --data path/to/latest.json       # serve a specific data file
```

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

Python checks: `ruff check . && pytest tests/test_regions.py`.

All of these run in CI (`.github/workflows/`).

## Layout

```
site/        static page: index.html, css/, js/ (ES modules, no build step), vendor/
data/        latest.json (what the page shows); regions.yaml (region → grid zones);
             annual/ (extracts from Ember and eGRID); sample/ synthetic latest.json used by tests
rcci/        Python package: region dataset loading, annual-average providers, snapshot builder
scripts/     update_annual_factors.py, build_latest.py, serve_site.mjs (npm start),
             validate_regions.py, make_sample_latest.py
docs/        LATEST_JSON.md, METHODOLOGY.md, DATA_SOURCES.md
tests/       test_regions.py, test_annual.py; site/ unit and browser tests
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
- US values (EPA eGRID) count power-plant emissions only, and values elsewhere
  (Ember) are lifecycle estimates, so the two aren't strictly comparable.
- Outside the US, every region in a country gets the national average.

See [docs/METHODOLOGY.md](docs/METHODOLOGY.md) and
[docs/DATA_SOURCES.md](docs/DATA_SOURCES.md).
