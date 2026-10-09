// Keeps map markers from covering each other.
//
// Many regions share a city (Frankfurt, Tokyo and Singapore each host all
// three providers), and at world zoom whole continents overlap. Rather than
// hiding markers in count clusters, which would hide their colors, each
// marker is nudged just far enough from its neighbors in screen space and
// keeps a thin leader line back to its true location.
//
// Works in pixels for the current zoom and is deterministic: the same
// inputs always give the same layout, so markers don't jitter between
// redraws.

/**
 * @param points {{id: string, x: number, y: number}[]} anchor positions in px
 * @param options.minDist  minimum center-to-center distance in px
 * @returns {Map<string, {dx: number, dy: number}>} offset from each anchor
 */
export function layoutMarkers(points, { minDist = 18, iterations = 60, pull = 0.1 } = {}) {
  const nodes = [...points]
    .sort((a, b) => (a.id < b.id ? -1 : a.id > b.id ? 1 : 0))
    .map((p) => ({ id: p.id, ax: p.x, ay: p.y, x: p.x, y: p.y }));

  seedCoincident(nodes, minDist);

  // Alternate a pull toward each anchor (fading out) with collision passes.
  for (let iter = 0; iter < iterations; iter++) {
    const k = pull * (1 - iter / iterations);
    for (const n of nodes) {
      n.x += (n.ax - n.x) * k;
      n.y += (n.ay - n.y) * k;
    }
    separate(nodes, minDist);
  }
  // Finish with collision-only passes so the result has no overlaps.
  for (let i = 0; i < 50 && separate(nodes, minDist); i++);

  const out = new Map();
  for (const n of nodes) out.set(n.id, { dx: n.x - n.ax, dy: n.y - n.ay });
  return out;
}

// Markers with identical anchors have no direction to push apart in, so
// start them evenly spaced on a small ring (two side by side, three as a
// triangle, …) with neighbors exactly minDist apart.
function seedCoincident(nodes, minDist) {
  const groups = new Map();
  for (const n of nodes) {
    const key = `${Math.round(n.ax * 2)}:${Math.round(n.ay * 2)}`;
    if (!groups.has(key)) groups.set(key, []);
    groups.get(key).push(n);
  }
  for (const group of groups.values()) {
    const count = group.length;
    if (count < 2) continue;
    const radius = minDist / (2 * Math.sin(Math.PI / count));
    const start = count === 2 ? Math.PI : -Math.PI / 2;
    group.forEach((n, i) => {
      const angle = start + (2 * Math.PI * i) / count;
      n.x = n.ax + radius * Math.cos(angle);
      n.y = n.ay + radius * Math.sin(angle);
    });
  }
}

// One pass of pairwise separation. Returns true if anything overlapped.
function separate(nodes, minDist) {
  let moved = false;
  const threshold2 = (minDist - 0.01) ** 2;
  for (let i = 0; i < nodes.length; i++) {
    const a = nodes[i];
    for (let j = i + 1; j < nodes.length; j++) {
      const b = nodes[j];
      const dx = b.x - a.x;
      const dy = b.y - a.y;
      const d2 = dx * dx + dy * dy;
      if (d2 >= threshold2) continue;
      const d = Math.sqrt(d2);
      let ux, uy;
      if (d < 1e-6) {
        // Exactly on top of each other: pick a stable direction.
        const angle = ((i * 7 + j * 13) % 360) * (Math.PI / 180);
        ux = Math.cos(angle);
        uy = Math.sin(angle);
      } else {
        ux = dx / d;
        uy = dy / d;
      }
      const push = (minDist - d) / 2;
      a.x -= ux * push;
      a.y -= uy * push;
      b.x += ux * push;
      b.y += uy * push;
      moved = true;
    }
  }
  return moved;
}
