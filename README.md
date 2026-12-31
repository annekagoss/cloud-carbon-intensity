# Regional Cloud Carbon Intensity

A WIP web page that shows every public AWS, Google Cloud and Azure
region on a map, colored by the carbon intensity of its local electricity
grid, with a ranked list of the cleanest regions.

**Status:** the page itself (`site/`) is built and tested against **synthetic
sample data**. The region → grid-zone dataset (`data/regions.yaml`, 134
regions) is done. The data providers (starting with annual averages),
scheduled refresh and deployment are still to do, so there is no live URL
yet.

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

If `data/latest.json` doesn't exist, the server uses the committed sample
(`data/sample/latest.json`) with its timestamps moved to the current hour.
The page still labels it "Sample data".

## Region dataset

`data/regions.yaml` maps every public AWS, Google Cloud and Azure region to
its location and grid zones. To check it:

```sh
pip install -e ".[dev]"
python scripts/validate_regions.py
# also check zone codes and coordinates against Electricity Maps' zones:
python scripts/validate_regions.py --electricitymaps-config path/to/electricitymaps-contrib/config/zones
```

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
data/        regions.yaml (region → grid zones); sample/ synthetic latest.json used by tests
rcci/        Python package: region dataset loading and validation (providers to come)
scripts/     serve_site.mjs (npm start), validate_regions.py, make_sample_latest.py
docs/        LATEST_JSON.md, METHODOLOGY.md, DATA_SOURCES.md
tests/       test_regions.py; site/ unit and browser tests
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
- The current sample data, including its region list, is illustrative and
  unverified.

See [docs/METHODOLOGY.md](docs/METHODOLOGY.md) and
[docs/DATA_SOURCES.md](docs/DATA_SOURCES.md).
