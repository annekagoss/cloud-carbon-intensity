// Turns a raw latest.json object into the shape the page renders, and
// decides how each region may be displayed. No DOM access here, so the rules
// can be unit tested in Node. See docs/LATEST_JSON.md for the format.

import {
  DEFAULT_STALE_AFTER_MINUTES,
  DEFAULT_UNIT,
  SUPPORTED_SCHEMA_VERSIONS,
} from "./config.js";
import { binIndex } from "./scale.js";

export const SIGNAL_TYPES = ["average", "marginal", "static_annual"];

const COMPARISONS = ["cleaner", "similar", "dirtier"];

export class DataError extends Error {}

/**
 * Region display status:
 *   "ok"           same signal type as the snapshot → colored, ranked
 *   "fallback"     static annual factor inside a live snapshot → ring, ranked
 *   "incomparable" any other signal type → gray, not ranked
 *   "nodata"       no usable value → gray, not ranked
 */
export function regionStatus(intensity, snapshotSignal) {
  if (!intensity) return "nodata";
  if (intensity.signalType === snapshotSignal) return "ok";
  if (intensity.signalType === "static_annual") return "fallback";
  return "incomparable";
}

export function isRanked(region) {
  return region.status === "ok" || region.status === "fallback";
}

/**
 * True when a live reading was already older than the stale threshold when
 * the snapshot was generated, i.e. this region lagged behind the refresh.
 * Time passing since the refresh is covered by isSnapshotStale, so a merely
 * old page doesn't badge every row.
 */
export function isReadingStale(region, snapshot) {
  const i = region.intensity;
  if (!i || i.signalType === "static_annual") return false;
  const expected = snapshot.sources[i.source]?.expectedLagMs ?? 0;
  return snapshot.generatedAt - i.datetime > Math.max(snapshot.staleAfterMs, expected);
}

/**
 * True for a reading that is hours or days old only because its source always
 * publishes that late (expected_lag_minutes). Older than that is stale.
 */
export function isReadingDelayed(region, snapshot) {
  const i = region.intensity;
  if (!i || i.signalType === "static_annual") return false;
  return snapshot.generatedAt - i.datetime > snapshot.staleAfterMs && !isReadingStale(region, snapshot);
}

/** A reading from the grid itself, whether current or published late. */
export function hasLiveData(region) {
  return region.status === "ok" && region.intensity.signalType !== "static_annual";
}

export function isSnapshotStale(snapshot, now) {
  return now - snapshot.generatedAt > snapshot.staleAfterMs;
}

export function normalizeSnapshot(raw) {
  if (!raw || typeof raw !== "object" || Array.isArray(raw)) {
    throw new DataError("The data file is not a JSON object.");
  }
  if (!SUPPORTED_SCHEMA_VERSIONS.includes(raw.schema_version)) {
    throw new DataError(`Unsupported schema_version: ${JSON.stringify(raw.schema_version)}.`);
  }
  const generatedAt = parseTime(raw.generated_at);
  if (generatedAt === null) throw new DataError("generated_at is missing or not a valid time.");
  if (!SIGNAL_TYPES.includes(raw.signal_type)) {
    throw new DataError(`Unknown signal_type: ${JSON.stringify(raw.signal_type)}.`);
  }
  if (!Array.isArray(raw.regions)) throw new DataError("regions is missing.");

  const staleMinutes = positiveNumber(raw.stale_after_minutes) ?? DEFAULT_STALE_AFTER_MINUTES;
  const snapshot = {
    generatedAt,
    signalType: raw.signal_type,
    unit: nonEmptyString(raw.unit) ?? DEFAULT_UNIT,
    staleAfterMs: staleMinutes * 60_000,
    isSample: raw.is_sample === true,
    notice: nonEmptyString(raw.notice),
    sources: normalizeSources(raw.sources),
    regions: [],
    warnings: [],
  };

  const seen = new Set();
  raw.regions.forEach((entry, index) => {
    const result = normalizeRegion(entry, snapshot);
    if (typeof result === "string") {
      snapshot.warnings.push(`regions[${index}] skipped: ${result}`);
      return;
    }
    if (seen.has(result.id)) {
      snapshot.warnings.push(`regions[${index}] skipped: duplicate id ${result.id}`);
      return;
    }
    seen.add(result.id);
    snapshot.regions.push(result);
  });
  return snapshot;
}

function normalizeRegion(r, snapshot) {
  if (!r || typeof r !== "object") return "not an object";
  const provider = nonEmptyString(r.provider)?.toLowerCase();
  const region = nonEmptyString(r.region);
  const continent = nonEmptyString(r.continent);
  if (!provider) return "missing provider";
  if (!region) return "missing region";
  if (!continent) return "missing continent";
  const { lat, lon } = r;
  if (typeof lat !== "number" || !(lat >= -90 && lat <= 90)) return "lat out of range";
  if (typeof lon !== "number" || !(lon >= -180 && lon <= 180)) return "lon out of range";

  let intensity = null;
  let intensityProblem = null;
  if (r.intensity != null) {
    const parsed = normalizeIntensity(r.intensity, snapshot);
    if (typeof parsed === "string") intensityProblem = parsed;
    else intensity = parsed;
  }
  if (intensityProblem) {
    snapshot.warnings.push(`${provider}:${region} intensity ignored: ${intensityProblem}`);
  }
  const status = regionStatus(intensity, snapshot.signalType);
  const value = status === "ok" || status === "fallback" ? intensity.value : null;

  return {
    id: nonEmptyString(r.id) ?? `${provider}:${region}`,
    provider,
    region,
    displayName: nonEmptyString(r.display_name),
    city: nonEmptyString(r.city),
    country: nonEmptyString(r.country),
    continent,
    lat,
    lon,
    zones: normalizeZones(r.zones),
    lowConfidence: r.confidence === "low",
    note: nonEmptyString(r.note),
    annual: normalizeAnnual(r.annual),
    intensity,
    status,
    value,
    bin: value === null ? -1 : binIndex(value),
  };
}

function normalizeIntensity(i, snapshot) {
  if (typeof i !== "object") return "not an object";
  if (typeof i.value !== "number" || !Number.isFinite(i.value) || i.value < 0) return "value is not a non-negative number";
  if (!SIGNAL_TYPES.includes(i.signal_type)) return `unknown signal_type ${JSON.stringify(i.signal_type)}`;
  const datetime = parseTime(i.datetime);
  if (datetime === null) return "datetime is missing or invalid";
  const source = nonEmptyString(i.source);
  if (!source) return "missing source";
  if (!snapshot.sources[source]) snapshot.warnings.push(`source ${JSON.stringify(source)} is not described in sources`);
  return {
    value: i.value,
    signalType: i.signal_type,
    source,
    zone: nonEmptyString(i.zone),
    datetime,
    period: nonEmptyString(i.period),
    isEstimate: i.is_estimate === true || i.signal_type === "static_annual",
    estimationMethod: nonEmptyString(i.estimation_method),
    fallback: i.fallback === true,
    fallbackReason: nonEmptyString(i.fallback_reason),
    mix: normalizeMix(i.mix),
    usual: positiveNumber(i.usual),
    comparedWithUsual: COMPARISONS.includes(i.compared_with_usual) ? i.compared_with_usual : null,
  };
}

/** {"hydro": 86.3, …} → [["hydro", 86.3], …], largest first. */
function normalizeMix(raw) {
  if (!raw || typeof raw !== "object" || Array.isArray(raw)) return [];
  return Object.entries(raw)
    .filter(([, share]) => positiveNumber(share) !== null && share <= 100)
    .sort((a, b) => b[1] - a[1]);
}

function normalizeAnnual(raw) {
  const value = positiveNumber(raw?.value);
  return value === null ? null : { value, source: nonEmptyString(raw.source), period: nonEmptyString(raw.period) };
}

function normalizeSources(raw) {
  const out = {};
  if (!raw || typeof raw !== "object") return out;
  for (const [id, s] of Object.entries(raw)) {
    if (!s || typeof s !== "object") continue;
    out[id] = {
      id,
      name: nonEmptyString(s.name) ?? id,
      url: safeUrl(s.url),
      attribution: nonEmptyString(s.attribution),
      license: nonEmptyString(s.license),
      licenseUrl: safeUrl(s.license_url),
      expectedLagMs: (positiveNumber(s.expected_lag_minutes) ?? 0) * 60_000,
    };
  }
  return out;
}

function normalizeZones(raw) {
  const out = {};
  if (!raw || typeof raw !== "object") return out;
  for (const [k, v] of Object.entries(raw)) {
    const s = nonEmptyString(v);
    if (s) out[k] = s;
  }
  return out;
}

/** Only absolute http(s) links are allowed into href attributes. */
export function safeUrl(value) {
  if (typeof value !== "string") return null;
  try {
    const url = new URL(value);
    return url.protocol === "https:" || url.protocol === "http:" ? url.href : null;
  } catch {
    return null;
  }
}

function parseTime(value) {
  if (typeof value !== "string") return null;
  const t = Date.parse(value);
  return Number.isNaN(t) ? null : t;
}

function nonEmptyString(value) {
  return typeof value === "string" && value.trim() ? value.trim() : null;
}

function positiveNumber(value) {
  return typeof value === "number" && Number.isFinite(value) && value > 0 ? value : null;
}
