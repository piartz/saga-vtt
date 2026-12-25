import assert from "node:assert/strict";
import { readFile } from "node:fs/promises";
import test from "node:test";
import ts from "typescript";

const source = await readFile(new URL("../src/ui/deploymentDraft.ts", import.meta.url), "utf8");
const { outputText } = ts.transpileModule(source, { compilerOptions: { module: ts.ModuleKind.ESNext, target: ts.ScriptTarget.ES2022 } });
const { formationAt, dragFormation, placementHint, referenceFigure, resetFormation, sizeProblem, poolUnitRange } = await import(`data:text/javascript;base64,${Buffer.from(outputText).toString("base64")}`);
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

test("the formation circle is centred on the reference figure and holds whole bases (I03)", () => {
  // S = 1016 q; a foot base (radius 125) fits while its centre is at most 891 q away.
  const at = (x) => [{ x_q: 0, y_q: 0 }, { x_q: x, y_q: 0 }, { x_q: -x, y_q: 0 }];
  assert.equal(referenceFigure(at(891), 1016, 125), 0);
  assert.equal(referenceFigure(at(892), 1016, 125), -1);
  const chain = [-891, -600, -300, 0, 300, 600, 891].map((x) => ({ x_q: 2000 + x, y_q: 1500 }));
  assert.equal(placementHint(chain, 125, false, zone, [], 254), null);
  const wide = [-892, -600, -300, 0, 300, 600, 891].map((x) => ({ x_q: 2000 + x, y_q: 1500 }));
  assert.match(placementHint(wide, 125, false, zone, [], 254), /circle of radius S/);
});

test("reset formation restores the default rectangle where the unit stands, inside the bounds", () => {
  const scattered = [{ x_q: 900, y_q: 1200 }, { x_q: 1700, y_q: 2600 }, { x_q: 2300, y_q: 1500 }, { x_q: 1300, y_q: 2000 }];
  const bounds = { x0: zone.x_min_q, y0: zone.y_min_q, x1: zone.x_max_q, y1: zone.y_max_q };
  const reset = resetFormation(scattered, 125, bounds);
  const centre = (fs) => [fs.reduce((t, f) => t + f.x_q, 0) / fs.length, fs.reduce((t, f) => t + f.y_q, 0) / fs.length];
  assert.deepEqual(centre(reset).map(Math.round), centre(scattered).map(Math.round));
  assert.equal(placementHint(reset, 125, false, zone, [], 254), null);
  // Near an edge the rectangle is pushed back inside instead of hanging over it.
  const edge = resetFormation([{ x_q: 130, y_q: 1100 }, { x_q: 130, y_q: 1150 }, { x_q: 140, y_q: 1120 }, { x_q: 150, y_q: 1130 },
    { x_q: 160, y_q: 1100 }, { x_q: 170, y_q: 1110 }, { x_q: 180, y_q: 1120 }, { x_q: 190, y_q: 1130 }], 125, bounds);
  assert.equal(Math.min(...edge.map((f) => f.x_q)), 125);
  assert.equal(Math.min(...edge.map((f) => f.y_q)), zone.y_min_q + 125);
  assert.equal(placementHint(edge, 125, false, zone, [], 254), null);
});

test("size choices show which units keep the declared count or the whole warband deployable", () => {
  const profiles = [
    { id: "warlord", unit_figures: { min: 1, max: 1 } }, { id: "hearthguards", unit_figures: { min: 4, max: 12 } },
    { id: "warriors", unit_figures: { min: 4, max: 12 } }, { id: "levies", unit_figures: { min: 4, max: 12 } },
  ];
  const pool = { warlord: 1, hearthguards: 8, warriors: 16, levies: 24 };
  assert.deepEqual(poolUnitRange(profiles, pool), [6, 13]);
  // Declaring the minimum (6) fixes every split: 16 Warriors must be two units, 24 Levies two of 12.
  assert.equal(sizeProblem(profiles, pool, "warriors", 8, 5), null);
  assert.equal(sizeProblem(profiles, pool, "levies", 12, 5), null);
  assert.match(sizeProblem(profiles, pool, "levies", 6, 5), /more figures than your declared units/);
  assert.equal(sizeProblem(profiles, pool, "levies", 6, 6), null, "a larger declared count allows it");
  // The opponent deploys everything: 8 Warriors split as 8 or 4 + 4, never 5 + 3.
  assert.equal(sizeProblem(profiles, { warriors: 8 }, "warriors", 4, null), null);
  assert.equal(sizeProblem(profiles, { warriors: 8 }, "warriors", 8, null), null);
  assert.match(sizeProblem(profiles, { warriors: 8 }, "warriors", 5, null), /could not form a unit/);
});
