#!/usr/bin/env node
// Assemble the deployable site: site/ plus data/latest.json, in _site/.
//
//   npm run build                               # needs a real data/latest.json
//   npm run build -- --data path/to/latest.json
//   npm run build -- --data data/sample/latest.json --allow-sample   # local preview only
//
// The data file goes through the same checks as in the page. The build fails
// if the page couldn't use the file, or if it holds sample data, so synthetic
// values can't be published by accident. No dependencies.

import { cp, mkdir, readFile, rm, writeFile } from "node:fs/promises";
import { resolve } from "node:path";
import { fileURLToPath, pathToFileURL } from "node:url";
import { parseArgs } from "node:util";

import { isRanked, isSnapshotStale, normalizeSnapshot } from "../site/js/data.js";

const ROOT = resolve(fileURLToPath(new URL("..", import.meta.url)));
const OUT = resolve(ROOT, "_site");

/** Check the text of a latest.json. Returns { regions, ranked, warnings } or throws. */
export function checkData(text, { allowSample = false, now = Date.now() } = {}) {
  const snapshot = normalizeSnapshot(JSON.parse(text));
  if (snapshot.isSample && !allowSample) {
    throw new Error("is_sample is true. Sample data must not be deployed.");
  }
  const ranked = snapshot.regions.filter(isRanked).length;
  if (ranked === 0) throw new Error("no region has a usable carbon intensity value.");
  const warnings = [...snapshot.warnings];
  if (isSnapshotStale(snapshot, now)) {
    warnings.push("generated_at is older than stale_after_minutes, so the page will say the data is out of date.");
  }
  return { regions: snapshot.regions.length, ranked, warnings };
}

async function main() {
  const { values: args } = parseArgs({
    options: {
      data: { type: "string", default: resolve(ROOT, "data", "latest.json") },
      "allow-sample": { type: "boolean", default: false },
    },
  });
  const dataFile = resolve(args.data);
  let text;
  try {
    text = await readFile(dataFile, "utf8");
  } catch (err) {
    throw new Error(`can't read ${dataFile} (${err.code}). Generate the real data first; see docs/DEPLOY.md.`);
  }
  let result;
  try {
    result = checkData(text, { allowSample: args["allow-sample"] });
  } catch (err) {
    throw new Error(`${dataFile}: ${err.message}`);
  }

  await rm(OUT, { recursive: true, force: true });
  await cp(resolve(ROOT, "site"), OUT, { recursive: true });
  await mkdir(resolve(OUT, "data"), { recursive: true });
  await writeFile(resolve(OUT, "data", "latest.json"), text);

  const prefix = process.env.GITHUB_ACTIONS ? "::warning::" : "warning: ";
  for (const w of result.warnings) console.log(prefix + w);
  console.log(`Built _site/ with ${result.regions} regions, ${result.ranked} of them ranked.`);
}

if (process.argv[1] && import.meta.url === pathToFileURL(process.argv[1]).href) {
  main().catch((err) => {
    console.error(`${process.env.GITHUB_ACTIONS ? "::error::" : ""}Build failed: ${err.message}`);
    process.exit(1);
  });
}
