# `latest.json` format

`latest.json` is the only thing the site reads. `scripts/build_latest.py`
writes it and the page (`site/`) renders it. The page never calls a carbon
API itself, so no API key ever reaches the browser.

The page loads it from `data/latest.json` relative to `index.html`. When
deployed, the site root therefore needs to look like this:

```
index.html
css/ js/ vendor/
data/latest.json
```

A complete example is in [`data/sample/latest.json`](../data/sample/latest.json),
made by `scripts/make_sample_latest.py`. Its values are synthetic. The real
file, [`data/latest.json`](../data/latest.json), is written by
`scripts/build_latest.py` from annual averages. `scripts/build_live.py` lays
live readings over it and writes `data/live/latest.json`, which isn't committed.

## Top level

| Field | Type | Required | Meaning |
|---|---|---|---|
| `schema_version` | integer | yes | `1`. The page refuses files with a version it doesn't know. |
| `generated_at` | ISO 8601 UTC string | yes | When the refresh that wrote this file finished. Shown as "Updated …". |
| `signal_type` | `"average"` \| `"marginal"` \| `"static_annual"` | yes | The signal this snapshot shows. The whole map uses one signal type. |
| `unit` | string | no | Defaults to `"gCO2eq/kWh"`. |
| `stale_after_minutes` | number | no | If `generated_at` is older than this, the page shows a "data is out of date" warning. Annual snapshots use 576000 (400 days). A live reading that was already older than this at `generated_at` is marked stale. Defaults to `180`. |
| `is_sample` | boolean | no | `true` for synthetic data. The page shows a "sample data" banner. |
| `notice` | string \| null | no | A caveat about the whole snapshot, shown above the map. |
| `sources` | object | yes | Source id → source description (below). |
| `regions` | array | yes | One entry per cloud region (below). |

### Source

```json
"electricitymaps": {
  "name": "Electricity Maps",
  "url": "https://www.electricitymaps.com/",
  "attribution": "Carbon intensity data: Electricity Maps",
  "license": "…",
  "license_url": "https://…"
}
```

`name` is required. The rest are optional. `expected_lag_minutes` is for sources
that always publish late: a reading older than `stale_after_minutes` but within it
says how old it is instead of being marked stale. The footer credits every source
that at least one region uses, with its `attribution` text and links.

## Region

| Field | Type | Required | Meaning |
|---|---|---|---|
| `id` | string | no | Unique id. Defaults to `"<provider>:<region>"`. |
| `provider` | string | yes | `aws`, `gcp`, or `azure`. Other values are shown as-is. |
| `region` | string | yes | Provider's region code, e.g. `us-east-1`. |
| `display_name` | string | no | Provider's name for it, e.g. `US East (N. Virginia)`. |
| `city` | string | no | Approximate location, e.g. `Ashburn, VA`. |
| `country` | string | no | Country name. |
| `continent` | string | yes | Used by the continent filter. |
| `lat`, `lon` | number | yes | Approximate coordinates (WGS 84). |
| `zones` | object | no | Zone codes per data provider, e.g. `{"electricitymaps": "US-MIDA-PJM", "ember": "USA"}`. |
| `confidence` | `"high"` \| `"low"` | no | Confidence in the location and zone mapping. `low` is flagged on the page. |
| `note` | string \| null | no | Why confidence is low, or anything else worth knowing. Shown in the details. |
| `annual` | object \| null | no | `value`, `source` and `period` of the annual average, shown next to a live value. |
| `intensity` | object \| null | yes | The reading, or `null` when no data is available. |

Entries that are missing a required field, or have coordinates out of range,
are skipped and logged to the browser console. The rest of the page still
renders.

### Intensity

| Field | Type | Required | Meaning |
|---|---|---|---|
| `value` | number | yes | Carbon intensity in `unit`. |
| `signal_type` | `"average"` \| `"marginal"` \| `"static_annual"` | yes | Must equal the top-level `signal_type`, unless this is a static fallback. |
| `source` | string | yes | Key into `sources`. |
| `zone` | string | no | The zone code this value is for. |
| `datetime` | ISO 8601 UTC string | yes | When the value applies. For annual factors, the start of the year. |
| `period` | string \| null | no | For annual factors, the data year, e.g. `"2024"`. |
| `is_estimate` | boolean | no | `true` if the source labels the value as estimated. Annual factors count as estimates. |
| `estimation_method` | string \| null | no | The source's description of how it was estimated. |
| `fallback` | boolean | no | `true` if this region uses a lower-priority provider than the rest of the snapshot. |
| `fallback_reason` | string \| null | no | Why, e.g. "No free public live source covers this grid." |
| `mix` | object | no | Percent of generation by fuel, e.g. `{"hydro": 86.3, "gas": 6.8}`. Keys: `coal`, `gas`, `oil`, `biomass`, `solar`, `wind`, `hydro`, `nuclear`, `geothermal`, `other`. |
| `usual` | number \| null | no | Average intensity over the 7 days before `datetime`. |
| `compared_with_usual` | `"cleaner"` \| `"similar"` \| `"dirtier"` \| null | no | Whether `value` is more than 15% from `usual`. Shown as a badge if the reading is at most 6 hours old. |

## How the page treats each case

| Case | Map marker | Ranked list |
|---|---|---|
| `intensity.signal_type` equals the snapshot's | filled circle in its color class | ranked |
| `static_annual` fallback in a live snapshot | hollow ring in its color class | ranked, with an "annual average" badge |
| Live reading older than `stale_after_minutes`, within its source's `expected_lag_minutes` | filled, color as normal | ranked, with a "Data from … ago" badge |
| Live reading older than both | filled, color as normal | ranked, with a "Stale" badge |
| `intensity` is `null` | small gray circle | listed after the ranked regions, without a rank |
| Any other signal type (for example `marginal` in an `average` snapshot) | small gray circle | listed after the ranked regions, as "not comparable" |

The page never colors two different signal types on the same scale. The
only exception is the static annual fallback, which is always drawn as a
hollow ring and labeled as an estimate.
