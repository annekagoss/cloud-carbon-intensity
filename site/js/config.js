// Site-wide settings. Nothing here is secret: the page only reads a static
// JSON file and never talks to a carbon API.

export const DATA_URL = "data/latest.json";

export const REPO_URL = "https://github.com/annekagoss/cloud-carbon-intensity";
export const DOCS = {
  methodology: `${REPO_URL}/blob/main/docs/METHODOLOGY.md`,
  dataSources: `${REPO_URL}/blob/main/docs/DATA_SOURCES.md`,
};

export const SUPPORTED_SCHEMA_VERSIONS = [1];
export const DEFAULT_UNIT = "gCO2eq/kWh";
export const DEFAULT_STALE_AFTER_MINUTES = 180;

// Display order and names. Unknown providers in the data are shown by id,
// after these.
export const PROVIDERS = [
  { id: "aws", name: "AWS" },
  { id: "gcp", name: "Google Cloud" },
  { id: "azure", name: "Azure" },
];

// A reading up to this old can still be called cleaner or dirtier "than usual".
export const CURRENT_WITHIN_MINUTES = 360;

export const FUEL_LABELS = {
  coal: "Coal",
  gas: "Gas",
  oil: "Oil",
  other: "Other or unknown",
  biomass: "Biomass",
  solar: "Solar",
  geothermal: "Geothermal",
  hydro: "Hydro",
  nuclear: "Nuclear",
  wind: "Wind",
};

export const SIGNAL_LABELS = {
  average: "Grid average",
  marginal: "Marginal",
  static_annual: "Annual average",
};

// Basemap. OpenFreeMap's public instance needs no key or sign-up and has no
// stated request limits; MapLibre shows the required attribution
// ("OpenFreeMap © OpenMapTiles Data from OpenStreetMap") automatically.
// https://openfreemap.org/ and https://github.com/hyperknot/openfreemap-styles
// If the style can't be loaded, the map falls back to a bundled Natural Earth
// outline (public domain) so the markers still have context.
export const BASEMAP_STYLES = {
  light: "https://tiles.openfreemap.org/styles/positron",
  dark: "https://tiles.openfreemap.org/styles/dark",
};
export const FALLBACK_BASEMAP_URL = "vendor/natural-earth/world-110m.geojson";
export const BASEMAP_TIMEOUT_MS = 8000;

// The list shows this many rows at first on narrow screens.
export const NARROW_LIST_LIMIT = 10;
export const NARROW_QUERY = "(max-width: 959px)";
// Below this width a map popup doesn't fit; details go in a panel under the map.
export const SHEET_QUERY = "(max-width: 639px)";
