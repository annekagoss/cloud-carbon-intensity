// Filter and selection state, kept in the URL hash so views can be shared:
//   #provider=aws,gcp&continent=Europe&live=1&region=aws:eu-north-1
// Parameters at their default (all providers, all continents, nothing
// selected) are left out.

export function defaultState(allProviders) {
  return { providers: [...allProviders], continent: "", liveOnly: false, region: "" };
}

export function parseHash(hash, { providers: allProviders, continents, regionIds }) {
  const state = defaultState(allProviders);
  const params = new URLSearchParams(String(hash || "").replace(/^#/, ""));
  if (params.has("provider")) {
    const wanted = new Set(params.get("provider").split(",").map((s) => s.trim().toLowerCase()));
    state.providers = allProviders.filter((p) => wanted.has(p));
  }
  const continent = params.get("continent");
  if (continent && continents.includes(continent)) state.continent = continent;
  if (params.get("live") === "1") state.liveOnly = true;
  const region = params.get("region");
  if (region && regionIds.has(region)) state.region = region;
  return state;
}

export function toHash(state, allProviders) {
  const params = new URLSearchParams();
  const all = state.providers.length === allProviders.length && allProviders.every((p) => state.providers.includes(p));
  if (!all) params.set("provider", allProviders.filter((p) => state.providers.includes(p)).join(","));
  if (state.continent) params.set("continent", state.continent);
  if (state.liveOnly) params.set("live", "1");
  if (state.region) params.set("region", state.region);
  const s = params.toString().replace(/%2C/gi, ",").replace(/%3A/gi, ":");
  return s ? `#${s}` : "";
}

export function isDefaultFilter(state, allProviders) {
  return state.continent === "" && !state.liveOnly && state.providers.length === allProviders.length;
}
