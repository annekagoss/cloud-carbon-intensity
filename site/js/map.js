// The map: MapLibre GL with one HTML marker per region.
//
// Markers are HTML rather than a WebGL layer so they can be real buttons and
// so layout.js can nudge co-located markers apart in screen pixels. Each
// marker element sits at the region's true location; the visible dot is
// offset from there, with a thin leader line back to the true location.

import {
  BASEMAP_STYLES,
  BASEMAP_TIMEOUT_MS,
  FALLBACK_BASEMAP_URL,
} from "./config.js";
import { el, markerClass, providerName } from "./details.js";
import { layoutMarkers } from "./layout.js";

// Marker sizes (px). Below COMPACT_ZOOM the whole world is on screen and
// markers shrink so continents don't turn into one big blob.
const COMPACT_ZOOM = 1.5;
const SIZES = {
  normal: { minDist: 18, radius: 7 }, // 14px dot + 4px gap
  compact: { minDist: 12, radius: 5 }, // 10px dot + 2px gap
};
const WORLD = [[-160, -50], [180, 70]];

export class MapUnavailableError extends Error {}

function prefersDark() {
  const forced = document.documentElement.dataset.theme;
  if (forced === "dark" || forced === "light") return forced === "dark";
  return window.matchMedia("(prefers-color-scheme: dark)").matches;
}

function reducedMotion() {
  return window.matchMedia("(prefers-reduced-motion: reduce)").matches;
}

function cssVar(name) {
  return getComputedStyle(document.documentElement).getPropertyValue(name).trim();
}

// Shown when the vector basemap can't be reached: land and borders from
// Natural Earth 1:110m, bundled with the site.
function fallbackStyle() {
  return {
    version: 8,
    sources: {
      ne: {
        type: "geojson",
        data: new URL(FALLBACK_BASEMAP_URL, document.baseURI).href,
        attribution: '<a href="https://www.naturalearthdata.com/">Natural Earth</a>',
      },
    },
    layers: [
      { id: "water", type: "background", paint: { "background-color": cssVar("--map-water") } },
      {
        id: "land",
        type: "fill",
        source: "ne",
        filter: ["==", ["get", "kind"], "land"],
        paint: { "fill-color": cssVar("--map-land") },
      },
      {
        id: "borders",
        type: "line",
        source: "ne",
        filter: ["==", ["get", "kind"], "border"],
        paint: { "line-color": cssVar("--map-border"), "line-width": 0.6 },
      },
    ],
  };
}

export async function createMap(container, { onSelect, buildPopup, describe, fitPadding }) {
  let maplibregl;
  try {
    maplibregl = await import("../vendor/maplibre-gl/maplibre-gl.mjs");
  } catch (err) {
    throw new MapUnavailableError(`Map library failed to load: ${err.message}`);
  }

  let map;
  try {
    map = new maplibregl.Map({
      container,
      style: BASEMAP_STYLES[prefersDark() ? "dark" : "light"],
      bounds: WORLD,
      fitBoundsOptions: { padding: 8 },
      renderWorldCopies: false,
      minZoom: -1,
      maxZoom: 9,
      dragRotate: false,
      pitchWithRotate: false,
      touchPitch: false,
      // On touch screens a one-finger drag scrolls the page; two fingers move the map.
      cooperativeGestures: window.matchMedia("(pointer: coarse)").matches,
      attributionControl: { compact: true },
    });
  } catch (err) {
    throw new MapUnavailableError(`Map could not start (WebGL may be unavailable): ${err.message}`);
  }
  map.touchZoomRotate.disableRotation();
  map.keyboard.disableRotation();
  map.addControl(new maplibregl.NavigationControl({ showCompass: false }), "top-right");

  // --- basemap, with fallback ------------------------------------------------
  let basemap = "remote";
  let tileErrors = 0;
  let tilesLoaded = false;
  const useFallback = (reason) => {
    if (basemap === "fallback") return;
    basemap = "fallback";
    console.warn(`Basemap unavailable (${reason}); using the bundled outline map.`);
    map.setStyle(fallbackStyle());
    container.dataset.basemap = "fallback";
  };
  const timer = setTimeout(() => {
    if (!tilesLoaded) useFallback("timed out");
  }, BASEMAP_TIMEOUT_MS);
  map.on("error", (e) => {
    if (basemap === "fallback") return;
    if (!map.isStyleLoaded() && !e.sourceId) useFallback(e.error?.message ?? "style failed to load");
    else if (e.sourceId && !tilesLoaded && ++tileErrors >= 3) useFallback("tiles failed to load");
  });
  map.on("sourcedata", (e) => {
    if (basemap === "remote" && e.tile && !tilesLoaded) {
      tilesLoaded = true;
      clearTimeout(timer);
    }
  });
  window.matchMedia("(prefers-color-scheme: dark)").addEventListener("change", () => {
    // CSS variables switch first; read them on the next frame.
    requestAnimationFrame(() => map.setStyle(basemap === "fallback" ? fallbackStyle() : BASEMAP_STYLES[prefersDark() ? "dark" : "light"]));
  });

  // --- markers -----------------------------------------------------------------
  const markers = new Map(); // id → { marker, root, dot, leader, region, offset, visible }
  let selectedId = "";
  let popup = null;

  const tooltip = el("div", "map-tooltip");
  tooltip.setAttribute("role", "presentation");
  tooltip.hidden = true;
  container.append(tooltip);

  let size = SIZES.normal;

  function showTooltip(m) {
    const p = map.project([m.region.lon, m.region.lat]);
    tooltip.replaceChildren(...describe(m.region));
    tooltip.style.transform = `translate(${Math.round(p.x + m.offset.dx)}px, ${Math.round(p.y + m.offset.dy - size.radius - 8)}px) translate(-50%, -100%)`;
    tooltip.hidden = false;
  }
  const hideTooltip = () => (tooltip.hidden = true);

  function setRegions(regions) {
    for (const m of markers.values()) m.marker.remove();
    markers.clear();
    for (const region of regions) {
      const root = el("div", "mk");
      const leader = el("span", "mk-leader");
      const anchor = el("span", "mk-anchor");
      const dot = el("button", `mk-dot ${markerClass(region)}`);
      dot.type = "button";
      dot.tabIndex = -1; // the ranked list is the keyboard route to every region
      dot.setAttribute("aria-label", `${region.region}, ${providerName(region.provider)}`);
      dot.dataset.id = region.id;
      root.append(leader, anchor, dot);
      // Subpixel positioning keeps true spacing; rounding could pull neighbors ~1px closer.
      const marker = new maplibregl.Marker({ element: root, anchor: "center", subpixelPositioning: true })
        .setLngLat([region.lon, region.lat])
        .addTo(map);
      const m = { marker, root, dot, leader, region, offset: { dx: 0, dy: 0 }, visible: true };
      dot.addEventListener("click", (e) => {
        e.stopPropagation();
        onSelect(region.id, { source: "map" });
      });
      dot.addEventListener("pointerenter", () => {
        dot.classList.add("is-hover");
        showTooltip(m);
      });
      dot.addEventListener("pointerleave", () => {
        dot.classList.remove("is-hover");
        hideTooltip();
      });
      markers.set(region.id, m);
    }
    // Place new markers directly; only later layout changes animate.
    container.classList.add("no-transition");
    relayout();
    requestAnimationFrame(() => requestAnimationFrame(() => container.classList.remove("no-transition")));
  }

  function setVisible(ids) {
    for (const [id, m] of markers) {
      m.visible = ids.has(id);
      m.root.hidden = !m.visible;
    }
    if (popup && !ids.has(selectedId)) closePopup();
    relayout();
  }

  function relayout() {
    const compact = map.getZoom() < COMPACT_ZOOM;
    size = compact ? SIZES.compact : SIZES.normal;
    container.classList.toggle("is-compact", compact);
    const visible = [...markers.values()].filter((m) => m.visible);
    const points = visible.map((m) => {
      const p = map.project([m.region.lon, m.region.lat]);
      return { id: m.region.id, x: p.x, y: p.y };
    });
    const offsets = layoutMarkers(points, { minDist: size.minDist });
    for (const m of visible) {
      const o = offsets.get(m.region.id);
      m.offset = o;
      m.dot.style.transform = `translate(${o.dx.toFixed(1)}px, ${o.dy.toFixed(1)}px)`;
      const len = Math.hypot(o.dx, o.dy);
      const showLeader = len > size.radius + 1;
      m.root.classList.toggle("is-displaced", showLeader);
      if (showLeader) {
        m.leader.style.width = `${(len - size.radius).toFixed(1)}px`;
        m.leader.style.transform = `rotate(${Math.atan2(o.dy, o.dx).toFixed(4)}rad)`;
      }
    }
    if (popup && markers.has(selectedId)) popup.setOffset(popupOffset(markers.get(selectedId).offset));
  }

  let frame = 0;
  const scheduleRelayout = () => {
    if (frame) return;
    frame = requestAnimationFrame(() => {
      frame = 0;
      relayout();
    });
  };
  map.on("zoom", scheduleRelayout);
  map.on("resize", scheduleRelayout);
  map.on("movestart", hideTooltip);
  // Follow the zoom frame by frame; transitions would make the dots lag.
  map.on("zoomstart", () => container.classList.add("no-transition"));
  map.on("zoomend", () => {
    container.classList.remove("no-transition");
    relayout();
  });

  // --- popup & selection ---------------------------------------------------
  function popupOffset({ dx, dy }) {
    const r = size.radius + 4;
    return {
      center: [dx, dy],
      top: [dx, dy + r],
      bottom: [dx, dy - r],
      left: [dx + r, dy],
      right: [dx - r, dy],
      "top-left": [dx + r * 0.7, dy + r * 0.7],
      "top-right": [dx - r * 0.7, dy + r * 0.7],
      "bottom-left": [dx + r * 0.7, dy - r * 0.7],
      "bottom-right": [dx - r * 0.7, dy - r * 0.7],
    };
  }

  function closePopup() {
    if (!popup) return;
    const p = popup;
    popup = null;
    p.remove();
  }

  function openPopup(m) {
    closePopup();
    const p = new maplibregl.Popup({
      closeButton: true,
      closeOnClick: false,
      maxWidth: "300px",
      offset: popupOffset(m.offset),
      className: "region-popup",
      focusAfterOpen: false,
    })
      .setLngLat([m.region.lon, m.region.lat])
      .setDOMContent(buildPopup(m.region))
      .addTo(map);
    p.on("close", () => {
      if (popup === p) {
        popup = null;
        onSelect("", { source: "popup" });
      }
    });
    popup = p;
  }

  // Clicking empty map clears the selection (marker clicks stop propagation).
  map.on("click", () => {
    if (selectedId) onSelect("", { source: "map" });
  });

  function select(id, { fly = false, popup: withPopup = true } = {}) {
    if (selectedId && markers.has(selectedId)) {
      const prev = markers.get(selectedId);
      prev.root.classList.remove("is-selected");
      prev.dot.classList.remove("is-selected");
    }
    selectedId = id;
    const m = markers.get(id);
    if (!m || !m.visible) {
      closePopup();
      return;
    }
    m.root.classList.add("is-selected");
    m.dot.classList.add("is-selected");
    if (fly) {
      const zoom = Math.max(map.getZoom(), 4);
      const target = { center: [m.region.lon, m.region.lat], zoom };
      if (reducedMotion()) map.jumpTo(target);
      else map.easeTo({ ...target, duration: 700 });
    }
    if (withPopup) openPopup(m);
    else closePopup();
  }

  function highlight(id) {
    for (const m of markers.values()) m.dot.classList.toggle("is-hover", m.region.id === id);
  }

  function fitTo(regions, { animate = true } = {}) {
    if (!regions.length) return;
    let [w, s, e, n] = [180, 90, -180, -90];
    for (const r of regions) {
      w = Math.min(w, r.lon);
      e = Math.max(e, r.lon);
      s = Math.min(s, r.lat);
      n = Math.max(n, r.lat);
    }
    const pad = 2;
    map.fitBounds(
      [[Math.max(-180, w - pad), Math.max(-85, s - pad)], [Math.min(180, e + pad), Math.min(85, n + pad)]],
      { padding: fitPadding(), maxZoom: 5, duration: animate && !reducedMotion() ? 600 : 0 },
    );
  }

  function refreshPopup() {
    if (popup && markers.has(selectedId)) popup.setDOMContent(buildPopup(markers.get(selectedId).region));
  }

  document.addEventListener("keydown", (e) => {
    if (e.key === "Escape" && selectedId) onSelect("", { source: "map" });
  });

  return {
    map,
    setRegions,
    setVisible,
    select,
    highlight,
    fitTo,
    refreshPopup,
  };
}
