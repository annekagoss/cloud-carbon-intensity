# Methodology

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

## Live values

Free live sources publish how much electricity each fuel is generating, not a
comparable carbon intensity. So every live value is worked out the same way:

1. Take the source's latest hour (or shorter period) in which every fuel that
   makes up more than 1% of the last day's generation has been reported. Some
   operators report gas or coal hours after wind, and an hour without them would
   look far too clean.
2. Multiply each fuel's share by its lifecycle emission factor and add them up.

The factors are Ember's, per country and fuel, for its latest year
(`data/annual/ember_fuels.csv`). For example, coal is 965 g/kWh in Germany and
950 in the US, gas is 431 and 537, and wind, hydro and nuclear are 5 to 24. This
puts live values on the same basis as Ember's annual averages. Fuels a country
hardly uses get the world average.

What to know about them:

- **Unidentified generation** ("other", waste, cogeneration) gets the average
  factor of everything that country burns. It matters most in the Netherlands,
  where about a quarter of reported generation is "other".
- **Imports aren't counted.** A region that imports coal power looks cleaner than
  it is, and Grant County in Washington (`azure:westus2`) shows only its own dams.
- **Batteries and pumped storage are left out**, because that electricity was
  counted when it was first generated.
- **Rooftop solar** is included in Australia and Brazil. In the US and Ontario it
  isn't metered.
- **Europe is national.** Milan gets the figure for all of Italy.
- Taiwan's cogeneration counts as "other". Québec's "other renewables" count as
  biomass.

A reading older than three hours says how old it is. US and Brazilian data comes
out a day late. A source that stops answering keeps its last reading for up to a
day, then its regions go back to the annual average.

### Cleaner or dirtier than usual

The badge compares a reading with the average of the same grid's previous seven
days, and appears when it's more than 15% away and at most six hours old. It needs
five days of history. For Europe, Australia, Taiwan and Québec that history has to
build up from hourly refreshes first.

## Annual averages

| Regions | Source | Data year | Published figure used |
|---|---|---|---|
| United States | EPA eGRID2023 (rev. 2), by eGRID subregion | 2023 | CO₂-equivalent total output emission rate (`SRC2ERTA`, lb/MWh) |
| Everywhere else | Ember yearly electricity data, by country | latest year with a value: mostly 2025, 2024 for Bahrain, Hong Kong and Qatar | Emissions intensity of total generation (gCO₂e/kWh) |

eGRID is converted with 1 lb = 453.59237 g, so lb/MWh × 0.45359237 =
gCO₂eq/kWh. Ember's figures are used as published. Both are rounded to one
decimal. Each region's details show its own data year and source.

A region whose source has no value is shown as "No data". Nothing is
estimated or borrowed from another source. That currently applies to one
region of 134, `gcp:us-west4` (Las Vegas), because its eGRID subregion hasn't
been confirmed. It does have live data.

### The two sources don't measure quite the same thing

- **eGRID counts emissions at the power plant** (CO₂, CH₄ and N₂O), and sets
  CO₂ from burning biomass to zero.
- **Ember aims at full lifecycle emissions**: it adds upstream methane, supply
  chains and manufacturing, so wind, solar, hydro and nuclear aren't zero, and
  it counts bioenergy at 230 g/kWh.

US regions therefore look somewhat cleaner than they would on Ember's basis.
For the whole US in 2023, eGRID gives 349.7 gCO₂eq/kWh and Ember 392.9, so
eGRID is about 11% lower. The gap differs by subregion. The page shows a
notice about this. eGRID is still used because one national figure would give
every US region the same value, while subregions range widely.

The data years differ too (2023 in the US, mostly 2025 elsewhere).

### Other limits

- Both describe electricity **generated** in the area. Neither adjusts for
  imports and exports, and neither includes losses on the way to the user.
- Outside the US every region in a country gets the **national average**. In
  countries with very different regional grids that can be far off. For
  example, Montréal and Toronto get the same figure as Calgary.
- Ember estimates the latest year from monthly data where annual statistics
  aren't out yet, and revises it later.

## Average vs. marginal emissions

- **Average** (location-based) intensity is the emissions of all generation
  on the grid divided by the electricity produced, at a point in time. It
  answers "how clean is the power here right now?"
- **Marginal** intensity is the emissions of the generator that would respond
  to one more unit of demand. It answers "what happens if I add load here?"

The two can differ a lot, so the page never colors them on the same scale.
Each snapshot (`latest.json`) has a single `signal_type`. A region whose value
has any other signal type is shown in gray as "not comparable" and isn't
ranked.

Both the live and the annual values shown are averages.

## Where there is no live data

Regions without a live reading show the **annual average** for their grid from
Ember or EPA eGRID. On the page they:

- are drawn as a **hollow ring** instead of a filled dot,
- carry an **"Annual avg"** badge in the ranked list,
- say "Annual average (year), standing in for live data" in their details.

They're still ranked, because an annual average is a reasonable estimate. But
at any given hour the real value can be much higher or lower. "Live only" hides
them.

`data/latest.json` holds annual averages only. When the page shows that file, a
banner says so, and the list is titled "Cleanest regions by annual average".

## Freshness

- `generated_at` is shown as "Updated …". If it's older than
  `stale_after_minutes` (default 180, i.e. three missed hourly refreshes), a
  warning says the data is out of date. Annual snapshots use 400 days.
- A live reading that was already older than that when the snapshot was made says
  how old it is. If it's also later than its source normally publishes, it gets a
  **"Stale"** badge instead.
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

## Why region-level accuracy is acceptable

Providers don't publish exact sites, and grids don't follow city limits, so
the grid area matters more than the precise location. A marker that is a few
dozen kilometers off usually still falls in the same country or eGRID
subregion and keeps the same value. Regions where it might not are marked
"Approx. mapping". The national averages described above are the larger source
of error outside the US.
