import io
import json
from datetime import UTC, datetime
from pathlib import Path

import openpyxl
import pytest

from rcci.providers import EgridProvider, EmberProvider, ProviderError
from rcci.regions import load_regions
from rcci.snapshot import build_snapshot, missing

ROOT = Path(__file__).resolve().parent.parent
NOW = datetime(2026, 12, 31, 12, tzinfo=UTC)


def region(**changes):
    return {
        "provider": "aws",
        "region": "r-1",
        "display_name": "R",
        "city": "C",
        "country": "Sweden",
        "continent": "Europe",
        "lat": 1.0,
        "lon": 2.0,
        "electricitymaps_zone": "SE",
        "ember_country": "SWE",
        "confidence": "high",
        **changes,
    }


# Round, made-up numbers: these test the plumbing, not the data.
@pytest.fixture
def egrid(tmp_path):
    p = tmp_path / "egrid.csv"
    p.write_text("egrid_subregion,year,co2e_lb_per_mwh\nCAMX,2001,1000\n")
    return EgridProvider(p)


@pytest.fixture
def ember(tmp_path):
    p = tmp_path / "ember.csv"
    p.write_text("ember_country,year,gco2e_per_kwh\nSWE,2002,40.04\nUSA,2002,400\n")
    return EmberProvider(p)


def test_us_uses_egrid_converted_from_pounds(egrid, ember):
    us = region(country="United States", ember_country="USA", egrid_subregion="CAMX")
    snap = build_snapshot([us], egrid, ember, NOW)
    i = snap["regions"][0]["intensity"]
    assert i["value"] == 453.6
    assert (i["source"], i["zone"], i["period"]) == ("egrid", "CAMX", "2001")
    assert i["signal_type"] == "static_annual"
    assert list(snap["sources"]) == ["egrid"]


def test_other_countries_use_ember(egrid, ember):
    i = build_snapshot([region()], egrid, ember, NOW)["regions"][0]["intensity"]
    assert (i["value"], i["source"], i["zone"]) == (40.0, "ember", "SWE")
    assert i["datetime"] == "2002-01-01T00:00:00Z"


@pytest.mark.parametrize(
    "changes",
    [
        {"country": "United States", "ember_country": "USA"},  # no subregion
        {"ember_country": "XXX"},
        {"ember_country": None},
    ],
)
def test_no_value_is_missing_not_substituted(egrid, ember, changes):
    snap = build_snapshot([region(**changes)], egrid, ember, NOW)
    assert snap["regions"][0]["intensity"] is None
    assert missing(snap) == ["aws:r-1"]
    assert snap["sources"] == {}


@pytest.mark.parametrize(
    "text, message",
    [
        ("country,year,value\nSWE,2002,1\n", "expected columns"),
        ("ember_country,year,gco2e_per_kwh\n", "no rows"),
        ("ember_country,year,gco2e_per_kwh\nSWE,2002,\n", "not a number"),
        ("ember_country,year,gco2e_per_kwh\nSWE,2002,nan\n", "out of range"),
        ("ember_country,year,gco2e_per_kwh\nSWE,2002,-1\n", "out of range"),
        ("ember_country,year,gco2e_per_kwh\nSWE,2002,1\nSWE,2003,2\n", "duplicate"),
    ],
)
def test_malformed_extracts_fail_loudly(tmp_path, text, message):
    p = tmp_path / "ember.csv"
    p.write_text(text)
    with pytest.raises(ProviderError, match=message):
        EmberProvider(p)


def test_missing_extract_says_what_to_run(tmp_path):
    with pytest.raises(ProviderError, match="update_annual_factors"):
        EmberProvider(tmp_path / "nope.csv")


def load_updater():
    from importlib.util import module_from_spec, spec_from_file_location

    path = ROOT / "scripts" / "update_annual_factors.py"
    spec = spec_from_file_location("update_annual_factors", path)
    module = module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


EMBER_HEAD = "Area,ISO 3 code,Year,Electricity source,Emissions intensity (gCO2e/kWh)\n"


def test_ember_extract_takes_latest_year_with_a_value():
    raw = EMBER_HEAD + (
        "Sweden,SWE,2002,Total generation,12.345\n"
        "Sweden,SWE,2001,Total generation,99\n"
        "Sweden,SWE,2003,Total generation,\n"
        "Sweden,SWE,2002,Coal,900\n"
        "World,,2002,Total generation,500\n"
    )
    assert load_updater().extract_ember(raw.encode()) == [("SWE", 2002, "12.345")]


def test_ember_extract_rejects_duplicates_and_empty():
    updater = load_updater()
    row = "Sweden,SWE,2002,Total generation,1\n"
    with pytest.raises(ProviderError, match="two 2002 rows"):
        updater.extract_ember((EMBER_HEAD + row * 2).encode())
    with pytest.raises(ProviderError, match="format changed"):
        updater.extract_ember(EMBER_HEAD.encode())


def test_ember_fuel_factors_skip_traces_and_average_what_is_burned():
    head = (
        "Area,ISO 3 code,Year,Electricity source,Generation (TWh),"
        "Emissions (MtCO2e),Emissions intensity (gCO2e/kWh)\n"
    )
    raw = head + (
        "Sweden,SWE,2001,Gas,9,9,999\n"
        "Sweden,SWE,2002,Gas,3,1.5,500\n"
        "Sweden,SWE,2002,Bioenergy,1,0.2,200\n"
        "Sweden,SWE,2002,Coal,0.1,0.1,1000\n"
        "Sweden,SWE,2002,Total generation,4,1.7,425\n"
        "World,,2002,Wind,5,0.05,10\n"
    )
    assert load_updater().extract_ember_fuels(raw.encode()) == [
        ("SWE", "biomass", 2002, "200"),
        ("SWE", "gas", 2002, "500"),
        ("SWE", "other", 2002, 439.024),
        ("WORLD", "wind", 2002, "10"),
    ]


def egrid_book(name):
    book = openpyxl.Workbook()
    sheet = book.active
    sheet.title = "SRL01"
    sheet.append(["Data Year", "acronym", name])
    sheet.append(["YEAR", "SUBRGN", "SRC2ERTA"])
    sheet.append([2001, "CAMX", 1000.5])
    out = io.BytesIO()
    book.save(out)
    return out.getvalue()


def test_egrid_extract_checks_the_column_it_reads():
    updater = load_updater()
    good = "eGRID subregion annual CO2 equivalent total output emission rate (lb/MWh)"
    assert updater.extract_egrid(egrid_book(good)) == [("CAMX", 2001, 1000.5)]
    with pytest.raises(ProviderError, match="SRC2ERTA is now"):
        updater.extract_egrid(egrid_book(good.replace("lb", "kg")))


def test_committed_snapshot_covers_every_region_but_one():
    snap = json.loads((ROOT / "data" / "latest.json").read_text(encoding="utf-8"))
    assert [r["id"] for r in snap["regions"]] == [
        f"{r['provider']}:{r['region']}" for r in load_regions()
    ]
    assert missing(snap) == ["gcp:us-west4"]
    assert snap["is_sample"] is False
    assert snap["signal_type"] == "static_annual"
    assert set(snap["sources"]) == {"egrid", "ember"}
