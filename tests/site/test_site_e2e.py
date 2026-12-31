"""End-to-end checks of site/ in a real browser (Playwright + Chromium).

The page is served from a local HTTP server, ``data/latest.json`` is answered
from the committed sample (or a variant of it), and every request to another
host is blocked. That forces the bundled fallback basemap, so the tests never
depend on the network.

Run:  pytest tests/site
Needs: pip install pytest playwright && playwright install chromium
(Set PLAYWRIGHT_CHROMIUM_EXECUTABLE to use an already-installed Chromium.)
"""

from __future__ import annotations

import copy
import functools
import http.server
import json
import math
import os
import shutil
import subprocess
import threading
from pathlib import Path

import pytest

sync_api = pytest.importorskip("playwright.sync_api")
expect = sync_api.expect

ROOT = Path(__file__).resolve().parents[2]
SITE = ROOT / "site"
SAMPLE = json.loads(
    (ROOT / "data" / "sample" / "latest.json").read_text(encoding="utf-8")
)
FRESH = "2026-10-09T12:20:00Z"  # 15 minutes after the sample's generated_at
BINS = [50, 100, 200, 300, 400, 550]


def bin_index(value: float) -> int:
    return next((i for i, upper in enumerate(BINS) if value < upper), len(BINS))


class QuietHandler(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *args):
        pass


@pytest.fixture(scope="session")
def base_url():
    handler = functools.partial(QuietHandler, directory=str(SITE))
    server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), handler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    yield f"http://127.0.0.1:{server.server_address[1]}/"
    server.shutdown()


@pytest.fixture(scope="session")
def browser():
    with sync_api.sync_playwright() as p:
        exe = os.environ.get("PLAYWRIGHT_CHROMIUM_EXECUTABLE")
        b = p.chromium.launch(executable_path=exe) if exe else p.chromium.launch()
        yield b
        b.close()


@pytest.fixture
def open_page(browser, base_url):
    """open_page(data=..., width=..., now=...) → loaded page. Fails the test on JS errors."""
    pages = []

    def _open(
        data=None,
        *,
        width=1280,
        height=860,
        now=FRESH,
        hash="",
        status=200,
        body=None,
        ready=True,
    ):
        page = browser.new_page(viewport={"width": width, "height": height})
        errors: list[str] = []
        page.on("pageerror", lambda e: errors.append(str(e)))
        page.errors = errors
        page.clock.set_fixed_time(now)

        def handle(route):
            if route.request.url.startswith(base_url):
                if route.request.url.split("?")[0].endswith("/data/latest.json"):
                    payload = (
                        body
                        if body is not None
                        else json.dumps(data if data is not None else SAMPLE)
                    )
                    return route.fulfill(
                        status=status, body=payload, content_type="application/json"
                    )
                return route.continue_()
            return route.abort()  # no third-party requests in tests

        page.route("**/*", handle)
        page.goto(base_url + hash)
        if ready:
            page.wait_for_function("document.querySelector('#map').dataset.ready")
        pages.append(page)
        return page

    yield _open
    for page in pages:
        assert page.errors == [], page.errors
        page.close()


def visible_dot_centers(page):
    return page.evaluate(
        """() => [...document.querySelectorAll('.mk:not([hidden]) .mk-dot')].map(d => {
            const r = d.getBoundingClientRect();
            return [d.dataset.id, r.x + r.width / 2, r.y + r.height / 2];
        })"""
    )


def test_renders_every_region_with_its_color_class(open_page):
    page = open_page()
    regions = SAMPLE["regions"]
    expect(page.locator(".mk-dot")).to_have_count(len(regions))
    # Fallback basemap kicks in because tiles are blocked.
    expect(page.locator("#map")).to_have_attribute("data-basemap", "fallback")

    for r in regions:
        dot = page.locator(f'.mk-dot[data-id="{r["id"]}"]')
        cls = dot.get_attribute("class")
        i = r["intensity"]
        if i is None:
            assert "is-nodata" in cls
        else:
            assert f"bin-{bin_index(i['value'])}" in cls, (r["id"], cls)
            assert ("is-fallback" in cls) == (i["signal_type"] == "static_annual"), r[
                "id"
            ]


def settled_dot_centers(page):
    """Dot centers once zoom animations and marker transitions have finished."""
    previous = None
    for _ in range(40):
        page.wait_for_timeout(150)
        centers = visible_dot_centers(page)
        if centers == previous:
            return centers
        previous = centers
    raise AssertionError("markers never stopped moving")


def test_markers_never_overlap(open_page):
    page = open_page()
    for zoom_in in range(3):
        centers = settled_dot_centers(page)
        compact = page.locator("#map.is-compact").count() == 1
        min_dist = 12 if compact else 18
        worst = min(
            math.dist(a[1:], b[1:])
            for i, a in enumerate(centers)
            for b in centers[i + 1 :]
        )
        assert worst >= min_dist - 0.6, (zoom_in, worst)
        page.locator(".maplibregl-ctrl-zoom-in").click()


def test_ranked_list_and_header(open_page):
    page = open_page()
    expect(page.locator(".status-pill")).to_have_text("Sample data")
    expect(page.locator(".notice")).to_contain_text("Sample data.")
    ranked = [r for r in SAMPLE["regions"] if r["intensity"]]
    expect(page.locator("#rank-list .rank-row")).to_have_count(len(ranked))
    expect(page.locator("#unranked .rank-row")).to_have_count(
        len(SAMPLE["regions"]) - len(ranked)
    )

    values = [
        int(v) for v in page.locator("#rank-list .rank-value strong").all_inner_texts()
    ]
    assert values == sorted(values)
    cleanest = min(r["intensity"]["value"] for r in ranked)
    assert values[0] == round(cleanest)
    # Fallback regions are ranked but labeled.
    expect(page.locator("#rank-list .badge", has_text="Annual avg")).to_have_count(
        sum(1 for r in ranked if r["intensity"]["signal_type"] == "static_annual")
    )
    expect(page.locator(".legend")).to_contain_text("Annual average (no live data)")
    expect(page.locator("#credits")).to_contain_text("Synthetic sample (hourly)")


def test_filters_scope_map_and_list_and_persist_in_url(open_page):
    page = open_page()
    page.locator(".chip", has_text="AWS").click()
    page.locator(".chip", has_text="Azure").click()
    page.select_option("#continent", "Europe")

    expected = [
        r
        for r in SAMPLE["regions"]
        if r["provider"] == "gcp" and r["continent"] == "Europe"
    ]
    expect(page.locator("#count")).to_have_text(
        f"Showing {len(expected)} of {len(SAMPLE['regions'])} regions"
    )
    expect(page.locator(".mk:not([hidden])")).to_have_count(len(expected))
    providers = page.locator("#rank-list .rank-provider").all_inner_texts()
    assert providers and set(providers) == {"Google Cloud"}
    assert page.evaluate("location.hash") == "#provider=gcp&continent=Europe"

    page.reload()
    page.wait_for_function("document.querySelector('#map').dataset.ready")
    expect(page.locator("#continent")).to_have_value("Europe")
    expect(page.locator(".mk:not([hidden])")).to_have_count(len(expected))

    page.locator("#reset").click()
    expect(page.locator(".mk:not([hidden])")).to_have_count(len(SAMPLE["regions"]))
    assert page.evaluate("location.hash") == ""


def test_marker_click_shows_details(open_page):
    page = open_page(hash="#continent=Europe")
    page.wait_for_timeout(300)
    page.locator('.mk-dot[data-id="aws:eu-central-1"]').click()
    popup = page.locator(".region-popup")
    expect(popup).to_be_visible()
    for text in [
        "eu-central-1",
        "AWS",
        "Europe (Frankfurt)",
        "gCO₂eq/kWh",
        "Grid zone",
        "DE",
        "Grid average, live",
        "Data time",
        "Synthetic sample (hourly)",
        "Frankfurt, Germany (approximate)",
    ]:
        expect(popup).to_contain_text(text)
    expect(
        page.locator('.rank-row.is-selected[data-id="aws:eu-central-1"]')
    ).to_have_count(1)
    assert "region=aws:eu-central-1" in page.evaluate("location.hash")

    # Co-located neighbor: a different marker at the same city opens its own popup.
    page.locator('.mk-dot[data-id="gcp:europe-west3"]').click()
    expect(popup).to_contain_text("europe-west3")
    expect(page.locator(".region-popup")).to_have_count(1)

    page.keyboard.press("Escape")
    expect(page.locator(".region-popup")).to_have_count(0)
    assert "region=" not in page.evaluate("location.hash")


def test_fallback_popup_says_annual_average(open_page):
    page = open_page(hash="#continent=Asia")
    page.wait_for_timeout(300)
    page.locator('.mk-dot[data-id="gcp:me-central1"]').click()
    popup = page.locator(".region-popup")
    expect(popup).to_contain_text("Annual average (2024), standing in for live data")
    expect(popup).to_contain_text("Annual avg")


def test_list_row_expands_and_shows_on_map(open_page):
    page = open_page()
    row = page.locator("#rank-list .rank-row").first
    row.locator(".rank-button").click()
    expect(row.locator(".rank-button")).to_have_attribute("aria-expanded", "true")
    expect(row.locator(".rank-details")).to_contain_text("Grid zone")
    row.locator(".show-on-map").click()
    expect(page.locator(".region-popup")).to_be_visible()
    region_id = row.get_attribute("data-id")
    expect(
        page.locator(f'.mk.is-selected .mk-dot[data-id="{region_id}"]')
    ).to_have_count(1)


def test_list_rerender_keeps_keyboard_focus(open_page):
    page = open_page()
    button = page.locator('.rank-row[data-id="gcp:europe-north2"] .rank-button')
    button.focus()
    # Crossing the narrow breakpoint re-renders the list, like the minute tick.
    page.set_viewport_size({"width": 900, "height": 860})
    page.wait_for_timeout(200)
    assert (
        page.evaluate("document.activeElement.closest('.rank-row')?.dataset.id")
        == "gcp:europe-north2"
    )


def test_collapsing_another_row_keeps_the_selection(open_page):
    page = open_page()
    first = page.locator("#rank-list .rank-row").nth(0)
    second = page.locator("#rank-list .rank-row").nth(1)
    first.locator(".rank-button").click()
    second.locator(".rank-button").click()
    selected = second.get_attribute("data-id")
    first.locator(".rank-button").click()  # collapse the first one
    assert f"region={selected}" in page.evaluate("location.hash")
    expect(page.locator(".rank-row.is-selected")).to_have_attribute("data-id", selected)


def test_mobile_380px(open_page):
    page = open_page(width=380, height=800)
    assert page.evaluate("document.documentElement.scrollWidth") <= 380
    box = page.locator("#map").bounding_box()
    assert box["width"] <= 380 - 2 * 16 + 1 and box["height"] >= 250
    expect(page.locator(".mk-dot")).to_have_count(len(SAMPLE["regions"]))
    # Legend sits below the map instead of covering it.
    assert (
        page.locator("#legend").evaluate("e => getComputedStyle(e).position")
        == "static"
    )

    expect(page.locator("#rank-list .rank-row")).to_have_count(10)
    page.locator("#show-all").click()
    expect(page.locator("#rank-list .rank-row")).to_have_count(
        sum(1 for r in SAMPLE["regions"] if r["intensity"])
    )
    expect(page.locator("#unranked .rank-row")).to_have_count(1)
    assert page.evaluate("document.documentElement.scrollWidth") <= 380

    page.locator("#rank-list .rank-row").first.locator(".rank-button").click()
    expect(page.locator("#rank-list .rank-details").first).to_be_visible()
    assert page.evaluate("document.documentElement.scrollWidth") <= 380


def test_mobile_marker_details_show_under_the_map(open_page):
    page = open_page(width=380, height=800, hash="#continent=Europe")
    page.wait_for_timeout(300)
    page.locator('.mk-dot[data-id="aws:eu-central-1"]').click()
    sheet = page.locator("#map-details")
    expect(sheet).to_be_visible()
    expect(sheet).to_contain_text("eu-central-1")
    expect(sheet).to_contain_text("Grid zone")
    expect(page.locator(".region-popup")).to_have_count(0)
    assert page.evaluate("document.documentElement.scrollWidth") <= 380
    sheet.get_by_role("button", name="Close details").click()
    expect(sheet).to_be_hidden()
    assert "region=" not in page.evaluate("location.hash")


def test_stale_data_is_flagged(open_page):
    page = open_page(now="2026-10-09T18:30:00Z")
    expect(page.locator(".status-pill")).to_have_text("Sample data")
    expect(page.locator(".notice-warning")).to_contain_text("Data is out of date.")
    # Only readings that lagged behind the refresh get a badge; the banner
    # covers the rest.
    expect(
        page.locator('.rank-row[data-id="aws:ap-northeast-2"] .badge-warning')
    ).to_have_text("!Stale")
    expect(
        page.locator('.rank-row[data-id="aws:eu-north-1"] .badge-warning')
    ).to_have_count(0)


def test_old_reading_flagged_even_when_snapshot_is_fresh(open_page):
    page = open_page()
    expect(page.locator(".notice-warning")).to_have_count(0)
    expect(
        page.locator('.rank-row[data-id="aws:ap-northeast-2"] .badge-warning')
    ).to_have_text("!Stale")
    expect(
        page.locator('.rank-row[data-id="aws:eu-north-1"] .badge-warning')
    ).to_have_count(0)


def test_real_data_pill_and_annual_snapshot(open_page):
    data = copy.deepcopy(SAMPLE)
    data["is_sample"] = False
    data["signal_type"] = "static_annual"
    for r in data["regions"]:
        if r["intensity"]:
            r["intensity"].update(
                signal_type="static_annual", period="2024", fallback=False
            )
    page = open_page(data)
    expect(page.locator(".status-pill")).to_have_text("Annual averages")
    expect(page.locator(".notice")).to_contain_text("Annual averages, not live data.")
    expect(page.locator("#rank-title")).to_have_text(
        "Cleanest regions by annual average"
    )
    expect(page.locator(".mk-dot.is-fallback")).to_have_count(0)
    expect(page.locator(".badge", has_text="Annual avg")).to_have_count(0)


def test_committed_real_data(open_page):
    data = json.loads((ROOT / "data" / "latest.json").read_text(encoding="utf-8"))
    page = open_page(data, now=data["generated_at"])
    expect(page.locator(".status-pill")).to_have_text("Annual averages")
    expect(page.locator(".notice", has_text="Sample data")).to_have_count(0)
    expect(page.locator(".notice-warning")).to_have_count(0)
    expect(page.locator(".notice", has_text="Comparing regions.")).to_have_count(1)
    expect(page.locator(".mk-dot")).to_have_count(len(data["regions"]))
    have = [r for r in data["regions"] if r["intensity"]]
    expect(page.locator("#rank-list .rank-row")).to_have_count(len(have))
    unranked = page.locator("#unranked .rank-row")
    expect(unranked).to_have_count(len(data["regions"]) - len(have))
    expect(unranked.first).to_contain_text("us-west4")
    expect(page.locator("#credits")).to_contain_text("EPA eGRID")
    expect(page.locator("#credits")).to_contain_text("CC BY 4.0")


def test_live_pill_for_real_fresh_data(open_page):
    data = copy.deepcopy(SAMPLE)
    data["is_sample"] = False
    page = open_page(data)
    expect(page.locator(".status-pill")).to_have_text("Live")
    expect(page.locator(".notice")).to_have_count(0)


def test_live_details_badge_and_live_only_filter(open_page):
    data = copy.deepcopy(SAMPLE)
    live = next(r for r in data["regions"] if r["id"] == "aws:eu-north-1")
    live["annual"] = {"value": 36.2, "source": "sample-static", "period": "2025"}
    live["intensity"].update(
        value=20,
        usual=40,
        compared_with_usual="cleaner",
        mix={"hydro": 60.2, "nuclear": 39.3, "gas": 0.5},
    )
    page = open_page(data)
    row = page.locator('.rank-row[data-id="aws:eu-north-1"]')
    expect(row.locator(".badge").first).to_have_text("↓ Cleaner than usual")
    row.locator(".rank-button").click()
    expect(row.locator(".mix-list li")).to_have_text(
        ["Hydro60%", "Nuclear39%", "Gas<1%"]
    )
    expect(row.locator(".details-list")).to_contain_text("50% below its 7-day average")
    expect(row.locator(".details-list")).to_contain_text("36 gCO₂eq/kWh (2025)")

    page.locator("#live-filter .chip").click()
    n = sum(
        1
        for r in data["regions"]
        if r["intensity"] and r["intensity"]["signal_type"] == "average"
    )
    expect(page.locator(".mk:not([hidden]) .mk-dot")).to_have_count(n)
    expect(page.locator("#rank-list .is-fallback")).to_have_count(0)
    assert "live=1" in page.url
    page.locator("#reset").click()
    expect(page.locator("#count")).to_contain_text(f"Showing {len(data['regions'])} of")


@pytest.mark.parametrize(
    "status,body,message",
    [
        (404, "not found", "HTTP 404"),
        (200, "{not json", "isn't valid JSON"),
        (200, json.dumps({"schema_version": 99}), "Unsupported schema_version"),
    ],
)
def test_bad_data_shows_an_error(open_page, status, body, message):
    page = open_page(status=status, body=body, ready=False)
    expect(page.locator(".notice-error")).to_contain_text(message)
    expect(page.locator(".mk-dot")).to_have_count(0)


def test_list_still_works_when_map_cannot_load(browser, base_url):
    page = browser.new_page(viewport={"width": 1280, "height": 860})
    page.clock.set_fixed_time(FRESH)
    page.route("**/maplibre-gl.mjs", lambda route: route.fulfill(status=404, body=""))
    page.route(
        "**/data/latest.json",
        lambda route: route.fulfill(
            status=200, body=json.dumps(SAMPLE), content_type="application/json"
        ),
    )
    page.goto(base_url)
    expect(page.locator(".map-message")).to_contain_text("The map couldn't load")
    expect(page.locator("#rank-list .rank-row").first).to_be_visible()
    page.select_option("#continent", "Europe")
    europe = [r for r in SAMPLE["regions"] if r["continent"] == "Europe"]
    expect(page.locator("#rank-list .rank-row")).to_have_count(len(europe))
    page.close()


def test_built_site_works_under_the_github_pages_subpath(browser, tmp_path):
    """The output of `npm run build`, served as GitHub Pages will serve it.

    Nothing at the root of the host is served, so a path that ignores the
    /cloud-carbon-intensity/ prefix gives a 404 and fails the test.
    """
    build = ["node", "scripts/build_site.mjs", "--allow-sample"]
    data = ["--data", "data/sample/latest.json"]
    subprocess.run(build + data, cwd=ROOT, check=True)
    shutil.copytree(ROOT / "_site", tmp_path / "cloud-carbon-intensity")

    handler = functools.partial(QuietHandler, directory=str(tmp_path))
    server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    host = f"http://127.0.0.1:{server.server_address[1]}/"
    page = browser.new_page()
    try:
        loaded, failed, errors = [], [], []

        def on_response(response):
            if response.url.startswith(host):
                (loaded if response.ok else failed).append(response.url)

        page.on("response", on_response)
        page.on("pageerror", lambda e: errors.append(str(e)))
        page.route(
            "**/*",
            lambda r: r.continue_() if r.request.url.startswith(host) else r.abort(),
        )
        # The basemap outline is fetched by the map's worker, maybe after "ready".
        with page.expect_response("**/world-110m.geojson"):
            page.goto(host + "cloud-carbon-intensity/")
        page.wait_for_function("document.querySelector('#map').dataset.ready")
        expect(page.locator(".mk-dot")).to_have_count(len(SAMPLE["regions"]))
        expect(page.locator("#map")).to_have_attribute("data-basemap", "fallback")

        assert failed == []
        assert errors == []
        prefix = host + "cloud-carbon-intensity/"
        assert all(url.startswith(prefix) for url in loaded)
        paths = {url.removeprefix(prefix) for url in loaded}
        assert {
            "data/latest.json",
            "css/style.css",
            "vendor/maplibre-gl/maplibre-gl.mjs",
            "vendor/natural-earth/world-110m.geojson",
        } <= paths
    finally:
        page.close()
        server.shutdown()
