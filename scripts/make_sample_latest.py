#!/usr/bin/env python3
"""Generate a synthetic ``latest.json`` for developing and testing the site.

Everything this script writes is ILLUSTRATIVE. The output sets
``"is_sample": true`` and the page shows a "sample data" banner for it.

* The region list, cities and coordinates were typed from memory to give the
  map a realistic shape (co-located regions, every continent). They have NOT
  been checked against provider documentation. The verified list is Phase 1's
  job (``data/regions.yaml``), and nothing here should be copied into it
  without checking.
* Grid zone codes look like Electricity Maps zone codes but are unverified.
* Intensity values are rough, rounded figures with a synthetic daily cycle.
  They are not measurements and must never be published as real data.

The output also contains edge cases the page has to handle: regions on a
static annual fallback, an estimated value, a stale reading, a region with no
data, and low-confidence mappings.

Usage:
    python scripts/make_sample_latest.py                      # print to stdout
    python scripts/make_sample_latest.py --out data/sample/latest.json \\
        --now 2026-10-09T12:05:00Z
"""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import sys
from datetime import UTC, datetime, timedelta

SCHEMA_VERSION = 1

# provider, region, display name, city, country, continent, lat, lon,
# Electricity-Maps-style zone, Ember-style country code
# fmt: off
REGIONS: list[tuple] = [
    # --- AWS ---------------------------------------------------------------
    ("aws", "us-east-1", "US East (N. Virginia)", "Ashburn, VA", "United States", "North America", 39.04, -77.49, "US-MIDA-PJM", "USA"),
    ("aws", "us-east-2", "US East (Ohio)", "Columbus, OH", "United States", "North America", 39.96, -83.00, "US-MIDA-PJM", "USA"),
    ("aws", "us-west-1", "US West (N. California)", "San Jose, CA", "United States", "North America", 37.34, -121.89, "US-CAL-CISO", "USA"),
    ("aws", "us-west-2", "US West (Oregon)", "Boardman, OR", "United States", "North America", 45.84, -119.70, "US-NW-BPAT", "USA"),
    ("aws", "ca-central-1", "Canada (Central)", "Montréal, QC", "Canada", "North America", 45.50, -73.57, "CA-QC", "CAN"),
    ("aws", "ca-west-1", "Canada West (Calgary)", "Calgary, AB", "Canada", "North America", 51.05, -114.07, "CA-AB", "CAN"),
    ("aws", "mx-central-1", "Mexico (Central)", "Querétaro", "Mexico", "North America", 20.59, -100.39, "MX-CE", "MEX"),
    ("aws", "sa-east-1", "South America (São Paulo)", "São Paulo", "Brazil", "South America", -23.55, -46.63, "BR-CS", "BRA"),
    ("aws", "eu-west-1", "Europe (Ireland)", "Dublin", "Ireland", "Europe", 53.35, -6.26, "IE", "IRL"),
    ("aws", "eu-west-2", "Europe (London)", "London", "United Kingdom", "Europe", 51.51, -0.13, "GB", "GBR"),
    ("aws", "eu-west-3", "Europe (Paris)", "Paris", "France", "Europe", 48.86, 2.35, "FR", "FRA"),
    ("aws", "eu-central-1", "Europe (Frankfurt)", "Frankfurt", "Germany", "Europe", 50.11, 8.68, "DE", "DEU"),
    ("aws", "eu-central-2", "Europe (Zurich)", "Zurich", "Switzerland", "Europe", 47.37, 8.54, "CH", "CHE"),
    ("aws", "eu-south-1", "Europe (Milan)", "Milan", "Italy", "Europe", 45.46, 9.19, "IT-NO", "ITA"),
    ("aws", "eu-south-2", "Europe (Spain)", "Aragón", "Spain", "Europe", 41.65, -0.88, "ES", "ESP"),
    ("aws", "eu-north-1", "Europe (Stockholm)", "Stockholm", "Sweden", "Europe", 59.33, 18.07, "SE-SE3", "SWE"),
    ("aws", "il-central-1", "Israel (Tel Aviv)", "Tel Aviv", "Israel", "Asia", 32.09, 34.78, "IL", "ISR"),
    ("aws", "me-south-1", "Middle East (Bahrain)", "Manama", "Bahrain", "Asia", 26.23, 50.59, "BH", "BHR"),
    ("aws", "me-central-1", "Middle East (UAE)", "United Arab Emirates", "United Arab Emirates", "Asia", 24.45, 54.38, "AE", "ARE"),
    ("aws", "af-south-1", "Africa (Cape Town)", "Cape Town", "South Africa", "Africa", -33.92, 18.42, "ZA", "ZAF"),
    ("aws", "ap-south-1", "Asia Pacific (Mumbai)", "Mumbai", "India", "Asia", 19.08, 72.88, "IN-WE", "IND"),
    ("aws", "ap-south-2", "Asia Pacific (Hyderabad)", "Hyderabad", "India", "Asia", 17.39, 78.49, "IN-SO", "IND"),
    ("aws", "ap-east-1", "Asia Pacific (Hong Kong)", "Hong Kong", "Hong Kong", "Asia", 22.32, 114.17, "HK", "HKG"),
    ("aws", "ap-east-2", "Asia Pacific (Taipei)", "Taipei", "Taiwan", "Asia", 25.03, 121.57, "TW", "TWN"),
    ("aws", "ap-northeast-1", "Asia Pacific (Tokyo)", "Tokyo", "Japan", "Asia", 35.68, 139.69, "JP-TK", "JPN"),
    ("aws", "ap-northeast-2", "Asia Pacific (Seoul)", "Seoul", "South Korea", "Asia", 37.57, 126.98, "KR", "KOR"),
    ("aws", "ap-northeast-3", "Asia Pacific (Osaka)", "Osaka", "Japan", "Asia", 34.69, 135.50, "JP-KN", "JPN"),
    ("aws", "ap-southeast-1", "Asia Pacific (Singapore)", "Singapore", "Singapore", "Asia", 1.35, 103.82, "SG", "SGP"),
    ("aws", "ap-southeast-3", "Asia Pacific (Jakarta)", "Jakarta", "Indonesia", "Asia", -6.21, 106.85, "ID", "IDN"),
    ("aws", "ap-southeast-5", "Asia Pacific (Malaysia)", "Kuala Lumpur", "Malaysia", "Asia", 3.14, 101.69, "MY-WM", "MYS"),
    ("aws", "ap-southeast-7", "Asia Pacific (Thailand)", "Bangkok", "Thailand", "Asia", 13.76, 100.50, "TH", "THA"),
    ("aws", "ap-southeast-2", "Asia Pacific (Sydney)", "Sydney", "Australia", "Oceania", -33.87, 151.21, "AU-NSW", "AUS"),
    ("aws", "ap-southeast-4", "Asia Pacific (Melbourne)", "Melbourne", "Australia", "Oceania", -37.81, 144.96, "AU-VIC", "AUS"),
    ("aws", "ap-southeast-6", "Asia Pacific (New Zealand)", "Auckland", "New Zealand", "Oceania", -36.85, 174.76, "NZ", "NZL"),
    # --- Google Cloud ------------------------------------------------------
    ("gcp", "us-central1", "Iowa", "Council Bluffs, IA", "United States", "North America", 41.26, -95.86, "US-MIDW-MISO", "USA"),
    ("gcp", "us-east1", "South Carolina", "Moncks Corner, SC", "United States", "North America", 33.20, -80.01, "US-CAR-SC", "USA"),
    ("gcp", "us-east4", "Northern Virginia", "Ashburn, VA", "United States", "North America", 39.04, -77.49, "US-MIDA-PJM", "USA"),
    ("gcp", "us-east5", "Columbus", "Columbus, OH", "United States", "North America", 39.96, -83.00, "US-MIDA-PJM", "USA"),
    ("gcp", "us-south1", "Dallas", "Dallas, TX", "United States", "North America", 32.78, -96.80, "US-TEX-ERCO", "USA"),
    ("gcp", "us-west1", "Oregon", "The Dalles, OR", "United States", "North America", 45.59, -121.18, "US-NW-BPAT", "USA"),
    ("gcp", "us-west2", "Los Angeles", "Los Angeles, CA", "United States", "North America", 34.05, -118.24, "US-CAL-LDWP", "USA"),
    ("gcp", "us-west3", "Salt Lake City", "Salt Lake City, UT", "United States", "North America", 40.76, -111.89, "US-NW-PACE", "USA"),
    ("gcp", "us-west4", "Las Vegas", "Las Vegas, NV", "United States", "North America", 36.17, -115.14, "US-NW-NEVP", "USA"),
    ("gcp", "northamerica-northeast1", "Montréal", "Montréal, QC", "Canada", "North America", 45.50, -73.57, "CA-QC", "CAN"),
    ("gcp", "northamerica-northeast2", "Toronto", "Toronto, ON", "Canada", "North America", 43.65, -79.38, "CA-ON", "CAN"),
    ("gcp", "northamerica-south1", "Querétaro", "Querétaro", "Mexico", "North America", 20.59, -100.39, "MX-CE", "MEX"),
    ("gcp", "southamerica-east1", "São Paulo", "Osasco", "Brazil", "South America", -23.53, -46.79, "BR-CS", "BRA"),
    ("gcp", "southamerica-west1", "Santiago", "Santiago", "Chile", "South America", -33.45, -70.67, "CL-SEN", "CHL"),
    ("gcp", "europe-west1", "Belgium", "St. Ghislain", "Belgium", "Europe", 50.47, 3.82, "BE", "BEL"),
    ("gcp", "europe-west2", "London", "London", "United Kingdom", "Europe", 51.51, -0.13, "GB", "GBR"),
    ("gcp", "europe-west3", "Frankfurt", "Frankfurt", "Germany", "Europe", 50.11, 8.68, "DE", "DEU"),
    ("gcp", "europe-west4", "Netherlands", "Eemshaven", "Netherlands", "Europe", 53.44, 6.83, "NL", "NLD"),
    ("gcp", "europe-west6", "Zurich", "Zurich", "Switzerland", "Europe", 47.37, 8.54, "CH", "CHE"),
    ("gcp", "europe-west8", "Milan", "Milan", "Italy", "Europe", 45.46, 9.19, "IT-NO", "ITA"),
    ("gcp", "europe-west9", "Paris", "Paris", "France", "Europe", 48.86, 2.35, "FR", "FRA"),
    ("gcp", "europe-west10", "Berlin", "Berlin", "Germany", "Europe", 52.52, 13.40, "DE", "DEU"),
    ("gcp", "europe-west12", "Turin", "Turin", "Italy", "Europe", 45.07, 7.69, "IT-NO", "ITA"),
    ("gcp", "europe-southwest1", "Madrid", "Madrid", "Spain", "Europe", 40.42, -3.70, "ES", "ESP"),
    ("gcp", "europe-central2", "Warsaw", "Warsaw", "Poland", "Europe", 52.23, 21.01, "PL", "POL"),
    ("gcp", "europe-north1", "Finland", "Hamina", "Finland", "Europe", 60.57, 27.20, "FI", "FIN"),
    ("gcp", "europe-north2", "Stockholm", "Stockholm", "Sweden", "Europe", 59.33, 18.07, "SE-SE3", "SWE"),
    ("gcp", "me-west1", "Tel Aviv", "Tel Aviv", "Israel", "Asia", 32.09, 34.78, "IL", "ISR"),
    ("gcp", "me-central1", "Doha", "Doha", "Qatar", "Asia", 25.29, 51.53, "QA", "QAT"),
    ("gcp", "me-central2", "Dammam", "Dammam", "Saudi Arabia", "Asia", 26.43, 50.10, "SA", "SAU"),
    ("gcp", "africa-south1", "Johannesburg", "Johannesburg", "South Africa", "Africa", -26.20, 28.05, "ZA", "ZAF"),
    ("gcp", "asia-south1", "Mumbai", "Mumbai", "India", "Asia", 19.08, 72.88, "IN-WE", "IND"),
    ("gcp", "asia-south2", "Delhi", "Delhi", "India", "Asia", 28.61, 77.21, "IN-NO", "IND"),
    ("gcp", "asia-east1", "Taiwan", "Changhua County", "Taiwan", "Asia", 24.05, 120.52, "TW", "TWN"),
    ("gcp", "asia-east2", "Hong Kong", "Hong Kong", "Hong Kong", "Asia", 22.32, 114.17, "HK", "HKG"),
    ("gcp", "asia-northeast1", "Tokyo", "Tokyo", "Japan", "Asia", 35.68, 139.69, "JP-TK", "JPN"),
    ("gcp", "asia-northeast2", "Osaka", "Osaka", "Japan", "Asia", 34.69, 135.50, "JP-KN", "JPN"),
    ("gcp", "asia-northeast3", "Seoul", "Seoul", "South Korea", "Asia", 37.57, 126.98, "KR", "KOR"),
    ("gcp", "asia-southeast1", "Singapore", "Jurong West", "Singapore", "Asia", 1.34, 103.71, "SG", "SGP"),
    ("gcp", "asia-southeast2", "Jakarta", "Jakarta", "Indonesia", "Asia", -6.21, 106.85, "ID", "IDN"),
    ("gcp", "australia-southeast1", "Sydney", "Sydney", "Australia", "Oceania", -33.87, 151.21, "AU-NSW", "AUS"),
    ("gcp", "australia-southeast2", "Melbourne", "Melbourne", "Australia", "Oceania", -37.81, 144.96, "AU-VIC", "AUS"),
    # --- Azure -------------------------------------------------------------
    ("azure", "eastus", "East US", "Virginia", "United States", "North America", 36.67, -78.39, "US-MIDA-PJM", "USA"),
    ("azure", "eastus2", "East US 2", "Virginia", "United States", "North America", 36.67, -78.39, "US-MIDA-PJM", "USA"),
    ("azure", "centralus", "Central US", "Des Moines, IA", "United States", "North America", 41.59, -93.62, "US-MIDW-MISO", "USA"),
    ("azure", "northcentralus", "North Central US", "Chicago, IL", "United States", "North America", 41.88, -87.63, "US-MIDA-PJM", "USA"),
    ("azure", "southcentralus", "South Central US", "San Antonio, TX", "United States", "North America", 29.42, -98.49, "US-TEX-ERCO", "USA"),
    ("azure", "westcentralus", "West Central US", "Cheyenne, WY", "United States", "North America", 41.14, -104.82, "US-NW-WACM", "USA"),
    ("azure", "westus", "West US", "San Francisco, CA", "United States", "North America", 37.77, -122.42, "US-CAL-CISO", "USA"),
    ("azure", "westus2", "West US 2", "Quincy, WA", "United States", "North America", 47.23, -119.85, "US-NW-GCPD", "USA"),
    ("azure", "westus3", "West US 3", "Phoenix, AZ", "United States", "North America", 33.45, -112.07, "US-SW-SRP", "USA"),
    ("azure", "canadacentral", "Canada Central", "Toronto, ON", "Canada", "North America", 43.65, -79.38, "CA-ON", "CAN"),
    ("azure", "canadaeast", "Canada East", "Québec City, QC", "Canada", "North America", 46.81, -71.21, "CA-QC", "CAN"),
    ("azure", "mexicocentral", "Mexico Central", "Querétaro", "Mexico", "North America", 20.59, -100.39, "MX-CE", "MEX"),
    ("azure", "brazilsouth", "Brazil South", "Campinas", "Brazil", "South America", -22.91, -47.06, "BR-CS", "BRA"),
    ("azure", "brazilsoutheast", "Brazil Southeast", "Rio de Janeiro", "Brazil", "South America", -22.91, -43.17, "BR-CS", "BRA"),
    ("azure", "chilecentral", "Chile Central", "Santiago", "Chile", "South America", -33.45, -70.67, "CL-SEN", "CHL"),
    ("azure", "northeurope", "North Europe", "Dublin", "Ireland", "Europe", 53.35, -6.26, "IE", "IRL"),
    ("azure", "westeurope", "West Europe", "Amsterdam", "Netherlands", "Europe", 52.37, 4.90, "NL", "NLD"),
    ("azure", "uksouth", "UK South", "London", "United Kingdom", "Europe", 51.51, -0.13, "GB", "GBR"),
    ("azure", "ukwest", "UK West", "Cardiff", "United Kingdom", "Europe", 51.48, -3.18, "GB", "GBR"),
    ("azure", "francecentral", "France Central", "Paris", "France", "Europe", 48.86, 2.35, "FR", "FRA"),
    ("azure", "francesouth", "France South", "Marseille", "France", "Europe", 43.30, 5.37, "FR", "FRA"),
    ("azure", "germanywestcentral", "Germany West Central", "Frankfurt", "Germany", "Europe", 50.11, 8.68, "DE", "DEU"),
    ("azure", "germanynorth", "Germany North", "Berlin", "Germany", "Europe", 52.52, 13.40, "DE", "DEU"),
    ("azure", "switzerlandnorth", "Switzerland North", "Zurich", "Switzerland", "Europe", 47.37, 8.54, "CH", "CHE"),
    ("azure", "switzerlandwest", "Switzerland West", "Geneva", "Switzerland", "Europe", 46.20, 6.14, "CH", "CHE"),
    ("azure", "italynorth", "Italy North", "Milan", "Italy", "Europe", 45.46, 9.19, "IT-NO", "ITA"),
    ("azure", "spaincentral", "Spain Central", "Madrid", "Spain", "Europe", 40.42, -3.70, "ES", "ESP"),
    ("azure", "belgiumcentral", "Belgium Central", "Brussels", "Belgium", "Europe", 50.85, 4.35, "BE", "BEL"),
    ("azure", "norwayeast", "Norway East", "Oslo", "Norway", "Europe", 59.91, 10.75, "NO-NO1", "NOR"),
    ("azure", "norwaywest", "Norway West", "Stavanger", "Norway", "Europe", 58.97, 5.73, "NO-NO2", "NOR"),
    ("azure", "swedencentral", "Sweden Central", "Gävle", "Sweden", "Europe", 60.67, 17.14, "SE-SE3", "SWE"),
    ("azure", "swedensouth", "Sweden South", "Malmö", "Sweden", "Europe", 55.60, 13.00, "SE-SE4", "SWE"),
    ("azure", "polandcentral", "Poland Central", "Warsaw", "Poland", "Europe", 52.23, 21.01, "PL", "POL"),
    ("azure", "israelcentral", "Israel Central", "Israel", "Israel", "Asia", 32.09, 34.78, "IL", "ISR"),
    ("azure", "qatarcentral", "Qatar Central", "Doha", "Qatar", "Asia", 25.29, 51.53, "QA", "QAT"),
    ("azure", "uaenorth", "UAE North", "Dubai", "United Arab Emirates", "Asia", 25.20, 55.27, "AE", "ARE"),
    ("azure", "uaecentral", "UAE Central", "Abu Dhabi", "United Arab Emirates", "Asia", 24.45, 54.38, "AE", "ARE"),
    ("azure", "southafricanorth", "South Africa North", "Johannesburg", "South Africa", "Africa", -26.20, 28.05, "ZA", "ZAF"),
    ("azure", "southafricawest", "South Africa West", "Cape Town", "South Africa", "Africa", -33.92, 18.42, "ZA", "ZAF"),
    ("azure", "centralindia", "Central India", "Pune", "India", "Asia", 18.52, 73.86, "IN-WE", "IND"),
    ("azure", "southindia", "South India", "Chennai", "India", "Asia", 13.08, 80.27, "IN-SO", "IND"),
    ("azure", "westindia", "West India", "Mumbai", "India", "Asia", 19.08, 72.88, "IN-WE", "IND"),
    ("azure", "jioindiawest", "Jio India West", "Jamnagar", "India", "Asia", 22.47, 70.06, "IN-WE", "IND"),
    ("azure", "jioindiacentral", "Jio India Central", "Nagpur", "India", "Asia", 21.15, 79.09, None, None),
    ("azure", "eastasia", "East Asia", "Hong Kong", "Hong Kong", "Asia", 22.32, 114.17, "HK", "HKG"),
    ("azure", "southeastasia", "Southeast Asia", "Singapore", "Singapore", "Asia", 1.35, 103.82, "SG", "SGP"),
    ("azure", "japaneast", "Japan East", "Tokyo", "Japan", "Asia", 35.68, 139.69, "JP-TK", "JPN"),
    ("azure", "japanwest", "Japan West", "Osaka", "Japan", "Asia", 34.69, 135.50, "JP-KN", "JPN"),
    ("azure", "koreacentral", "Korea Central", "Seoul", "South Korea", "Asia", 37.57, 126.98, "KR", "KOR"),
    ("azure", "koreasouth", "Korea South", "Busan", "South Korea", "Asia", 35.18, 129.08, "KR", "KOR"),
    ("azure", "indonesiacentral", "Indonesia Central", "Jakarta", "Indonesia", "Asia", -6.21, 106.85, "ID", "IDN"),
    ("azure", "malaysiawest", "Malaysia West", "Kuala Lumpur", "Malaysia", "Asia", 3.14, 101.69, "MY-WM", "MYS"),
    ("azure", "australiaeast", "Australia East", "Sydney", "Australia", "Oceania", -33.87, 151.21, "AU-NSW", "AUS"),
    ("azure", "australiasoutheast", "Australia Southeast", "Melbourne", "Australia", "Oceania", -37.81, 144.96, "AU-VIC", "AUS"),
    ("azure", "australiacentral", "Australia Central", "Canberra", "Australia", "Oceania", -35.28, 149.13, "AU-NSW", "AUS"),
    ("azure", "australiacentral2", "Australia Central 2", "Canberra", "Australia", "Oceania", -35.28, 149.13, "AU-NSW", "AUS"),
    ("azure", "newzealandnorth", "New Zealand North", "Auckland", "New Zealand", "Oceania", -36.85, 174.76, "NZ", "NZL"),
]

# Rough, rounded "typical" values per zone (gCO2eq/kWh). Illustrative only.
ZONE_BASE: dict[str, float] = {
    "US-MIDA-PJM": 370, "US-CAL-CISO": 230, "US-CAL-LDWP": 310, "US-NW-BPAT": 110,
    "US-NW-GCPD": 90, "US-NW-PACE": 560, "US-NW-NEVP": 340, "US-NW-WACM": 610,
    "US-SW-SRP": 410, "US-MIDW-MISO": 450, "US-TEX-ERCO": 380, "US-CAR-SC": 330,
    "CA-QC": 30, "CA-ON": 70, "CA-AB": 520, "MX-CE": 420, "BR-CS": 95, "CL-SEN": 270,
    "IE": 290, "GB": 180, "FR": 40, "DE": 350, "CH": 45, "IT-NO": 290, "ES": 130,
    "SE-SE3": 25, "SE-SE4": 60, "NO-NO1": 30, "NO-NO2": 25, "FI": 70, "BE": 140,
    "NL": 300, "PL": 650, "IL": 500, "BH": 640, "AE": 420, "QA": 480, "SA": 560,
    "ZA": 720, "IN-WE": 690, "IN-SO": 630, "IN-NO": 680, "HK": 620, "TW": 540,
    "JP-TK": 470, "JP-KN": 380, "KR": 430, "SG": 470, "ID": 680, "MY-WM": 560,
    "TH": 480, "AU-NSW": 600, "AU-VIC": 680, "NZ": 110,
}
# fmt: on

# Edge cases, by zone.
NO_LIVE_ZONES = {"BH", "QA", "SA", "AE", "MY-WM", "TH"}  # served by the static fallback
ESTIMATED_ZONES = {"TW", "HK", "IN-NO", "ZA"}  # provider reports an estimate
STALE_ZONES = {"KR"}  # last live reading is hours old
LOW_CONFIDENCE = {
    "aws:me-central-1": "City not published; placed at Abu Dhabi as a guess.",
    "azure:eastus": "City not published; placed in southern Virginia as a guess.",
    "azure:eastus2": "City not published; placed in southern Virginia as a guess.",
    "aws:mx-central-1": "Grid zone for Querétaro is unconfirmed.",
    "gcp:northamerica-south1": "Grid zone for Querétaro is unconfirmed.",
    "azure:mexicocentral": "Grid zone for Querétaro is unconfirmed.",
    "azure:belgiumcentral": "Recently launched; location unconfirmed.",
    "azure:jioindiacentral": "No grid zone mapped yet.",
}

STATIC_YEAR = "2024"
STALE_AFTER_MINUTES = 180


def _unit_hash(*parts: str) -> float:
    """Deterministic pseudo-random number in [0, 1) from string parts."""
    digest = hashlib.sha256("|".join(parts).encode()).digest()
    return int.from_bytes(digest[:8], "big") / 2**64


def _live_value(zone: str, base: float, at: datetime, lon: float) -> float:
    """Base value with a synthetic solar-ish daily dip and a little noise."""
    local_hour = (at.hour + at.minute / 60 + lon / 15) % 24
    daily = -0.18 * math.cos((local_hour - 13) / 24 * 2 * math.pi)
    noise = (_unit_hash(zone, at.strftime("%Y%m%d%H")) - 0.5) * 0.12
    return round(max(5.0, base * (1 + daily + noise)), 1)


def _iso(dt: datetime) -> str:
    return dt.astimezone(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")


def build_sample(now: datetime) -> dict:
    now = now.astimezone(UTC).replace(microsecond=0)
    reading_time = now.replace(minute=0, second=0)
    regions = []
    for (
        provider,
        code,
        name,
        city,
        country,
        continent,
        lat,
        lon,
        zone,
        ember,
    ) in REGIONS:
        region_id = f"{provider}:{code}"
        note = LOW_CONFIDENCE.get(region_id)
        entry = {
            "id": region_id,
            "provider": provider,
            "region": code,
            "display_name": name,
            "city": city,
            "country": country,
            "continent": continent,
            "lat": lat,
            "lon": lon,
            "zones": {"electricitymaps": zone, "ember": ember},
            "confidence": "low" if note else "high",
            "note": note,
            "intensity": None,
        }
        if zone is None:
            regions.append(entry)
            continue
        base = ZONE_BASE[zone]
        if zone in NO_LIVE_ZONES:
            entry["intensity"] = {
                "value": round(base, 1),
                "signal_type": "static_annual",
                "source": "sample-static",
                "zone": ember,
                "datetime": f"{STATIC_YEAR}-01-01T00:00:00Z",
                "period": STATIC_YEAR,
                "is_estimate": True,
                "estimation_method": None,
                "fallback": True,
                "fallback_reason": "Live data unavailable for this zone in the sample.",
            }
        else:
            at = (
                reading_time - timedelta(hours=9)
                if zone in STALE_ZONES
                else reading_time
            )
            entry["intensity"] = {
                "value": _live_value(zone, base, at, lon),
                "signal_type": "average",
                "source": "sample-live",
                "zone": zone,
                "datetime": _iso(at),
                "period": None,
                "is_estimate": zone in ESTIMATED_ZONES,
                "estimation_method": "Sample: provider-side estimate"
                if zone in ESTIMATED_ZONES
                else None,
                "fallback": False,
                "fallback_reason": None,
            }
        regions.append(entry)

    repo = "https://github.com/annekagoss/cloud-carbon-intensity"
    return {
        "schema_version": SCHEMA_VERSION,
        "generated_at": _iso(now),
        "is_sample": True,
        "signal_type": "average",
        "unit": "gCO2eq/kWh",
        "stale_after_minutes": STALE_AFTER_MINUTES,
        "sources": {
            "sample-live": {
                "name": "Synthetic sample (hourly)",
                "url": f"{repo}/blob/main/scripts/make_sample_latest.py",
                "attribution": "Illustrative values made up for testing. Not measurements.",
                "license": None,
            },
            "sample-static": {
                "name": "Synthetic sample (annual)",
                "url": f"{repo}/blob/main/scripts/make_sample_latest.py",
                "attribution": "Illustrative values made up for testing. Not measurements.",
                "license": None,
            },
        },
        "regions": regions,
    }


def _parse_now(value: str) -> datetime:
    dt = datetime.fromisoformat(value.replace("Z", "+00:00"))
    if dt.tzinfo is None:
        raise argparse.ArgumentTypeError(
            "--now must include a timezone, e.g. 2026-10-09T12:00:00Z"
        )
    return dt


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--out", help="output path (default: stdout)")
    parser.add_argument(
        "--now",
        type=_parse_now,
        help="timestamp to generate for (default: current time)",
    )
    args = parser.parse_args(argv)
    snapshot = build_sample(args.now or datetime.now(UTC))
    text = json.dumps(snapshot, indent=2, ensure_ascii=False) + "\n"
    if args.out:
        with open(args.out, "w", encoding="utf-8") as fh:
            fh.write(text)
    else:
        sys.stdout.write(text)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
