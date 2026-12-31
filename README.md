# Regional Cloud Carbon Intensity

A WIP web page that shows every public AWS, Google Cloud and Azure
region on a map, colored by the carbon intensity of its local electricity
grid, with a ranked list of the cleanest regions.

**Status:** the page itself (`site/`) is built and tested against **synthetic
sample data**. The region dataset, data providers and scheduled refresh are
still to do. A manual GitHub Pages deployment is ready but waits for real data,
so there is no live URL yet. See [docs/DEPLOY.md](docs/DEPLOY.md).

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

## Tests

```sh
npm test                                             # logic
pip install pytest playwright && playwright install chromium
npm run test:browser                                 # browser, desktop and 380px
```

Both run in CI (`.github/workflows/site.yml`).

## Layout

```
site/        static page: index.html, css/, js/ (ES modules, no build step), vendor/
data/sample/ synthetic latest.json used by tests
scripts/     serve_site.mjs (npm start), make_sample_latest.py (regenerates the sample),
             build_site.mjs (npm run build)
docs/        LATEST_JSON.md, DEPLOY.md, METHODOLOGY.md, DATA_SOURCES.md
tests/site/  unit and browser tests
```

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
