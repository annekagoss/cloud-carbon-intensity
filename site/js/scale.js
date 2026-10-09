// Color classes for carbon intensity (gCO2eq/kWh).
//
// Fixed, absolute bins so a color means the same thing on every refresh.
// The colors themselves live in css/style.css as --bin-0 … --bin-6: a
// blue → red ramp (through purple) with lightness that changes in one
// direction (light → dark in light mode, flipped in dark mode), so the order
// still reads for color-blind viewers and in grayscale.

export const BINS = [
  { min: 0, max: 50 },
  { min: 50, max: 100 },
  { min: 100, max: 200 },
  { min: 200, max: 300 },
  { min: 300, max: 400 },
  { min: 400, max: 550 },
  { min: 550, max: Infinity },
];

/** Index into BINS for a value, or -1 when the value isn't a usable number. */
export function binIndex(value) {
  if (typeof value !== "number" || !Number.isFinite(value) || value < 0) return -1;
  for (let i = 0; i < BINS.length; i++) {
    if (value < BINS[i].max) return i;
  }
  return BINS.length - 1;
}

export function binLabel(i) {
  const bin = BINS[i];
  if (!bin) return "";
  return bin.max === Infinity ? `${bin.min}+` : `${bin.min}–${bin.max}`;
}
