#!/usr/bin/env node
// Serve the static site locally, laid out the way it will be deployed.
//
//   npm start                                   # http://127.0.0.1:8000/
//   npm start -- --port 3000
//   npm start -- --sample                       # sample data even if data/latest.json exists
//   npm start -- --data data/sample/latest.json # serve this exact file
//
// site/ is served at /. /data/latest.json is data/latest.json if it exists.
// Otherwise it's the committed sample (data/sample/latest.json) with its
// timestamps moved forward to the current hour, so the page shows it as
// fresh. The page still labels it "Sample data". No dependencies.

import { createServer } from "node:http";
import { existsSync } from "node:fs";
import { readFile, stat } from "node:fs/promises";
import { extname, resolve, sep } from "node:path";
import { fileURLToPath } from "node:url";
import { parseArgs } from "node:util";

const ROOT = resolve(fileURLToPath(new URL("..", import.meta.url)));
const SITE = resolve(ROOT, "site");
const DATA = resolve(ROOT, "data");
const SAMPLE = resolve(DATA, "sample", "latest.json");

const TYPES = {
  ".html": "text/html; charset=utf-8",
  ".css": "text/css; charset=utf-8",
  ".js": "text/javascript; charset=utf-8",
  ".mjs": "text/javascript; charset=utf-8",
  ".json": "application/json; charset=utf-8",
  ".geojson": "application/geo+json",
  ".svg": "image/svg+xml",
  ".png": "image/png",
  ".ico": "image/x-icon",
  ".txt": "text/plain; charset=utf-8",
  ".md": "text/plain; charset=utf-8",
};

const { values: args } = parseArgs({
  options: {
    port: { type: "string", default: process.env.PORT ?? "8000" },
    host: { type: "string", default: "127.0.0.1" },
    data: { type: "string" },
    sample: { type: "boolean", default: false },
  },
});

/** The committed sample, shifted by whole hours so generated_at is within the last hour. */
async function freshSample() {
  const snapshot = JSON.parse(await readFile(SAMPLE, "utf8"));
  const hour = 3_600_000;
  const shift = Math.floor((Date.now() - Date.parse(snapshot.generated_at)) / hour) * hour;
  const move = (iso) => new Date(Date.parse(iso) + shift).toISOString().replace(".000Z", "Z");
  snapshot.generated_at = move(snapshot.generated_at);
  for (const region of snapshot.regions) {
    const i = region.intensity;
    if (i && i.signal_type !== "static_annual") i.datetime = move(i.datetime);
  }
  return JSON.stringify(snapshot);
}

async function latestJson() {
  if (args.data) return readFile(resolve(args.data));
  const real = resolve(DATA, "latest.json");
  if (!args.sample && existsSync(real)) return readFile(real);
  return freshSample();
}

/** Resolve a URL path inside base, or null if it escapes it. */
function inside(base, urlPath) {
  let decoded;
  try {
    decoded = decodeURIComponent(urlPath);
  } catch {
    return null; // malformed %-escape
  }
  const file = resolve(base, `.${decoded}`);
  return file === base || file.startsWith(base + sep) ? file : null;
}

async function staticFile(base, urlPath) {
  let file = inside(base, urlPath);
  if (!file) return null;
  try {
    if ((await stat(file)).isDirectory()) file = resolve(file, "index.html");
    return { body: await readFile(file), type: TYPES[extname(file)] ?? "application/octet-stream" };
  } catch {
    return null;
  }
}

const server = createServer(async (req, res) => {
  const path = new URL(req.url, "http://localhost").pathname;
  let result = null;
  try {
    if (path === "/data/latest.json") {
      result = { body: await latestJson(), type: TYPES[".json"] };
    } else if (path.startsWith("/data/")) {
      result = await staticFile(DATA, path.slice("/data".length));
    } else {
      result = await staticFile(SITE, path);
    }
  } catch (err) {
    console.error(err);
    res.writeHead(500, { "Content-Type": "text/plain" }).end("Server error\n");
    return;
  }
  const status = result ? 200 : 404;
  console.log(`${req.method} ${path} ${status}`);
  if (!result) {
    res.writeHead(404, { "Content-Type": "text/plain" }).end("Not found\n");
    return;
  }
  res.writeHead(200, { "Content-Type": result.type, "Cache-Control": "no-store" });
  res.end(req.method === "HEAD" ? undefined : result.body);
});

server.listen(Number(args.port), args.host, () => {
  const { port } = server.address();
  const source = args.data ? args.data : !args.sample && existsSync(resolve(DATA, "latest.json")) ? "data/latest.json" : "sample data";
  console.log(`Serving site/ at http://${args.host}:${port}/ (data: ${source})`);
});
