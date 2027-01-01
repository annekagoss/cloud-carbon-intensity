// Unit tests for the site's pure modules. Run with: node --test tests/site/
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { describe, it } from "node:test";

import {
  DataError,
  isReadingDelayed,
  isReadingStale,
  isSnapshotStale,
  normalizeSnapshot,
  regionStatus,
  safeUrl,
} from "../../site/js/data.js";
import { badges } from "../../site/js/details.js";
import { parseHash, toHash } from "../../site/js/filters.js";
import { formatDateTime, formatRelative, formatUnit, formatValue } from "../../site/js/format.js";
import { layoutMarkers } from "../../site/js/layout.js";
import { applyFilters, continents, providerIds, rankRegions } from "../../site/js/rank.js";
import { BINS, binIndex, binLabel } from "../../site/js/scale.js";

const SAMPLE = JSON.parse(readFileSync(new URL("../../data/sample/latest.json", import.meta.url)));
const clone = (x) => structuredClone(x);

function minimal(overrides = {}) {
  return {
    schema_version: 1,
    generated_at: "2026-10-09T12:00:00Z",
    signal_type: "average",
    sources: { em: { name: "Electricity Maps", url: "https://example.org" } },
    regions: [
      region("aws", "a-1", 120),
      region("gcp", "g-1", 40),
      region("azure", "z-1", 40.4),
    ],
    ...overrides,
  };
}

function region(provider, code, value, intensity = {}) {
  return {
    provider,
    region: code,
    continent: "Europe",
    lat: 50,
    lon: 8,
    intensity: value === null ? null : {
      value,
      signal_type: "average",
      source: "em",
      datetime: "2026-10-09T11:00:00Z",
      ...intensity,
    },
  };
}

describe("scale", () => {
  it("bins values by lower-inclusive bounds", () => {
    assert.equal(binIndex(0), 0);
    assert.equal(binIndex(49.9), 0);
    assert.equal(binIndex(50), 1);
    assert.equal(binIndex(549), 5);
    assert.equal(binIndex(550), 6);
    assert.equal(binIndex(5000), 6);
  });
  it("rejects unusable values", () => {
    for (const v of [null, undefined, NaN, -1, "10", Infinity]) assert.equal(binIndex(v), -1);
  });
  it("labels bins", () => {
    assert.equal(binLabel(0), "0–50");
    assert.equal(binLabel(BINS.length - 1), "550+");
  });
});

describe("normalizeSnapshot", () => {
  it("accepts the committed sample", () => {
    const s = normalizeSnapshot(clone(SAMPLE));
    assert.equal(s.regions.length, SAMPLE.regions.length);
    assert.equal(s.isSample, true);
    assert.deepEqual(s.warnings, []);
    const statuses = new Set(s.regions.map((r) => r.status));
    assert.deepEqual([...statuses].sort(), ["fallback", "nodata", "ok"]);
  });

  it("rejects files the page can't trust", () => {
    assert.throws(() => normalizeSnapshot(null), DataError);
    assert.throws(() => normalizeSnapshot([]), DataError);
    assert.throws(() => normalizeSnapshot(minimal({ schema_version: 2 })), /schema_version/);
    assert.throws(() => normalizeSnapshot(minimal({ generated_at: "yesterday" })), /generated_at/);
    assert.throws(() => normalizeSnapshot(minimal({ signal_type: "blended" })), /signal_type/);
    assert.throws(() => normalizeSnapshot(minimal({ regions: undefined })), /regions/);
  });

  it("skips malformed regions and keeps the rest", () => {
    const raw = minimal();
    raw.regions.push({ provider: "aws", region: "bad-lat", continent: "Europe", lat: 123, lon: 0, intensity: null });
    raw.regions.push({ provider: "aws", continent: "Europe", lat: 0, lon: 0, intensity: null });
    raw.regions.push(region("aws", "a-1", 10)); // duplicate id
    const s = normalizeSnapshot(raw);
    assert.equal(s.regions.length, 3);
    assert.equal(s.warnings.length, 3);
  });

  it("treats an invalid intensity as no data", () => {
    const raw = minimal();
    raw.regions[0].intensity.value = -5;
    const s = normalizeSnapshot(raw);
    assert.equal(s.regions[0].status, "nodata");
    assert.equal(s.regions[0].value, null);
    assert.match(s.warnings[0], /intensity ignored/);
  });

  it("never puts a different signal type on the same scale", () => {
    const raw = minimal();
    raw.regions[0].intensity.signal_type = "marginal";
    raw.regions[1].intensity = { ...raw.regions[1].intensity, signal_type: "static_annual", period: "2024" };
    const s = normalizeSnapshot(raw);
    assert.equal(s.regions[0].status, "incomparable");
    assert.equal(s.regions[0].value, null);
    assert.equal(s.regions[0].bin, -1);
    assert.equal(s.regions[1].status, "fallback");
    assert.equal(s.regions[1].intensity.isEstimate, true);
  });

  it("has no fallback when the whole snapshot is annual", () => {
    assert.equal(regionStatus({ signalType: "static_annual" }, "static_annual"), "ok");
    assert.equal(regionStatus({ signalType: "static_annual" }, "average"), "fallback");
    assert.equal(regionStatus({ signalType: "average" }, "marginal"), "incomparable");
    assert.equal(regionStatus(null, "average"), "nodata");
  });

  it("only allows http(s) links", () => {
    assert.equal(safeUrl("https://example.org/x"), "https://example.org/x");
    assert.equal(safeUrl("javascript:alert(1)"), null);
    assert.equal(safeUrl("/relative"), null);
    assert.equal(safeUrl(42), null);
    const raw = minimal({ sources: { em: { name: "EM", url: "javascript:alert(1)" } } });
    assert.equal(normalizeSnapshot(raw).sources.em.url, null);
  });
});

describe("staleness", () => {
  const s = normalizeSnapshot(minimal({ stale_after_minutes: 60 }));
  const generated = Date.parse("2026-10-09T12:00:00Z");

  it("flags the snapshot once it is older than the threshold", () => {
    assert.equal(isSnapshotStale(s, generated + 59 * 60_000), false);
    assert.equal(isSnapshotStale(s, generated + 61 * 60_000), true);
  });

  it("flags readings that lagged behind the refresh, but never annual figures", () => {
    // Readings are 60 minutes older than generated_at; the threshold is 60.
    assert.equal(isReadingStale(s.regions[0], s), false);
    const lagging = normalizeSnapshot(minimal({ stale_after_minutes: 59 }));
    assert.equal(isReadingStale(lagging.regions[0], lagging), true);
    const annual = { intensity: { signalType: "static_annual", datetime: 0 } };
    assert.equal(isReadingStale(annual, lagging), false);
  });

  it("defaults to 180 minutes", () => {
    const d = normalizeSnapshot(minimal());
    assert.equal(d.staleAfterMs, 180 * 60_000);
  });
});

describe("filtering and ranking", () => {
  const s = normalizeSnapshot(clone(SAMPLE));

  it("lists providers in display order and continents alphabetically", () => {
    assert.deepEqual(providerIds(s.regions), ["aws", "gcp", "azure"]);
    assert.deepEqual(continents(s.regions), ["Africa", "Asia", "Europe", "North America", "Oceania", "South America"]);
  });

  it("filters by provider and continent", () => {
    const out = applyFilters(s.regions, { providers: ["gcp"], continent: "Europe" });
    assert.ok(out.length > 0);
    assert.ok(out.every((r) => r.provider === "gcp" && r.continent === "Europe"));
    assert.equal(applyFilters(s.regions, { providers: [], continent: "" }).length, 0);
  });

  it("filters to live readings", () => {
    const out = applyFilters(s.regions, { providers: ["aws", "gcp", "azure"], continent: "", liveOnly: true });
    assert.ok(out.length > 0 && out.length < s.regions.length);
    assert.ok(out.every((r) => r.status === "ok"));
  });

  it("ranks cleanest first and shares ranks for equal displayed values", () => {
    const snap = normalizeSnapshot(minimal());
    const { ranked, unranked } = rankRegions(snap.regions);
    assert.deepEqual(ranked.map((x) => [x.region.id, x.rank]), [["gcp:g-1", 1], ["azure:z-1", 1], ["aws:a-1", 3]]);
    assert.equal(unranked.length, 0);
  });

  it("ranks fallback regions but not missing or incomparable ones", () => {
    const { ranked, unranked } = rankRegions(s.regions);
    assert.ok(ranked.some((x) => x.region.status === "fallback"));
    assert.ok(ranked.every((x) => x.region.value !== null));
    assert.deepEqual(unranked.map((r) => r.id), ["azure:jioindiacentral"]);
    for (let i = 1; i < ranked.length; i++) assert.ok(ranked[i - 1].region.value <= ranked[i].region.value);
  });
});

describe("URL hash", () => {
  const ctx = { providers: ["aws", "gcp", "azure"], continents: ["Europe", "North America"], regionIds: new Set(["aws:eu-west-1"]) };

  it("round-trips non-default state", () => {
    const state = { providers: ["aws", "azure"], continent: "North America", liveOnly: true, region: "aws:eu-west-1" };
    const hash = toHash(state, ctx.providers);
    assert.equal(hash, "#provider=aws,azure&continent=North+America&live=1&region=aws:eu-west-1");
    assert.deepEqual(parseHash(hash, ctx), state);
  });

  it("omits defaults", () => {
    assert.equal(toHash({ providers: ["aws", "gcp", "azure"], continent: "", region: "" }, ctx.providers), "");
  });

  it("ignores unknown values", () => {
    const state = parseHash("#provider=aws,ibm&continent=Atlantis&region=nope", ctx);
    assert.deepEqual(state, { providers: ["aws"], continent: "", liveOnly: false, region: "" });
  });
});

describe("marker layout", () => {
  const pairs = (points, offsets) => {
    const pos = points.map((p) => ({ x: p.x + offsets.get(p.id).dx, y: p.y + offsets.get(p.id).dy }));
    let min = Infinity;
    for (let i = 0; i < pos.length; i++) {
      for (let j = i + 1; j < pos.length; j++) min = Math.min(min, Math.hypot(pos[i].x - pos[j].x, pos[i].y - pos[j].y));
    }
    return min;
  };

  it("leaves isolated markers where they are", () => {
    const out = layoutMarkers([{ id: "a", x: 0, y: 0 }, { id: "b", x: 100, y: 0 }], { minDist: 18 });
    assert.deepEqual(out.get("a"), { dx: 0, dy: 0 });
    assert.deepEqual(out.get("b"), { dx: 0, dy: 0 });
  });

  it("spreads co-located markers into a tight ring", () => {
    const pts = ["x", "y", "z"].map((id) => ({ id, x: 50, y: 50 }));
    const out = layoutMarkers(pts, { minDist: 18 });
    assert.ok(pairs(pts, out) >= 17.9);
    for (const o of out.values()) assert.ok(Math.hypot(o.dx, o.dy) < 18);
  });

  it("removes every overlap in the full sample at world zoom, deterministically", () => {
    const pts = SAMPLE.regions.map((r) => ({ id: r.id, x: r.lon * 2.8, y: -r.lat * 3.2 }));
    const a = layoutMarkers(pts, { minDist: 12 });
    const b = layoutMarkers([...pts].reverse(), { minDist: 12 });
    assert.ok(pairs(pts, a) >= 11.9);
    for (const [id, o] of a) assert.deepEqual(b.get(id), o);
  });
});

describe("formatting", () => {
  it("formats values and units", () => {
    assert.equal(formatValue(382.4), "382");
    assert.equal(formatValue(1234.6), "1,235");
    assert.equal(formatUnit("gCO2eq/kWh"), "gCO₂eq/kWh");
  });

  it("formats relative times", () => {
    const now = Date.parse("2026-10-09T12:00:00Z");
    assert.equal(formatRelative(now - 20_000, now, "en-GB"), "just now");
    assert.equal(formatRelative(now - 23 * 60_000, now, "en-GB"), "23 minutes ago");
    assert.equal(formatRelative(now - 5 * 3600_000, now, "en-GB"), "5 hours ago");
    assert.equal(formatRelative(now - 3 * 86400_000, now, "en-GB"), "3 days ago");
  });

  it("adds the date only when it isn't today", () => {
    const now = Date.parse("2026-10-09T12:00:00Z");
    const opts = { locale: "en-GB", timeZone: "UTC" };
    assert.equal(formatDateTime(Date.parse("2026-10-09T09:05:00Z"), now, opts), "09:05 UTC");
    assert.equal(formatDateTime(Date.parse("2026-10-07T09:05:00Z"), now, opts), "7 Oct, 09:05 UTC");
  });
});

describe("live reading age", () => {
  const snapshot = (hoursOld, expectedLagMinutes) => {
    const raw = minimal();
    const at = Date.parse(raw.generated_at) - hoursOld * 3_600_000;
    const { intensity } = raw.regions[0];
    Object.assign(intensity, { datetime: new Date(at).toISOString(), compared_with_usual: "cleaner", usual: 500 });
    raw.sources = { [intensity.source]: { name: "S", expected_lag_minutes: expectedLagMinutes } };
    return normalizeSnapshot(raw);
  };
  const ages = (s) => [isReadingDelayed(s.regions[0], s), isReadingStale(s.regions[0], s)];

  it("separates sources that always publish late from ones that stopped", () => {
    assert.deepEqual(ages(snapshot(1, 48 * 60)), [false, false]);
    assert.deepEqual(ages(snapshot(30, 48 * 60)), [true, false]);
    assert.deepEqual(ages(snapshot(50, 48 * 60)), [false, true]);
    assert.deepEqual(ages(snapshot(30, undefined)), [false, true]);
  });

  it("only calls a current reading cleaner than usual", () => {
    const labels = (s) => badges(s.regions[0], { snapshot: s, now: s.generatedAt }).map((b) => b.label);
    assert.ok(labels(snapshot(1, 48 * 60)).includes("↓ Cleaner than usual"));
    assert.ok(!labels(snapshot(30, 48 * 60)).some((l) => l.includes("than usual")));
  });
});
