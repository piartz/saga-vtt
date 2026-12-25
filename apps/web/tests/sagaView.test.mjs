import assert from "node:assert/strict";
import { readFile } from "node:fs/promises";
import test from "node:test";
import ts from "typescript";

// Exercise the actual pure view reducer without introducing a second build pipeline.
const source = await readFile(new URL("../src/ui/sagaView.ts", import.meta.url), "utf8");
const { outputText } = ts.transpileModule(source, { compilerOptions: { module: ts.ModuleKind.ESNext, target: ts.ScriptTarget.ES2022 } });
const { deriveSagaView } = await import(`data:text/javascript;base64,${Buffer.from(outputText).toString("base64")}`);
const fixture = JSON.parse(await readFile(new URL("./fixtures/deployment.json", import.meta.url), "utf8"));

test("connected seats wait for both accepted recruitments before deployment", () => {
  const first = fixture.events.findIndex((e) => e.type === "RECRUITMENT_SUBMITTED");
  const partial = deriveSagaView([fixture.initial, ...fixture.events.slice(0, first + 1)]);
  assert.ok(partial.seats.every((seat) => seat.connected));
  assert.equal(partial.game.phase, "recruitment");
  assert.deepEqual(partial.game.pools.map((pool) => pool.seat_id), [fixture.events[first].payload.seat_id]);

  const transition = fixture.events.findIndex((e) => e.type === "PHASE_CHANGED" && e.payload.phase === "deployment");
  const ready = deriveSagaView([fixture.initial, ...fixture.events.slice(0, transition + 1)]);
  assert.equal(ready.game.pools.length, 2);
  assert.equal(ready.game.phase, "deployment");
  assert.equal(ready.game.deployment.stage, "first_player");
});

test("deployment domain events produce the same public game as the server snapshot", () => {
  const events = [fixture.initial, ...fixture.events];
  const before = structuredClone(events);
  const view = deriveSagaView(events);
  assert.deepEqual(view.game, fixture.final.payload.game);
  assert.equal(view.stateVersion, fixture.final.payload.state_version);
  assert.equal(view.position, fixture.final.payload.position);
  assert.deepEqual(events, before, "derivation must not mutate server events");
  assert.equal(view.game.phase, "pregame");
  assert.equal(view.game.turn.number, 0);
  assert.equal(view.game.deployment.active_seat_id, null);
  assert.ok(view.game.units.length > 0);
});

test("placed and rearranged units stay editable until explicit finish locks the batch", () => {
  const finish = fixture.events.findIndex((e) => e.type === "DEPLOYMENT_FINISHED");
  const draft = deriveSagaView([fixture.initial, ...fixture.events.slice(0, finish)]);
  assert.equal(draft.game.deployment.stage, "first_batch");
  assert.ok(draft.game.deployment.editable_unit_ids.length > 0);
  assert.ok(fixture.events.slice(0, finish).some((e) => e.type === "UNIT_REPOSITIONED"));
  assert.ok(fixture.events.slice(0, finish).some((e) => e.type === "UNIT_RETURNED"));
  const passed = deriveSagaView([fixture.initial, ...fixture.events.slice(0, finish + 2)]);
  assert.deepEqual(passed.game.units, draft.game.units);
  assert.deepEqual(passed.game.deployment.editable_unit_ids, []);
  assert.equal(passed.game.deployment.stage, "opponent");
});

test("resync replay after a snapshot cannot duplicate figures or subtract the pool twice", () => {
  const view = deriveSagaView([fixture.final, ...fixture.events]);
  assert.deepEqual(view.game, fixture.final.payload.game);
  assert.equal(view.position, fixture.final.payload.position);
});

test("snapshot recovery restores deployment and clears errors", () => {
  const error = { type: "ERROR", seq: 1000, payload: { message: "Stale state", code: "stale_version" } };
  const view = deriveSagaView([fixture.initial, error, fixture.final]);
  assert.deepEqual(view.game, fixture.final.payload.game);
  assert.equal(view.lastError, null);
});

test("terrain setup alternates seats and the final offer hands back to the first player", () => {
  const placed = fixture.events.filter((e) => e.type === "TERRAIN_PLACED");
  assert.equal(placed.length, 3);
  const first = fixture.events.findIndex((e) => e.type === "TERRAIN_PLACED");
  const afterFirst = deriveSagaView([fixture.initial, ...fixture.events.slice(0, first + 1)]);
  assert.equal(afterFirst.game.deployment.stage, "terrain");
  assert.notEqual(afterFirst.game.deployment.active_seat_id, afterFirst.game.deployment.first_seat_id);
  const moved = fixture.events.findIndex((e) => e.type === "TERRAIN_MOVED");
  const offer = deriveSagaView([fixture.initial, ...fixture.events.slice(0, moved + 1)]);
  assert.equal(offer.game.deployment.terrain_final_offer, true);
  const declined = fixture.events.findIndex((e) => e.type === "TERRAIN_DECLINED");
  const done = deriveSagaView([fixture.initial, ...fixture.events.slice(0, declined + 2)]);
  assert.equal(done.game.deployment.stage, "declaration");
  assert.equal(done.game.deployment.active_seat_id, done.game.deployment.first_seat_id);
  assert.equal(done.game.terrain.length, 3);
});
