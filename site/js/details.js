// Region details, shared by the map popup and the expanded list row.
// All data strings go in through textContent, never innerHTML.

import { PROVIDERS, SIGNAL_LABELS } from "./config.js";
import { isReadingStale } from "./data.js";
import { formatDateTime, formatRelative, formatUnit, formatValue } from "./format.js";

const PROVIDER_NAMES = new Map(PROVIDERS.map((p) => [p.id, p.name]));

export function providerName(id) {
  return PROVIDER_NAMES.get(id) ?? id;
}

export function el(tag, className, text) {
  const node = document.createElement(tag);
  if (className) node.className = className;
  if (text != null) node.textContent = text;
  return node;
}

export function swatch(region, className = "swatch") {
  const s = el("span", `${className} ${markerClass(region)}`);
  s.setAttribute("aria-hidden", "true");
  return s;
}

export function markerClass(region) {
  if (region.status === "ok") return `bin-${region.bin}`;
  if (region.status === "fallback") return `bin-${region.bin} is-fallback`;
  return "is-nodata";
}

export function placeText(region) {
  const parts = [];
  if (region.displayName && region.displayName !== region.city) parts.push(region.displayName);
  if (region.city) parts.push(region.city);
  return parts.join(" · ");
}

/** Short labels that qualify a value. Never color alone: each has text. */
export function badges(region, ctx) {
  const out = [];
  const liveView = ctx.snapshot.signalType !== "static_annual";
  if (region.status === "nodata") out.push({ label: "No data", kind: "muted" });
  if (region.status === "incomparable") {
    out.push({ label: "Not comparable", kind: "muted", title: "Different signal type from the rest of the map" });
  }
  if (region.status === "fallback") {
    out.push({ label: "Annual avg", kind: "estimate", title: "Live data unavailable. Showing this grid's annual average." });
  } else if (region.intensity?.isEstimate && liveView) {
    out.push({ label: "Estimated", kind: "estimate", title: "The data source marks this value as estimated" });
  }
  if (isReadingStale(region, ctx.snapshot)) {
    out.push({
      label: "Stale",
      kind: "warning",
      title: `Reading is from ${formatRelative(region.intensity.datetime, ctx.now)}`,
    });
  }
  if (region.lowConfidence) {
    out.push({ label: "Approx. mapping", kind: "muted", title: region.note ?? "Location or grid zone mapping is uncertain" });
  }
  return out;
}

export function badgeList(items) {
  const wrap = el("span", "badges");
  for (const b of items) {
    const node = el("span", `badge badge-${b.kind}`);
    if (b.kind === "warning") node.append(el("span", "badge-icon", "!"));
    node.append(document.createTextNode(b.label));
    if (b.title) node.title = b.title;
    wrap.append(node);
  }
  return wrap;
}

function signalText(region, snapshot) {
  const i = region.intensity;
  if (!i) return "No reading available";
  const label = SIGNAL_LABELS[i.signalType] ?? i.signalType;
  if (i.signalType === "static_annual") {
    const year = i.period ? ` (${i.period})` : "";
    return region.status === "fallback" ? `${label}${year}, standing in for live data` : `${label}${year}`;
  }
  if (region.status === "incomparable") return `${label}, not comparable with the rest of this map`;
  return `${label}, live`;
}

function timeText(region, ctx) {
  const i = region.intensity;
  if (!i) return null;
  if (i.signalType === "static_annual") return i.period ? `Calendar year ${i.period}` : "Annual figure";
  return `${formatDateTime(i.datetime, ctx.now)} (${formatRelative(i.datetime, ctx.now)})`;
}

/**
 * @param ctx {{snapshot, now}}
 * @param options.header include the value and the region name (popup)
 */
export function buildDetails(region, ctx, { header = true } = {}) {
  const root = el("div", "details");
  const unit = formatUnit(ctx.snapshot.unit);

  if (header) {
    const title = el("p", "details-title");
    title.append(el("span", "code", region.region), document.createTextNode(` · ${providerName(region.provider)}`));
    root.append(title);
    if (region.displayName) root.append(el("p", "details-name", region.displayName));

    const valueLine = el("p", "details-value");
    valueLine.append(swatch(region));
    if (region.value !== null) {
      valueLine.append(el("strong", null, formatValue(region.value)), el("span", "unit", ` ${unit}`));
    } else if (region.status === "incomparable") {
      valueLine.append(el("strong", null, formatValue(region.intensity.value)), el("span", "unit", ` ${unit}`));
    } else {
      valueLine.append(el("strong", "no-value", "No data"));
    }
    root.append(valueLine);
    const b = badges(region, ctx);
    if (b.length) root.append(badgeList(b));
  }

  const dl = el("dl", "details-list");
  const row = (term, value) => {
    if (value == null || value === "") return;
    dl.append(el("dt", null, term));
    const dd = el("dd");
    if (value instanceof Node) dd.append(value);
    else dd.textContent = value;
    dl.append(dd);
  };
  const place = [region.city, region.country].filter(Boolean).join(", ");
  row("Location", place ? `${place} (approximate)` : null);
  row("Continent", region.continent);
  row("Grid zone", region.intensity?.zone ?? region.zones.electricitymaps ?? Object.values(region.zones)[0] ?? "Not mapped");
  row("Signal", signalText(region, ctx.snapshot));
  row("Data time", timeText(region, ctx));
  const source = region.intensity && ctx.snapshot.sources[region.intensity.source];
  if (source) {
    if (source.url) {
      const a = el("a", null, source.name);
      a.href = source.url;
      a.rel = "noopener";
      a.target = "_blank";
      row("Source", a);
    } else {
      row("Source", source.name);
    }
  } else if (region.intensity) {
    row("Source", region.intensity.source);
  }
  root.append(dl);

  const notes = [];
  const i = region.intensity;
  if (region.status === "fallback") {
    notes.push(i.fallbackReason ? `Annual average used: ${i.fallbackReason}` : "Annual average used because live data is unavailable.");
  } else if (i?.fallback && i.fallbackReason) {
    notes.push(`Backup source used: ${i.fallbackReason}`);
  }
  if (i?.isEstimate && i.signalType !== "static_annual") {
    notes.push(i.estimationMethod ? `Estimated by the source: ${i.estimationMethod}` : "The source marks this value as estimated.");
  }
  if (isReadingStale(region, ctx.snapshot)) {
    notes.push("This reading was already out of date at the last refresh, so it may not reflect the grid now.");
  }
  if (region.lowConfidence) notes.push(`Uncertain mapping: ${region.note ?? "location or grid zone may be wrong."}`);
  else if (region.note) notes.push(region.note);
  if (notes.length) {
    const ul = el("ul", "details-notes");
    for (const n of notes) ul.append(el("li", null, n));
    root.append(ul);
  }
  return root;
}
