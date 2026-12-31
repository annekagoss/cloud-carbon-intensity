import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { test } from "node:test";

import { checkData } from "../../scripts/build_site.mjs";

const SAMPLE = JSON.parse(readFileSync(new URL("../../data/sample/latest.json", import.meta.url), "utf8"));
const now = Date.parse(SAMPLE.generated_at) + 60_000;
const check = (changes, options) => checkData(JSON.stringify({ ...SAMPLE, ...changes }), { now, ...options });

test("sample data is refused unless explicitly allowed", () => {
  assert.throws(() => check({}), /Sample data must not be deployed/);
  assert.equal(check({}, { allowSample: true }).regions, SAMPLE.regions.length);
});

test("real data passes", () => {
  const result = check({ is_sample: false });
  assert.equal(result.regions, SAMPLE.regions.length);
  assert.ok(result.ranked > 0);
  assert.deepEqual(result.warnings, []);
});

test("data the page can't use is refused", () => {
  assert.throws(() => check({ is_sample: false, schema_version: 99 }), /schema_version/);
  const regions = SAMPLE.regions.map((r) => ({ ...r, intensity: null }));
  assert.throws(() => check({ is_sample: false, regions }), /no region/);
  assert.throws(() => checkData("not json"), SyntaxError);
});

test("skipped regions and stale data are reported", () => {
  const regions = [...SAMPLE.regions, { provider: "aws" }];
  const { warnings } = check({ is_sample: false, regions }, { now: now + 365 * 86_400_000 });
  assert.equal(warnings.length, 2);
  assert.match(warnings[0], /skipped/);
  assert.match(warnings[1], /out of date/);
});
