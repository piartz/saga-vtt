import assert from "node:assert/strict";
import { readFile } from "node:fs/promises";
import test from "node:test";
import { load } from "./load.mjs";

// Resilience and Bodyguards (P11.2), checked against a melee produced by the server tests.
const { deriveSagaView } = await load("sagaView");
const { guardRoom, ownLosses } = await load("casualties");
const fixture = JSON.parse(await readFile(new URL("./fixtures/prevention.json", import.meta.url), "utf8"));

test("Resilience and Bodyguards produce the same public game as the server snapshot", () => {
  const events = [fixture.initial, ...fixture.events];
  const before = structuredClone(events);
  assert.deepEqual(deriveSagaView(events).game, fixture.final.payload.game);
  assert.deepEqual(events, before, "derivation must not mutate server events");
});

test("the offered prevention matches the preview arithmetic", () => {
  const side = fixture.initial.payload.game.combat.defender;
  const { prevention, casualties } = side;
  assert.equal(casualties, 3);
  assert.equal(prevention.resilience_max, 3);
  // Three casualties on a single-figure Warlord: all three must be prevented for it to live.
  assert.equal(ownLosses(casualties, 1, prevention.resilience_x, 0, 0), 1);
  assert.equal(ownLosses(casualties, 1, prevention.resilience_x, 1, 1), 1);
  assert.equal(ownLosses(casualties, 1, prevention.resilience_x, 1, 2), 0);
  assert.equal(guardRoom(casualties, prevention, 0), 3);
  assert.equal(guardRoom(casualties, prevention, 2), 1);
  assert.equal(guardRoom(casualties, prevention, 3), 0);
});

test("Bodyguards losses score for the enemy but not for the melee", () => {
  const game = deriveSagaView([fixture.initial, ...fixture.events]).game;
  const result = game.last_combat;
  assert.equal(result.outcome, "draw");
  assert.deepEqual(result.defender.casualty_ids, []);
  assert.equal(result.defender.bodyguard_ids.length, 2);
  assert.deepEqual(game.losses, [{ seat_id: "seat-2", profile_id: "hearthguards", figures: 2, units_destroyed: 0 }]);
  const reasons = fixture.events.filter((e) => e.type === "FATIGUE_CHANGED").map((e) => e.payload.reason);
  assert.equal(reasons[0], "resilience");
});
