import assert from "node:assert/strict";
import { readFile } from "node:fs/promises";
import test from "node:test";
import { load } from "./load.mjs";

// The actual pure view reducer, checked against a charge and melee produced by the server tests.
const { deriveSagaView } = await load("sagaView");
const fixture = JSON.parse(await readFile(new URL("./fixtures/melee.json", import.meta.url), "utf8"));
const index = (type, from = 0) => fixture.events.findIndex((e, i) => i >= from && e.type === type);
const viewAfter = (i) => deriveSagaView([fixture.initial, ...fixture.events.slice(0, i + 1)]);

test("charge and melee events produce the same public game as the server snapshot", () => {
  const events = [fixture.initial, ...fixture.events];
  const before = structuredClone(events);
  const view = deriveSagaView(events);
  assert.deepEqual(view.game, fixture.final.payload.game);
  assert.deepEqual(events, before, "derivation must not mutate server events");
  assert.equal(view.game.last_combat.kind, "melee");
});

test("a declared charge waits with the server's suggested placement", () => {
  const declared = index("CHARGE_DECLARED");
  const pending = viewAfter(declared).game.turn.pending_activation;
  assert.equal(pending.action, "charge");
  assert.equal(pending.target_unit_id, fixture.events[declared].payload.target_unit_id);
  assert.ok(pending.suggested_figures.length > 0);
  const charged = viewAfter(index("UNIT_CHARGED"));
  assert.equal(charged.game.turn.pending_activation, null);
});

test("both sides choose casualties in turn, defender first, then the loser withdraws", () => {
  const required = fixture.events.filter((e) => e.type === "CASUALTIES_REQUIRED");
  assert.equal(required.length, 2);
  assert.equal(required[0].payload.seat_id, required[0].payload.combat.defender_seat_id);
  assert.equal(required[1].payload.seat_id, required[1].payload.combat.attacker_seat_id);
  const withdrew = index("UNIT_WITHDREW");
  const before = viewAfter(withdrew - 1).game.units.find((u) => u.id === fixture.events[withdrew].payload.unit_id);
  const after = viewAfter(withdrew).game.units.find((u) => u.id === fixture.events[withdrew].payload.unit_id);
  assert.notDeepEqual(before.figures, after.figures);
});

test("resync replay after a snapshot cannot apply melee events twice", () => {
  assert.deepEqual(deriveSagaView([fixture.final, ...fixture.events]).game, fixture.final.payload.game);
});

test("the charged unit decides on close ranks before the ability step", () => {
  const decided = index("RANKS_DECIDED");
  assert.ok(decided > index("MELEE_STARTED"));
  const before = viewAfter(decided - 1).game.combat;
  assert.equal(before.step, "close_ranks");
  assert.equal(before.next_seat_id, before.defender_seat_id);
  const after = viewAfter(decided).game.combat;
  assert.equal(after.step, "abilities");
  assert.equal(after.closed_ranks, fixture.events[decided].payload.close);
});
