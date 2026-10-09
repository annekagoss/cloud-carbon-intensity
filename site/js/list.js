// The ranked list: the page's main decision tool and the accessible,
// non-visual equivalent of the map. Every value on the map is here as text.

import { badgeList, badges, buildDetails, el, placeText, providerName, swatch } from "./details.js";
import { formatValue } from "./format.js";

export function createList({ listEl, unrankedEl, showAllButton, onSelect, onHover, onShowOnMap, onShowAll }) {
  const expanded = new Set();
  let selectedId = "";
  let ctx = null;
  let showAll = false;

  function row(region, rank) {
    const li = el("li", "rank-row");
    li.dataset.id = region.id;
    if (region.id === selectedId) li.classList.add("is-selected");

    const button = el("button", "rank-button");
    button.type = "button";
    const detailsId = `details-${cssId(region.id)}`;
    button.setAttribute("aria-controls", detailsId);
    button.setAttribute("aria-expanded", String(expanded.has(region.id)));

    button.append(el("span", "rank-num", rank == null ? "–" : String(rank)));
    button.append(swatch(region, "rank-swatch"));
    const value = el("span", "rank-value");
    if (region.value !== null) value.append(el("strong", null, formatValue(region.value)));
    else value.append(el("span", "no-value", "—"));
    button.append(value);

    const main = el("span", "rank-main");
    const first = el("span", "rank-first");
    first.append(el("span", "code", region.region), el("span", "rank-provider", providerName(region.provider)));
    main.append(first, el("span", "rank-place", placeText(region)));
    const b = badges(region, ctx);
    if (b.length) main.append(badgeList(b));
    button.append(main);
    button.append(el("span", "chevron"));
    button.setAttribute("aria-label", ariaLabel(region, rank, b));

    button.addEventListener("click", () => {
      const open = !expanded.has(region.id);
      if (open) expanded.add(region.id);
      else expanded.delete(region.id);
      button.setAttribute("aria-expanded", String(open));
      panel.hidden = !open;
      if (open) fillPanel();
      if (open) onSelect(region.id, { source: "list" });
      else if (selectedId === region.id) onSelect("", { source: "list" });
    });
    button.addEventListener("pointerenter", () => onHover(region.id));
    button.addEventListener("pointerleave", () => onHover(""));

    const panel = el("div", "rank-details");
    panel.id = detailsId;
    panel.hidden = !expanded.has(region.id);
    const fillPanel = () => {
      panel.replaceChildren(buildDetails(region, ctx, { header: false }));
      const show = el("button", "link-button show-on-map", "Show on map");
      show.type = "button";
      show.addEventListener("click", () => onShowOnMap(region.id));
      panel.append(show);
    };
    if (!panel.hidden) fillPanel();

    li.append(button, panel);
    return li;
  }

  function ariaLabel(region, rank, b) {
    const value = region.value !== null ? `${formatValue(region.value)} ${ctx.unitLabel}` : "no comparable value";
    const parts = [
      rank == null ? "Not ranked" : `Rank ${rank}`,
      `${region.region}, ${providerName(region.provider)}`,
      placeText(region),
      value,
      ...b.map((x) => x.label),
    ];
    return parts.filter(Boolean).join(". ");
  }

  function render({ ranked, unranked }, context, { limit = Infinity } = {}) {
    ctx = context;
    // Re-rendering replaces the rows; keep keyboard focus where it was.
    const focused = document.activeElement?.closest?.(".rank-row");
    const focusedId = focused && (listEl.contains(focused) || unrankedEl.contains(focused)) ? focused.dataset.id : null;
    const focusedShowOnMap = Boolean(document.activeElement?.classList?.contains("show-on-map"));
    const visible = showAll ? ranked : ranked.slice(0, limit);
    listEl.replaceChildren(...visible.map(({ region, rank }) => row(region, rank)));
    if (!ranked.length && !unranked.length) {
      listEl.replaceChildren(el("li", "rank-empty", "No regions match these filters."));
    }

    const hiddenCount = ranked.length - visible.length;
    showAllButton.hidden = hiddenCount <= 0;
    showAllButton.textContent = `Show all ${ranked.length} ranked regions`;

    const showUnranked = unranked.length && (showAll || hiddenCount <= 0);
    unrankedEl.hidden = !showUnranked;
    if (showUnranked) {
      const heading = el("h3", "unranked-title", "Not ranked");
      const note = el("p", "unranked-note", "No value that can be compared with the rest of the map.");
      const ol = el("ul", "rank-list");
      ol.append(...unranked.map((region) => row(region, null)));
      unrankedEl.replaceChildren(heading, note, ol);
    }
    if (focusedId) {
      const row = [...document.querySelectorAll(".rank-row")].find((li) => li.dataset.id === focusedId);
      row?.querySelector(focusedShowOnMap ? ".show-on-map" : ".rank-button")?.focus({ preventScroll: true });
    }
  }

  showAllButton.addEventListener("click", () => {
    showAll = true;
    onShowAll();
  });

  function setSelected(id, { scroll = false } = {}) {
    selectedId = id;
    for (const li of document.querySelectorAll(".rank-row")) {
      li.classList.toggle("is-selected", li.dataset.id === id);
    }
    if (scroll && id) {
      const li = document.querySelector(`.rank-row[data-id="${CSS.escape(id)}"]`);
      const scroller = li?.closest(".rank-scroll");
      // Only scroll inside the side panel; never yank the whole page.
      if (li && scroller && scroller.scrollHeight > scroller.clientHeight + 1) {
        const r = li.getBoundingClientRect();
        const s = scroller.getBoundingClientRect();
        if (r.top < s.top || r.bottom > s.bottom) {
          scroller.scrollBy({ top: r.top - s.top - s.height / 3, behavior: reducedMotion() ? "auto" : "smooth" });
        }
      }
    }
  }

  return { render, setSelected };
}

function reducedMotion() {
  return window.matchMedia("(prefers-reduced-motion: reduce)").matches;
}

function cssId(id) {
  return id.replace(/[^a-zA-Z0-9_-]/g, "_");
}
