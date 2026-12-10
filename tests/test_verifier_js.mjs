// Golden tests for the browser verifier: it must agree exactly with the
// upstream dual-verified outputs on every golden configuration.
import { test } from "node:test";
import assert from "node:assert";
import { createRequire } from "node:module";
import { existsSync, readFileSync, readdirSync } from "node:fs";
import { fileURLToPath } from "node:url";
import path from "node:path";

const require = createRequire(import.meta.url);
const here = path.dirname(fileURLToPath(import.meta.url));
const { verify, parsePoints } = require(path.join(here, "..", "assets", "js", "verifier.js"));

// Golden fixtures only; submission directories get overwritten by better
// coordinates, so verify_output.json files never live next to live data.
const roots = [path.join(here, "fixtures", "golden")];
const fixtures = roots.flatMap(root =>
  readdirSync(root)
    .filter(d => /^(square|triangle|convex|circle)-n\d+/.test(d) &&
                 existsSync(path.join(root, d, "verify_output.json")))
    .map(d => [root, d]));

for (const [srcdir, d] of fixtures) {
  test(`verifier.js matches upstream: ${d}`, () => {
    const variant = d.split("-")[0];
    const pts = parsePoints(readFileSync(path.join(srcdir, d, "coordinates.txt"), "utf8"));
    const expected = JSON.parse(readFileSync(path.join(srcdir, d, "verify_output.json"), "utf8")).a;
    const got = verify(variant, pts);
    // value_fraction must match after reduction (upstream may not reduce).
    const [gn, gd] = got.value_fraction.split("/").map(BigInt);
    const [en, ed] = expected.value_fraction.split("/").map(BigInt);
    assert.strictEqual(gn * ed, en * gd, "value fraction");
    assert.deepStrictEqual(got.min_triple, expected.min_triple);
    assert.strictEqual(got.num_min_ties, expected.num_min_ties);
    assert.strictEqual(got.feasible, true);
    assert.strictEqual(got.hull_vertex_count, expected.hull_vertex_count);
    assert.strictEqual(got.triples_checked, expected.triples_checked);
  });
}

test("equilateral frame gives the affine-invariant value", () => {
  // AlphaEvolve triangle n=11 in its native equilateral frame. One published
  // float64 point lies ~1.2e-17 OUTSIDE the true triangle, so exact
  // feasibility correctly fails — but only at boundary precision, and the
  // value must still come out right.
  const txt = readFileSync(path.join(here, "fixtures", "alphaevolve-triangle-n11-equilateral.txt"), "utf8");
  const got = verify("triangle-eq", parsePoints(txt));
  assert.strictEqual(got.feasible, false);
  assert.ok(got.violation_magnitude < 1e-15, String(got.violation_magnitude));
  assert.ok(Math.abs(parseFloat(got.value) - 0.036529889880030156) < 1e-12, got.value);
});

test("circle: unit disk, value = raw area / π, matches the Python verifier", () => {
  // inscribed regular heptagon plus center (circle n = 8)
  const got = verify("circle", parsePoints("0.000000000000000000000000000000 1.000000000000000000000000000000\n-0.781831482468029808708444526674 0.623489801858733530525004884004\n-0.974927912181823607018131682993 -0.222520933956314404288902564496\n-0.433883739117558120475768332848 -0.900968867902419126236102319507\n0.433883739117558120475768332848 -0.900968867902419126236102319507\n0.974927912181823607018131682993 -0.222520933956314404288902564496\n0.781831482468029808708444526674 0.623489801858733530525004884004\n0 0"));
  assert.strictEqual(got.feasible, true);
  assert.strictEqual(got.value, "0.0690547418077537248543748119573");
  assert.strictEqual(got.value_fraction, "13558866847423691264867760401449833049338679872456638051033/62500000000000000000000000000000000000000000000000000000000");
  assert.strictEqual(got.value_scale, "1/pi");
  assert.strictEqual(got.num_min_ties, 7);
  const out = verify("circle", parsePoints("0.6 0.8\n1 0\n0.6 -0.8000000000000000001"));
  assert.strictEqual(out.feasible, false);
});
