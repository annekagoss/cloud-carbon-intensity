# Vendored files

Committed so the site has no build step and doesn't depend on a CDN.

## `maplibre-gl/` — MapLibre GL JS 6.11.2

From the npm package `maplibre-gl@6.11.2` (`dist/`): `maplibre-gl.mjs`,
`maplibre-gl-shared.mjs`, `maplibre-gl-worker.mjs`, `maplibre-gl.css`, plus
`LICENSE.txt` (BSD-3-Clause). Source maps are left out to save space.

To update, replace these files from the new version's `dist/` folder:

```sh
npm pack maplibre-gl@<version> && tar xzf maplibre-gl-<version>.tgz
cp package/dist/maplibre-gl{,-shared,-worker}.mjs package/dist/maplibre-gl.css package/LICENSE.txt site/vendor/maplibre-gl/
```

## `natural-earth/world-110m.geojson` — fallback basemap

Natural Earth 1:110m land and country borders (public domain), from
`world-atlas@2.0.2` (`countries-110m.json`, ISC). Converted with
`topojson-client@3.1.0`:

- `land` → one MultiPolygon feature with `kind: "land"`
- borders → `topojson.mesh(topo, topo.objects.countries, (a, b) => a !== b)`,
  one MultiLineString with `kind: "border"`
- coordinates rounded to 0.01°
- rings that cross the 180° meridian unwrapped, with copies shifted by
  ±360° so both sides draw, and border lines split where they cross it.
  Without this, the polygons draw a band across the whole map.

It is only loaded when the OpenFreeMap basemap can't be reached.
