import json
from datetime import datetime, timedelta
from types import SimpleNamespace

import pytest

from rcci.live import (
    SOURCES,
    aemo,
    eia,
    energy_charts,
    gb,
    hydroquebec,
    ieso,
    ons,
    taipower,
)
from rcci.live import mix as m
from rcci.live.clock import UTC
from rcci.live.http import SourceError
from rcci.live.snapshot import build_live_snapshot, collect, refresh
from rcci.regions import load_regions

NOW = datetime(2026, 7, 10, 12, tzinfo=UTC)
FLAT = {**dict.fromkeys(m.FUELS, 0.0), "coal": 1000.0, "wind": 10.0}


def at(hours_ago, **mix):
    return m.Reading(NOW - timedelta(hours=hours_ago), mix)


# --- the calculation ------------------------------------------------------------


def test_intensity_is_weighted_and_ignores_negative_output():
    assert m.intensity({"coal": 1, "wind": 3}, FLAT) == 257.5
    assert m.intensity({"coal": 1, "solar": -5}, FLAT) == 1000
    assert m.intensity({"solar": -5}, FLAT) is None
    assert m.shares({"wind": 3, "coal": 1, "solar": -1}) == {"wind": 75, "coal": 25}


def test_an_hour_still_missing_a_big_fuel_is_not_used():
    readings = [at(3, coal=50, wind=50), at(2, coal=50, wind=50), at(1, wind=50)]
    assert m.latest_complete(readings) == readings[1]
    # A trace fuel doesn't hold the reading back.
    readings = [at(2, coal=100, oil=0.1), at(1, coal=100)]
    assert m.latest_complete(readings) == readings[1]
    # Known from an earlier refresh, though today's data never mentions it.
    assert m.latest_complete([at(1, wind=50)], {"coal"}) is None


def test_usual_needs_five_days_and_leaves_out_the_latest_hour():
    hours = {m.hour_of(NOW - timedelta(hours=h)): 100.0 for h in range(1, 121)}
    hours[m.hour_of(NOW)] = 9999.0
    assert m.usual(hours, NOW) == 100
    hours.pop(m.hour_of(NOW - timedelta(hours=5)))
    assert m.usual(hours, NOW) is None


@pytest.mark.parametrize(
    "value,word",
    [(84, "cleaner"), (86, "similar"), (114, "similar"), (116, "dirtier")],
)
def test_compared_with_usual(value, word):
    assert m.compared_with_usual(value, 100) == word
    assert m.compared_with_usual(value, None) is None


def test_committed_factors_cover_every_live_country():
    table = m.load_factors()
    world = table[m.WORLD]
    assert world["coal"] > world["gas"] > world["biomass"] > world["solar"]
    countries = {
        r["ember_country"]
        for r in load_regions()
        if any(r["electricitymaps_zone"] in s.ZONES for s in SOURCES.values())
    }
    assert countries <= table.keys()
    assert m.factors_for("nowhere", table) == world


# --- each source's format (made-up numbers in the real layout) ----------------------


def test_energy_charts_waits_for_every_part_of_a_fuel():
    raw = {
        "unix_seconds": [1000, 1900],
        "production_types": [
            {"name": "Fossil hard coal", "data": [10, 20]},
            {"name": "Fossil brown coal / lignite", "data": [30, None]},
            {"name": "Wind onshore", "data": [60, 60]},
            {"name": "Hydro pumped storage", "data": [500, 500]},
            {"name": "Load", "data": [100, 100]},
        ],
    }
    first, second = energy_charts.parse(json.dumps(raw).encode())
    assert first.mix == {"coal": 40, "wind": 60}
    assert second.mix == {"wind": 60}


def test_gb_leaves_out_imports():
    period = {
        "from": "2026-07-10T11:00Z",
        "generationmix": [
            {"fuel": "gas", "perc": 40},
            {"fuel": "imports", "perc": 20},
            {"fuel": "wind", "perc": 40},
        ],
    }
    (reading,) = gb.parse(json.dumps({"data": [period]}).encode())
    assert reading == m.Reading(
        datetime(2026, 7, 10, 11, tzinfo=UTC), {"gas": 40, "wind": 40}
    )


def eia_csv(*rows):
    fuels = ("Coal", "Natural Gas", "Nuclear", "Battery Storage")
    header = ["Balancing Authority", "UTC Time at End of Hour"]
    header += [eia.PREFIX + f for f in fuels]
    return "\n".join(",".join(f'"{c}"' for c in row) for row in (header, *rows))


def test_eia_reads_our_authorities_and_treats_blanks_as_missing():
    text = eia_csv(
        ("PJM", "07/10/2026 1:00:00 AM", "1,000", "5", "", "77"),
        ("PJM", "07/10/2026 2:00:00 AM", "", "", "", ""),
        ("ZZZZ", "07/10/2026 1:00:00 AM", "1", "1", "1", "1"),
    )
    out = eia.parse(text, NOW - eia.KEEP)
    hour = datetime(2026, 7, 10, 0, tzinfo=UTC)
    assert out == {"US-MIDA-PJM": [m.Reading(hour, {"coal": 1000, "gas": 5})]}
    with pytest.raises(SourceError, match="columns changed"):
        eia.parse(text.replace("from Coal", "from Goal"), NOW - eia.KEEP)


def test_eia_also_reads_the_previous_file_early_in_a_half_year():
    def files(*date):
        return eia.half_years(datetime(*date, tzinfo=UTC))

    assert files(2027, 1, 3) == [(2027, "Jan_Jun"), (2026, "Jul_Dec")]
    assert files(2026, 7, 2) == [(2026, "Jul_Dec"), (2026, "Jan_Jun")]
    assert files(2026, 9, 1) == [(2026, "Jul_Dec")]


def test_eia_uses_the_old_file_while_the_new_half_years_is_a_web_page(monkeypatch):
    csv_file = eia_csv(("PJM", "12/31/2026 1:00:00 AM", "1,000", "5", "", ""))

    def get(url, timeout):
        page = "\n<!doctype html><html></html>"
        return (csv_file if "2026_Jul_Dec" in url else page).encode()

    monkeypatch.setattr(eia, "get", get)
    out = eia.fetch(datetime(2027, 1, 1, 5, tzinfo=UTC))
    assert out["US-MIDA-PJM"][0].mix == {"coal": 1000, "gas": 5}
    with pytest.raises(SourceError, match="no 2027 Jul_Dec file"):
        eia.fetch(datetime(2027, 9, 1, tzinfo=UTC))


def test_aemo_adds_rooftop_solar_and_skips_batteries_and_pumps():
    units = aemo.parse_units(
        "D,CO2EII,PUBLISHING,1,Coal Co,C1,C1,NSW1,0.9,Black coal,X\n"
        "D,CO2EII,PUBLISHING,1,Batt,B1,B1,NSW1,0,Battery Storage,X\n"
        "D,CO2EII,PUBLISHING,1,Wind,W1,W1,VIC1,0,Wind,X\n"
    )
    scada = "".join(
        f'D,DISPATCH,UNIT_SCADA,1,"2026/07/10 21:45:00",{u},{mw},x\n'
        for u, mw in (
            ("C1", 70),
            ("B1", 500),
            ("SNOWYP", 585),
            ("W1", 40),
            ("ODD", 1),
        )
    )
    roof = (
        'D,ROOFTOP,ACTUAL,2,"2026/07/10 22:00:00",NSW1,30,1,M,x\n'
        'D,ROOFTOP,ACTUAL,2,"2026/07/10 22:00:00",VIC1,0,1,M,x\n'
    )
    out = aemo.parse(units, scada, roof)
    assert out["AU-NSW"][0].mix == {"solar": 30, "coal": 70}
    assert out["AU-NSW"][0].time == datetime(2026, 7, 10, 11, 45, tzinfo=UTC)
    assert out["AU-VIC"][0].mix == {"solar": 0, "wind": 40}
    with pytest.raises(SourceError, match="no known fuel"):
        aemo.parse(units, scada.replace("ODD,1", "ODD,99"), roof)


def test_ieso_sums_generators_by_fuel_in_eastern_standard_time():
    def generator(fuel, *output):
        hours = "".join(
            f"<Output><Hour>{h}</Hour><EnergyMW>{mw}</EnergyMW></Output>"
            for h, mw in enumerate(output, 1)
        )
        return (
            f"<Generator><FuelType>{fuel}</FuelType><Outputs>{hours}</Outputs>"
            "<Capabilities><Capability><Hour>1</Hour><EnergyMW>999</EnergyMW>"
            "</Capability></Capabilities></Generator>"
        )

    raw = (
        '<IMODocument xmlns="http://www.theIMO.com/schema"><Date>2026-07-10</Date>'
        + generator("GAS", 10, 20)
        + generator("GAS", 5, 5)
        + generator("OTHER", 50, 50)
        + "</IMODocument>"
    )
    first, second = ieso.parse(raw.encode())
    assert first == m.Reading(datetime(2026, 7, 10, 5, tzinfo=UTC), {"gas": 15})
    assert second.mix == {"gas": 25}


def test_hydroquebec_skips_hours_to_come_and_late_thermal():
    values = {"total": 100, "hydraulique": 90, "eolien": 10}
    details = [
        {"date": "2026-07-10T00:30:00", "valeurs": values},
        {"date": "2026-07-10T01:30:00", "valeurs": {"total": 0}},
    ]
    (reading,) = hydroquebec.parse(json.dumps({"details": details}).encode())
    assert reading.mix == {"hydro": 90, "wind": 10}
    assert reading.time == datetime(2026, 7, 10, 4, 30, tzinfo=UTC)


def test_taipower_uses_subtotals_and_skips_storage():
    def total(kind, value):
        return {"機組類型": kind, "機組名稱": "小計", "淨發電量(MW)": value}

    data = {
        "DateTime": "2026-07-10T20:00:00",
        "aaData": [
            {"機組類型": "燃煤", "機組名稱": "x#1", "淨發電量(MW)": "9"},
            total("燃煤", "1,000.0(50%)"),
            total("民營電廠-燃煤", "200.0(5%)"),
            total("燃氣", "800.0(40%)"),
            total("儲能", "70.0(1%)"),
            total("儲能負載(Energy Storage System Load)</b>", "60"),
        ],
    }
    (reading,) = taipower.parse(json.dumps(data).encode("utf-8-sig"))
    assert reading.mix == {"coal": 1200, "gas": 800}
    assert reading.time == NOW


def test_ons_skips_the_line_a_partial_download_cuts_off():
    row = "2026-07-10 00:00:00;{};X;SP;X;T;TÉRMICA;{};X;X;X;{}"
    text = "\n".join(
        [
            "RMICA;Gás;X;X;X;5",
            row.format("SE", "Gás", "10.5"),
            row.format("SE", "Hidráulica", "20"),
            row.format("NE", "Gás", "99"),
        ]
    )
    (reading,) = ons.parse(text)
    assert reading.mix == {"gas": 10.5, "hydro": 20}
    assert reading.time == datetime(2026, 7, 10, 3, tzinfo=UTC)


# --- putting it on the map ----------------------------------------------------------


def yearly(value):
    return {
        "value": value,
        "signal_type": "static_annual",
        "source": "ember",
        "period": "2025",
        "fallback": False,
        "fallback_reason": None,
    }


ANNUAL = {
    "schema_version": 1,
    "unit": "gCO2eq/kWh",
    "sources": {"ember": {"name": "Ember"}},
    "regions": [
        {"id": z, "zones": {"electricitymaps": z}, "intensity": yearly(50)}
        for z in ("A", "B", "C")
    ],
}
FACTORS = {m.WORLD: FLAT}


def source(fetch, **attributes):
    return SimpleNamespace(
        SOURCE={"name": "Src"}, ZONES={"A": "a"}, fetch=fetch, **attributes
    )


def run(sources, now=NOW, saved=None):
    log = []
    saved = saved or {}
    readings = collect(sources, now, saved, log.append)
    state = refresh(ANNUAL, sources, readings, FACTORS, saved, now)
    snapshot = build_live_snapshot(ANNUAL, sources, state, now)
    return snapshot, state, log


def broken(now):
    raise SourceError("down")


def test_live_replaces_annual_and_one_broken_source_does_not_stop_others():
    bad = SimpleNamespace(SOURCE={"name": "Bad"}, ZONES={"B": "b"}, fetch=broken)
    good = source(lambda now: {"A": [at(1, coal=1, wind=1)]})
    snapshot, _, log = run({"good": good, "bad": bad})
    a, b, c = snapshot["regions"]
    assert a["intensity"]["value"] == 505
    assert a["intensity"]["mix"] == {"coal": 50, "wind": 50}
    assert a["annual"]["value"] == 50
    assert b["intensity"]["fallback"] and "Bad" in b["intensity"]["fallback_reason"]
    assert "covers this grid" in c["intensity"]["fallback_reason"]
    assert snapshot["notice"].startswith("1 of 3")
    assert set(snapshot["sources"]) == {"good", "ember"}
    assert any("down" in line for line in log)


def test_saved_reading_stands_in_for_a_day_then_annual_returns():
    _, state, _ = run({"s": source(lambda now: {"A": [at(1, coal=1)]})})
    down = {"s": source(broken)}
    later = run(down, NOW + timedelta(hours=20), state)[0]["regions"][0]["intensity"]
    assert (later["value"], later["signal_type"]) == (1000, "average")
    after = run(down, NOW + timedelta(hours=25), state)[0]["regions"][0]["intensity"]
    assert after["signal_type"] == "static_annual"


def test_late_data_counts_as_live_while_its_source_answers():
    late = {"s": source(lambda now: {"A": [at(50, coal=1)]})}
    assert run(late)[0]["regions"][0]["intensity"]["value"] == 1000
    ancient = {"s": source(lambda now: {"A": [at(80, coal=1)]})}
    assert run(ancient)[0]["regions"][0]["intensity"]["value"] == 50


def test_daily_sources_are_not_downloaded_every_hour():
    calls = []

    def fetch(now):
        calls.append(now)
        return {"A": [at(30, coal=1)]}

    daily = {"s": source(fetch, DAILY=True)}
    _, state, _ = run(daily)
    snapshot, state, _ = run(daily, NOW + timedelta(hours=1), state)
    assert len(calls) == 1
    assert snapshot["regions"][0]["intensity"]["value"] == 1000
    run(daily, NOW + timedelta(hours=6), state)
    assert len(calls) == 2


def test_history_builds_up_across_refreshes():
    state = {}
    for hour in range(130):
        now = NOW + timedelta(hours=hour)
        reading = m.Reading(now, {"coal": 1.0, "wind": 1.0})
        one = {"s": source(lambda _, r=reading: {"A": [r]})}
        snapshot, state, _ = run(one, now, state)
    intensity = snapshot["regions"][0]["intensity"]
    assert (intensity["usual"], intensity["compared_with_usual"]) == (505, "similar")


def test_no_zone_has_two_sources():
    zones = [z for s in SOURCES.values() for z in s.ZONES]
    assert len(zones) == len(set(zones))
    assert set(zones) <= {r["electricitymaps_zone"] for r in load_regions()}
