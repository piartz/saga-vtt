import assert from "node:assert/strict";
import { readFile } from "node:fs/promises";
import test from "node:test";
import ts from "typescript";

const source = await readFile(new URL("../src/ui/deploymentDraft.ts", import.meta.url), "utf8");
const { outputText } = ts.transpileModule(source, { compilerOptions: { module: ts.ModuleKind.ESNext, target: ts.ScriptTarget.ES2022 } });
const { formationAt, dragFormation, placementHint } = await import(`data:text/javascript;base64,${Buffer.from(outputText).toString("base64")}`);
const board = { width: 12192, height: 9144 };
const zone = { seat_id: "seat-1", x_min_q: 0, y_min_q: 1016, x_max_q: 12192, y_max_q: 3048 };

test("cursor shadow remains a legal compact formation for every supported unit size", () => {
  for (const radius of [125, 200]) {
    for (let size = 1; size <= 12; size++) {
      const figures = formationAt({ x: 4000, y: 2000 }, size, radius);
      assert.equal(figures.length, size);
      assert.equal(placementHint(figures, radius, radius === 200, zone, [], 254), null);
      assert.ok(figures.every((f) => Number.isInteger(f.x_q) && Number.isInteger(f.y_q)));
    }
  }
});

test("dragging a whole unit preserves every relative position and leaves the source untouched", () => {
  const original = formationAt({ x: 2000, y: 1600 }, 8, 125);
  const before = structuredClone(original);
  const moved = dragFormation(original, { x: 2000, y: 1600 }, { x: 4100, y: 2300 }, null, 125, board.width, board.height);
  assert.deepEqual(moved, original.map((f) => ({ x_q: f.x_q + 2100, y_q: f.y_q + 700 })));
  assert.deepEqual(original, before);
});

test("dragging one figure can break and repair cohesion without moving its unit mates", () => {
  const original = formationAt({ x: 2000, y: 1600 }, 4, 125);
  const separated = dragFormation(original, { x: 0, y: 0 }, { x: 6000, y: 0 }, 2, 125, board.width, board.height);
  assert.match(placementHint(separated, 125, false, zone, [], 254), /connected group/);
  assert.deepEqual(separated.filter((_, i) => i !== 2), original.filter((_, i) => i !== 2));
  const repaired = dragFormation(separated, { x: 6000, y: 0 }, { x: 0, y: 0 }, 2, 125, board.width, board.height);
  assert.deepEqual(repaired, original);
  assert.equal(placementHint(repaired, 125, false, zone, [], 254), null);
});

test("board-edge dragging clamps the entire formation without collapsing the bases", () => {
  const original = formationAt({ x: 4000, y: 2000 }, 12, 200);
  const clamped = dragFormation(original, { x: 4000, y: 2000 }, { x: -10000, y: -10000 }, null, 200, board.width, board.height);
  assert.equal(Math.min(...clamped.map((f) => f.x_q)), 200);
  assert.equal(Math.min(...clamped.map((f) => f.y_q)), 200);
  assert.equal(clamped[1].x_q - clamped[0].x_q, original[1].x_q - original[0].x_q);
});

test("preview flags whole-base zone and overlap problems at exact boundaries", () => {
  assert.equal(placementHint([{ x_q: 125, y_q: 1141 }], 125, false, zone, [], 254), null);
  assert.match(placementHint([{ x_q: 125, y_q: 1140 }], 125, false, zone, [], 254), /deployment zone/);
  const one = [{ x_q: 1000, y_q: 1500 }];
  assert.equal(placementHint(one, 125, false, zone, [{ x_q: 1250, y_q: 1500, radius_q: 125 }], 254), null);
  assert.match(placementHint(one, 125, false, zone, [{ x_q: 1249, y_q: 1500, radius_q: 125 }], 254), /overlapping/);
});
