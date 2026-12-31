// Filtering and ranking. Pure functions, unit tested in Node.

import { PROVIDERS } from "./config.js";
import { hasLiveData, isRanked } from "./data.js";

const PROVIDER_ORDER = new Map(PROVIDERS.map((p, i) => [p.id, i]));

export function providerOrder(id) {
  return PROVIDER_ORDER.get(id) ?? PROVIDERS.length;
}

/** Provider ids present in the data, known providers first. */
export function providerIds(regions) {
  return [...new Set(regions.map((r) => r.provider))].sort(
    (a, b) => providerOrder(a) - providerOrder(b) || a.localeCompare(b),
  );
}

export function continents(regions) {
  return [...new Set(regions.map((r) => r.continent))].sort((a, b) => a.localeCompare(b));
}

/**
 * @param filters {{providers: string[], continent: string, liveOnly?: boolean}} — `providers` is
 *   the selected set; `continent` is "" for all; `liveOnly` drops regions
 *   without a live reading.
 */
export function applyFilters(regions, filters) {
  const providers = new Set(filters.providers);
  return regions.filter(
    (r) =>
      providers.has(r.provider) &&
      (!filters.continent || r.continent === filters.continent) &&
      (!filters.liveOnly || hasLiveData(r)),
  );
}

function byProviderThenCode(a, b) {
  return providerOrder(a.provider) - providerOrder(b.provider) || a.region.localeCompare(b.region);
}

/**
 * Sorts regions cleanest first. Regions with equal displayed (rounded)
 * values share a rank (1, 2, 2, 4), because many regions sit on the same
 * grid zone and get the exact same number.
 *
 * @returns {{ranked: {region, rank}[], unranked: object[]}}
 */
export function rankRegions(regions) {
  const rankable = regions.filter(isRanked);
  const unranked = regions.filter((r) => !isRanked(r)).sort(byProviderThenCode);
  rankable.sort((a, b) => a.value - b.value || byProviderThenCode(a, b));
  const ranked = [];
  rankable.forEach((region, i) => {
    const prev = ranked[i - 1];
    const rank = prev && Math.round(prev.region.value) === Math.round(region.value) ? prev.rank : i + 1;
    ranked.push({ region, rank });
  });
  return { ranked, unranked };
}
