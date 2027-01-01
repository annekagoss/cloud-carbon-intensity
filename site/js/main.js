// Page bootstrap: load latest.json, then wire filters, map, and list together.

import {
  DATA_URL,
  DOCS,
  NARROW_LIST_LIMIT,
  NARROW_QUERY,
  REPO_URL,
  SHEET_QUERY,
} from "./config.js";
import { DataError, hasLiveData, isSnapshotStale, normalizeSnapshot } from "./data.js";
import { buildDetails, el, providerName } from "./details.js";
import { isDefaultFilter, parseHash, toHash } from "./filters.js";
import { formatDateTime, formatRelative, formatUnit, formatValue } from "./format.js";
import { createList } from "./list.js";
import { createMap } from "./map.js";
import { applyFilters, continents as listContinents, providerIds, rankRegions } from "./rank.js";
import { BINS, binLabel } from "./scale.js";

const $ = (id) => document.getElementById(id);

const dom = {
  tagline: $("tagline"),
  updated: $("updated"),
  notices: $("notices"),
  providerOptions: $("provider-options"),
  continent: $("continent"),
  liveFilter: $("live-filter"),
  liveOnly: $("live-only"),
  count: $("count"),
  reset: $("reset"),
  map: $("map"),
  mapPanel: $("map-panel"),
  mapDetails: $("map-details"),
  legend: $("legend"),
  rankTitle: $("rank-title"),
  rankSub: $("rank-sub"),
  rankList: $("rank-list"),
  unranked: $("unranked"),
  showAll: $("show-all"),
  credits: $("credits"),
  docLinks: $("doc-links"),
};

const app = {
  snapshot: null,
  providers: [],
  continents: [],
  state: null,
  now: Date.now(),
  mapCtl: null,
  list: null,
  sheetOpen: false, // details panel under the map (narrow screens, map selections only)
};

renderDocLinks();
main().catch((err) => {
  console.error(err);
  showFatal(err);
});

async function main() {
  const snapshot = await loadSnapshot();
  app.snapshot = snapshot;
  for (const w of snapshot.warnings) console.warn(`latest.json: ${w}`);

  app.providers = providerIds(snapshot.regions);
  app.continents = listContinents(snapshot.regions);
  app.state = parseHash(location.hash, {
    providers: app.providers,
    continents: app.continents,
    regionIds: new Set(snapshot.regions.map((r) => r.id)),
  });

  renderHeadings();
  renderFilters();
  renderLegend();
  renderCredits();

  app.list = createList({
    listEl: dom.rankList,
    unrankedEl: dom.unranked,
    showAllButton: dom.showAll,
    onSelect: (id) => select(id, { from: "list" }),
    onHover: (id) => app.mapCtl?.highlight(id),
    onShowOnMap: (id) => select(id, { from: "show-on-map" }),
    onShowAll: () => renderList(),
  });

  update({ fit: false });
  tick();
  setInterval(tick, 60_000);
  window.matchMedia(NARROW_QUERY).addEventListener("change", () => renderList());
  window.addEventListener("hashchange", onHashChange);

  try {
    app.mapCtl = await createMap(dom.map, {
      onSelect: (id) => select(id, { from: "map" }),
      buildPopup: (region) => buildDetails(region, ctx()),
      describe: tooltipContent,
      fitPadding,
    });
  } catch (err) {
    console.error(err);
    showMapUnavailable();
    return;
  }
  app.mapCtl.setRegions(snapshot.regions);
  app.mapCtl.setVisible(new Set(filtered().map((r) => r.id)));
  app.mapCtl.fitTo(app.state.continent || app.state.liveOnly ? filtered() : snapshot.regions, { animate: false });
  if (app.state.region) {
    app.sheetOpen = true;
    app.mapCtl.select(app.state.region, { fly: true, popup: !useSheet() });
  }
  renderSheet();
  window.matchMedia(SHEET_QUERY).addEventListener("change", () => {
    if (app.state.region) app.mapCtl.select(app.state.region, { popup: !useSheet() });
    renderSheet();
  });
  dom.map.dataset.ready = "true";
}

async function loadSnapshot() {
  let response;
  try {
    response = await fetch(DATA_URL, { cache: "no-cache" });
  } catch (err) {
    throw new DataError(`The data file couldn't be downloaded (${err.message}).`);
  }
  if (!response.ok) throw new DataError(`The data file couldn't be downloaded (HTTP ${response.status}).`);
  let raw;
  try {
    raw = await response.json();
  } catch {
    throw new DataError("The data file isn't valid JSON.");
  }
  return normalizeSnapshot(raw);
}

function ctx() {
  return { snapshot: app.snapshot, now: app.now, unitLabel: formatUnit(app.snapshot.unit) };
}

function filtered() {
  return applyFilters(app.snapshot.regions, app.state);
}

// --- state changes -------------------------------------------------------

function update({ fit = true } = {}) {
  const regions = filtered();
  if (app.state.region && !regions.some((r) => r.id === app.state.region)) {
    app.state.region = "";
    app.mapCtl?.select("");
    renderSheet();
  }
  renderList();
  dom.count.textContent = `Showing ${regions.length} of ${app.snapshot.regions.length} regions`;
  dom.reset.hidden = isDefaultFilter(app.state, app.providers);
  syncFilterControls();
  writeHash();
  if (app.mapCtl) {
    app.mapCtl.setVisible(new Set(regions.map((r) => r.id)));
    if (fit) app.mapCtl.fitTo(regions.length ? regions : app.snapshot.regions);
  }
}

function renderList() {
  const narrow = window.matchMedia(NARROW_QUERY).matches;
  app.list.render(rankRegions(filtered()), ctx(), { limit: narrow ? NARROW_LIST_LIMIT : Infinity });
  app.list.setSelected(app.state.region);
}

function select(id, { from }) {
  if (id === app.state.region && from !== "show-on-map") {
    if (from === "map") app.mapCtl?.select(id, { popup: !useSheet() });
    return;
  }
  app.state.region = id;
  // Only map selections open the panel under the map; opening it from the
  // list would shift the list the visitor is reading.
  app.sheetOpen = Boolean(id) && from !== "list";
  writeHash();
  app.list.setSelected(id, { scroll: from === "map" });
  renderSheet();
  if (!app.mapCtl) return;
  if (!id) {
    app.mapCtl.select("");
    return;
  }
  const popup = !useSheet();
  if (from === "show-on-map") {
    if (!inViewport(dom.mapPanel)) dom.mapPanel.scrollIntoView({ behavior: reducedMotion() ? "auto" : "smooth", block: "start" });
    app.mapCtl.select(id, { fly: true, popup });
  } else if (from === "list") {
    // Follow along on the map only when it's on screen (side-by-side layout).
    const visible = inViewport(dom.mapPanel);
    app.mapCtl.select(id, { fly: visible, popup: visible && popup });
  } else {
    app.mapCtl.select(id, { popup });
  }
}

function useSheet() {
  return window.matchMedia(SHEET_QUERY).matches;
}

// On narrow screens the selected region's details sit under the map.
function renderSheet() {
  const region = app.state.region && app.snapshot.regions.find((r) => r.id === app.state.region);
  const show = Boolean(region && app.sheetOpen && app.mapCtl && useSheet());
  dom.mapDetails.hidden = !show;
  if (!show) {
    dom.mapDetails.replaceChildren();
    return;
  }
  const close = el("button", "map-details-close", "×");
  close.type = "button";
  close.setAttribute("aria-label", "Close details");
  close.addEventListener("click", () => select("", { from: "map" }));
  dom.mapDetails.replaceChildren(close, buildDetails(region, ctx()));
}

function onHashChange() {
  const next = parseHash(location.hash, {
    providers: app.providers,
    continents: app.continents,
    regionIds: new Set(app.snapshot.regions.map((r) => r.id)),
  });
  const filtersChanged =
    next.continent !== app.state.continent ||
    next.liveOnly !== app.state.liveOnly ||
    next.providers.join() !== app.state.providers.join();
  const regionChanged = next.region !== app.state.region;
  app.state = { ...next, region: app.state.region };
  if (filtersChanged) update();
  if (regionChanged) select(next.region, { from: "show-on-map" });
}

function writeHash() {
  const hash = toHash(app.state, app.providers);
  if (hash !== location.hash && !(hash === "" && location.hash === "")) {
    history.replaceState(null, "", hash || `${location.pathname}${location.search}`);
  }
}

function tick() {
  app.now = Date.now();
  renderStatus();
  renderNotices();
  renderList();
  renderSheet();
  app.mapCtl?.refreshPopup();
}

// --- rendering -------------------------------------------------------------

function renderHeadings() {
  const s = app.snapshot.signalType;
  const providers = app.providers.map(providerName);
  const who = providers.length > 1 ? `${providers.slice(0, -1).join(", ")} and ${providers.at(-1)}` : providers[0];
  const what = {
    average: "Live carbon intensity",
    marginal: "Live marginal emissions",
    static_annual: "Annual average carbon intensity",
  }[s];
  dom.tagline.textContent = `${what} of the electricity grid behind each public ${who} cloud region.`;
  dom.rankTitle.textContent = s === "static_annual" ? "Cleanest regions by annual average" : "Cleanest regions right now";
  dom.rankSub.textContent = `${formatUnit(app.snapshot.unit)}, lowest first.`;
}

function renderStatus() {
  const s = app.snapshot;
  const stale = isSnapshotStale(s, app.now);
  let pill;
  if (s.isSample) pill = { kind: "info", label: "Sample data" };
  else if (stale) pill = { kind: "warning", label: "Out of date" };
  else if (s.signalType === "static_annual") pill = { kind: "info", label: "Annual averages" };
  else pill = { kind: "good", label: "Live" };

  const pillEl = el("span", `status-pill status-${pill.kind}`);
  pillEl.append(el("span", "status-icon"), document.createTextNode(pill.label));
  const time = el("time", null, formatDateTime(s.generatedAt, app.now));
  time.dateTime = new Date(s.generatedAt).toISOString();
  const text = el("span", "updated-text");
  text.append("Updated ", time, ` · ${formatRelative(s.generatedAt, app.now)}`);
  dom.updated.replaceChildren(pillEl, text);
}

function renderNotices() {
  const s = app.snapshot;
  const notices = [];
  if (s.isSample) {
    notices.push({
      kind: "info",
      title: "Sample data.",
      body: "These numbers are made up to test this page. They are not real measurements, and the region list is not yet verified.",
    });
  }
  if (isSnapshotStale(s, app.now)) {
    notices.push({
      kind: "warning",
      title: "Data is out of date.",
      body: `The last successful refresh was ${formatRelative(s.generatedAt, app.now)} (${formatDateTime(s.generatedAt, app.now)}). Values may not reflect the grid right now.`,
    });
  }
  if (s.signalType === "static_annual") {
    notices.push({
      kind: "info",
      title: "Annual averages, not live data.",
      body: "Each region shows its grid's average for a recent year. At any given hour the real value can be much higher or lower.",
    });
  }
  if (s.notice) notices.push({ kind: "info", title: s.signalType === "static_annual" ? "Comparing regions." : "Live where available.", body: s.notice });
  dom.notices.replaceChildren(...notices.map(notice));
}

function notice({ kind, title, body }) {
  const n = el("div", `notice notice-${kind}`);
  n.setAttribute("role", kind === "error" ? "alert" : "status");
  n.append(el("span", "status-icon"), el("strong", null, title), document.createTextNode(` ${body}`));
  return n;
}

function renderFilters() {
  dom.providerOptions.replaceChildren(
    ...app.providers.map((id) => {
      const label = el("label", "chip");
      const input = el("input");
      input.type = "checkbox";
      input.name = "provider";
      input.value = id;
      input.addEventListener("change", () => {
        app.state.providers = app.providers.filter((p) =>
          p === id ? input.checked : app.state.providers.includes(p),
        );
        update();
      });
      label.append(input, el("span", null, providerName(id)));
      return label;
    }),
  );

  const all = el("option", null, "All continents");
  all.value = "";
  dom.continent.replaceChildren(
    all,
    ...app.continents.map((c) => {
      const o = el("option", null, c);
      o.value = c;
      return o;
    }),
  );
  dom.continent.addEventListener("change", () => {
    app.state.continent = dom.continent.value;
    update();
  });
  // Only useful when the snapshot mixes live readings and annual averages.
  const { regions } = app.snapshot;
  const mixed = regions.some(hasLiveData) && regions.some((r) => r.status === "fallback");
  dom.liveFilter.hidden = !mixed;
  if (!mixed) app.state.liveOnly = false;
  dom.liveOnly.addEventListener("change", () => {
    app.state.liveOnly = dom.liveOnly.checked;
    update();
  });
  dom.reset.addEventListener("click", () => {
    app.state.providers = [...app.providers];
    app.state.continent = "";
    app.state.liveOnly = false;
    update();
  });
}

function syncFilterControls() {
  for (const input of dom.providerOptions.querySelectorAll("input")) {
    input.checked = app.state.providers.includes(input.value);
  }
  dom.continent.value = app.state.continent;
  dom.liveOnly.checked = app.state.liveOnly;
}

function renderLegend() {
  const s = app.snapshot;
  const title = el("p", "legend-title");
  title.append(el("strong", null, formatUnit(s.unit)), document.createTextNode(" · lower is cleaner"));

  const ramp = el("ol", "legend-ramp");
  ramp.setAttribute("aria-label", "Color classes");
  BINS.forEach((bin, i) => {
    const li = el("li");
    const sw = el("span", `legend-swatch bin-${i}`);
    sw.setAttribute("aria-hidden", "true");
    const tick = el("span", "legend-tick", i === BINS.length - 1 ? `${bin.min}+` : String(bin.min));
    tick.setAttribute("aria-hidden", "true");
    li.append(sw, tick, el("span", "visually-hidden", binLabel(i)));
    ramp.append(li);
  });

  const key = el("ul", "legend-key");
  const item = (cls, text) => {
    const li = el("li");
    const k = el("span", `legend-mark ${cls}`);
    k.setAttribute("aria-hidden", "true");
    li.append(k, document.createTextNode(text));
    key.append(li);
  };
  const live = s.signalType !== "static_annual";
  item("bin-3", live ? "Live reading" : "Annual average");
  if (live && s.regions.some((r) => r.status === "fallback")) item("bin-3 is-fallback", "Annual average (no live data)");
  if (s.regions.some((r) => r.status === "nodata" || r.status === "incomparable")) item("is-nodata", "No comparable data");

  dom.legend.replaceChildren(title, ramp, key);
}

function renderCredits() {
  const used = new Set(app.snapshot.regions.map((r) => r.intensity?.source).filter(Boolean));
  const items = [...used]
    .map((id) => app.snapshot.sources[id] ?? { id, name: id })
    .map((src) => {
      const li = el("li");
      if (src.url) {
        const a = el("a", null, src.name);
        a.href = src.url;
        a.rel = "noopener";
        li.append(a);
      } else {
        li.append(src.name);
      }
      if (src.attribution) li.append(` — ${src.attribution}`);
      if (src.license) {
        li.append(" License: ");
        if (src.licenseUrl) {
          const a = el("a", null, src.license);
          a.href = src.licenseUrl;
          a.rel = "noopener";
          li.append(a);
        } else {
          li.append(src.license);
        }
        li.append(".");
      }
      return li;
    });
  dom.credits.replaceChildren(...items);
}

function renderDocLinks() {
  const links = [
    ["Methodology", DOCS.methodology],
    ["Data sources", DOCS.dataSources],
    ["Source code on GitHub", REPO_URL],
  ];
  dom.docLinks.replaceChildren(
    ...links.map(([text, href]) => {
      const li = el("li");
      const a = el("a", null, text);
      a.href = href;
      li.append(a);
      return li;
    }),
  );
}

// Keep fitted regions clear of the map controls and the legend overlay.
function fitPadding() {
  const overlay = getComputedStyle(dom.legend).position === "absolute";
  const legend = overlay ? dom.legend.offsetHeight + 20 : 0;
  return { top: 36, right: 52, bottom: 28 + legend, left: 36 };
}

function tooltipContent(region) {
  const value = el("strong", null, region.value !== null ? formatValue(region.value) : "No data");
  const unit = region.value !== null ? el("span", "unit", ` ${formatUnit(app.snapshot.unit)}`) : "";
  const name = el("span", "tooltip-name");
  name.append(el("span", "code", region.region), ` · ${providerName(region.provider)}`);
  const line = el("span", "tooltip-value");
  line.append(value, unit);
  if (region.status === "fallback") line.append(el("span", "tooltip-note", " annual avg"));
  return [line, name];
}

function showMapUnavailable() {
  const msg = el("div", "map-message");
  msg.append(
    el("strong", null, "The map couldn't load in this browser."),
    document.createTextNode(" The ranked list has the same data."),
  );
  dom.map.replaceChildren(msg);
  dom.map.dataset.ready = "error";
}

function showFatal(err) {
  const message = err instanceof DataError ? err.message : "Something went wrong while loading the page.";
  dom.notices.replaceChildren(
    notice({ kind: "error", title: "Couldn't load the data.", body: `${message} Try reloading the page.` }),
  );
  dom.updated.replaceChildren(el("span", "updated-text", "No data"));
  dom.rankList.replaceChildren(el("li", "rank-empty", "No data to show."));
  dom.map.dataset.ready = "error";
}

function inViewport(node) {
  const r = node.getBoundingClientRect();
  const visible = Math.min(r.bottom, window.innerHeight) - Math.max(r.top, 0);
  return visible > Math.min(r.height, window.innerHeight) * 0.5;
}

function reducedMotion() {
  return window.matchMedia("(prefers-reduced-motion: reduce)").matches;
}
