// Number and time formatting. The page is in English; the clock style
// follows the visitor's English variant (en-US gets 2:05 PM, others 14:05).

const LOCALE =
  typeof navigator !== "undefined" && /^en\b/i.test(navigator.language || "") ? navigator.language : "en-GB";

const numberFormat = new Intl.NumberFormat(LOCALE, { maximumFractionDigits: 0 });
const relativeFormat = new Intl.RelativeTimeFormat(LOCALE, { numeric: "auto" });

export function formatValue(value) {
  return numberFormat.format(Math.round(value));
}

export function formatShare(percent) {
  return percent < 1 ? "<1%" : `${Math.round(percent)}%`;
}

/** "gCO2eq/kWh" → "gCO₂eq/kWh" for display. */
export function formatUnit(unit) {
  return unit.replace(/CO2/g, "CO₂");
}

export function formatRelative(then, now, locale = LOCALE) {
  const fmt = locale === LOCALE ? relativeFormat : new Intl.RelativeTimeFormat(locale, { numeric: "auto" });
  const seconds = Math.round((then - now) / 1000);
  const abs = Math.abs(seconds);
  if (abs < 60) return "just now";
  if (abs < 3600) return fmt.format(Math.round(seconds / 60), "minute");
  if (abs < 86400 * 2) return fmt.format(Math.round(seconds / 3600), "hour");
  return fmt.format(Math.round(seconds / 86400), "day");
}

/** Local time with zone, plus the date when it isn't today. */
export function formatDateTime(time, now, { locale = LOCALE, timeZone } = {}) {
  const sameDay =
    new Intl.DateTimeFormat("en-CA", { timeZone, dateStyle: "short" }).format(time) ===
    new Intl.DateTimeFormat("en-CA", { timeZone, dateStyle: "short" }).format(now);
  const options = { hour: "numeric", minute: "2-digit", timeZoneName: "short", timeZone };
  if (!sameDay) Object.assign(options, { day: "numeric", month: "short" });
  if (!sameDay && new Date(time).getUTCFullYear() !== new Date(now).getUTCFullYear()) options.year = "numeric";
  return new Intl.DateTimeFormat(locale, options).format(time);
}
