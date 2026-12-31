"""Live carbon intensity, worked out from public generation-by-fuel data.

Standard library only, so ``npm run live`` needs Python but no packages.
Each source module has SOURCE (credit and licence), ZONES (Electricity Maps
zone → the source's own name for it) and fetch(now).
"""

from . import aemo, eia, energy_charts, gb, hydroquebec, ieso, ons, taipower

SOURCES = {
    "energy_charts": energy_charts,
    "gb": gb,
    "eia": eia,
    "ieso": ieso,
    "hydroquebec": hydroquebec,
    "aemo": aemo,
    "taipower": taipower,
    "ons": ons,
}
