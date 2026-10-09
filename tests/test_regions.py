import copy
import os
from pathlib import Path

import pytest

from rcci.regions import load_regions, load_zone_bboxes, validate

REGIONS = load_regions()


def good():
    return {
        "provider": "aws",
        "region": "eu-north-1",
        "display_name": "Europe (Stockholm)",
        "city": "Stockholm",
        "country": "Sweden",
        "continent": "Europe",
        "lat": 59.33,
        "lon": 18.07,
        "electricitymaps_zone": "SE-SE3",
        "watttime_region": None,
        "ember_country": "SWE",
        "confidence": "high",
        "sources": ["https://example.org/regions"],
    }


def errors_for(**changes):
    r = good()
    for k, v in changes.items():
        if v is ...:
            r.pop(k)
        else:
            r[k] = v
    return validate([r]).errors


def test_committed_dataset_is_valid():
    report = validate(REGIONS)
    assert report.errors == []


def test_covers_all_three_providers():
    counts = {
        p: sum(r["provider"] == p for r in REGIONS) for p in ("aws", "gcp", "azure")
    }
    assert counts == {"aws": 34, "gcp": 43, "azure": 57}


def test_every_low_confidence_entry_explains_itself():
    for r in REGIONS:
        if r["confidence"] == "low":
            assert r.get("note"), r["region"]


def test_good_entry_passes():
    assert validate([good()]).errors == []


@pytest.mark.parametrize(
    "changes, message",
    [
        ({"provider": "ibm"}, "provider"),
        ({"region": "US East 1"}, "malformed"),
        ({"continent": "Antarctica"}, "continent"),
        ({"lat": 123.0}, "lat out of range"),
        ({"lon": -200}, "lon out of range"),
        ({"lat": 0, "lon": 0}, "0,0"),
        ({"lat": "59.3"}, "wrong type"),
        ({"city": ...}, "missing city"),
        ({"sources": []}, "sources is empty"),
        ({"sources": ["http://insecure.example"]}, "https"),
        ({"ember_country": "SE"}, "alpha-3"),
        ({"confidence": "low"}, "needs a note"),
        ({"egrid_subregion": "SRVC"}, "non-US"),
        ({"electricitymaps_zone": None, "ember_country": None}, "no grid zone"),
        ({"colour": "green"}, "unknown field"),
    ],
)
def test_bad_entries_are_caught(changes, message):
    errs = errors_for(**changes)
    assert any(message in e for e in errs), errs


def test_duplicates_are_caught():
    report = validate([good(), copy.deepcopy(good())])
    assert any("duplicate" in e for e in report.errors)


def test_us_region_without_egrid_is_a_warning():
    r = good() | {"country": "United States", "continent": "North America"}
    report = validate([r])
    assert report.errors == []
    assert any("eGRID" in w for w in report.warnings)


def test_zone_checks_with_bounding_boxes():
    bboxes = {"SE-SE3": ((11.1, 56.9), (19.4, 62.3))}
    assert validate([good()], bboxes).errors == []
    outside = good() | {"lat": 65.0}
    assert any("outside zone" in e for e in validate([outside], bboxes).errors)
    unknown = good() | {"electricitymaps_zone": "XX-NOPE"}
    assert any(
        "unknown Electricity Maps zone" in e for e in validate([unknown], bboxes).errors
    )


EM_CONFIG = os.environ.get("ELECTRICITYMAPS_CONFIG")


@pytest.mark.skipif(
    not EM_CONFIG,
    reason="set ELECTRICITYMAPS_CONFIG to an electricitymaps-contrib config/zones dir",
)
def test_zones_exist_and_contain_their_regions():
    report = validate(REGIONS, load_zone_bboxes(Path(EM_CONFIG)))
    assert report.errors == []
