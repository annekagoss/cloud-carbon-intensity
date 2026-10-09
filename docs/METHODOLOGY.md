# Methodology

> **Status:** the map display rules below are implemented in `site/`. The
> sections marked *Phase 2* depend on the data providers, which aren't built
> yet. The site currently runs on synthetic sample data.

## What the map shows

Each marker is a public cloud region from AWS, Google Cloud or Azure. Its
color shows the **carbon intensity of the electricity grid** the region is
connected to, in grams of CO₂-equivalent per kilowatt-hour (gCO₂eq/kWh).

It does **not** show:

- the cloud provider's own emissions, or any renewable energy they buy
  (power purchase agreements, certificates). Those don't change the physical
  grid mix, and this project makes no claims about them.
- the data center's exact location. Providers don't publish exact sites, so
  each region is placed at the city or area it's commonly associated with.

## Average vs. marginal emissions *(Phase 2)*

- **Average** (location-based) intensity is the emissions of all generation
  on the grid divided by the electricity produced, at a point in time. It
  answers "how clean is the power here right now?"
- **Marginal** intensity is the emissions of the generator that would respond
  to one more unit of demand. It answers "what happens if I add load here?"

The two can differ a lot, so the page never colors them on the same scale.
Each snapshot (`latest.json`) has a single `signal_type`. A region whose value
has any other signal type is shown in gray as "not comparable" and isn't
ranked.

The plan is to show **average** intensity, which is what the planned live
source (Electricity Maps) provides. That's to be confirmed in Phase 2.

## When live data isn't available

If live data for a region can't be fetched, the refresh falls back to a
**static annual average** for that grid (for example from Ember or EPA
eGRID). On the page these regions:

- are drawn as a **hollow ring** instead of a filled dot,
- carry an **"Annual avg"** badge in the ranked list,
- say "Annual average (year), standing in for live data" in their details.

They're still ranked, because an annual average is a reasonable estimate. But
at any given hour the real value can be much higher or lower.

If the whole snapshot is annual averages (for example, running without any
API keys), the page says so in a banner. The list is then titled "Cleanest
regions by annual average" instead of "right now".

## Freshness

- `generated_at` is shown as "Updated …". If it's older than
  `stale_after_minutes` (default 180, i.e. three missed hourly refreshes), a
  warning says the data is out of date.
- A live reading that was already older than that threshold when the
  snapshot was made gets a **"Stale"** badge. That region's source stopped
  updating even though the refresh itself ran.
- Values the source labels as estimated get an **"Estimated"** badge.

## Colors

Seven fixed classes, the same on every refresh, so a color always means the
same range:

| Class | gCO₂eq/kWh |
|---|---|
| 1 | 0–50 |
| 2 | 50–100 |
| 3 | 100–200 |
| 4 | 200–300 |
| 5 | 300–400 |
| 6 | 400–550 |
| 7 | 550 and above |

The colors run from blue (cleanest) through purple to red (most carbon
intensive). It's one continuous scale, not a "good vs. bad" split around a
midpoint, because no particular value is a meaningful dividing line.
Lightness changes steadily from one end to the other, so the order still
reads for color-blind viewers and in grayscale. In dark mode the lightness is flipped, so the most carbon-intensive
grids always stand out most from the map. Exact values are always available
as text in the ranked list and the region details.

## Ranking

The ranked list sorts the regions in the current filter by intensity, lowest
first. Regions that show the same rounded value share a rank (1, 2, 2, 4),
because many regions sit on the same grid zone and get exactly the same
number. Regions with no comparable value are listed after the ranking.

## Overlapping regions

Many cities host more than one region (Frankfurt, Tokyo and Singapore host all
three providers). Markers that would overlap are pushed apart on screen just
enough to separate them. A thin line connects each moved marker to its true
location. Markers are never merged into clusters, so every region's color
stays visible.

## Why region-level accuracy is acceptable *(Phase 2)*

To be written alongside the region → grid-zone mapping in Phase 1 and 2.
