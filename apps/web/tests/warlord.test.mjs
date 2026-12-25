import assert from "node:assert/strict";
import { readFile } from "node:fs/promises";
import test from "node:test";
import { load } from "./load.mjs";

// The Warlord's free activations (P11.1), checked against the server's own events.
const { deriveSagaView } = await load("sagaView");
const { freeGrants } = await load("movementDraft");
const fixture = JSON.parse(await readFile(new URL("./fixtures/warlord.json", import.meta.url), "utf8"));
const viewAfter = (i) => deriveSagaView([fixture.initial, ...fixture.events.slice(0, i + 1)]);
const RULES = { warlord: ["determination", "we_obey", "presence", "bodyguards", "pride", "resilience"] };
const granted = fixture.events.flatMap((e, i) => (e.type === "UNIT_ACTIVATED" && e.payload.grant ? [i] : []));

test("free activations produce the same public game as the server snapshot", () => {
  const events = [fixture.initial, ...fixture.events];
  const before = structuredClone(events);
  assert.deepEqual(deriveSagaView(events).game, fixture.final.payload.game);
  assert.deepEqual(events, before, "derivation must not mutate server events");
});

test("a used grant is recorded for the turn and cleared by the next one", () => {
  assert.equal(granted.length, 2);
  const [first, second] = granted;
  const grant = fixture.events[first].payload.grant;
  assert.equal(fixture.events[first].payload.die_id, null);
  assert.deepEqual(viewAfter(first - 1).game.turn.grants_used, []);
  assert.deepEqual(viewAfter(first).game.turn.grants_used, [grant]);
  const started = fixture.events.findIndex((e, i) => i > first && e.type === "TURN_STARTED");
  assert.deepEqual(viewAfter(started).game.turn.grants_used, []);
  assert.deepEqual(viewAfter(second).game.turn.grants_used, [fixture.events[second].payload.grant]);
});

test("Determination, then We Obey within S from a Warlord that is not exhausted", () => {
  const game = structuredClone(fixture.initial.payload.game);
  const own = game.units.filter((u) => u.seat_id === "seat-1");
  const warlord = own.find((u) => u.profile_id === "warlord");
  const near = own.find((u) => u.profile_id === "warriors" && u.figures.some((f) => f.x_q === 4400));
  const far = own.find((u) => u.profile_id === "hearthguards");
  assert.deepEqual(freeGrants(game, warlord, RULES), [{ rule_id: "determination", source_unit_id: warlord.id }]);
  assert.deepEqual(freeGrants(game, near, RULES), [{ rule_id: "we_obey", source_unit_id: warlord.id }]);
  assert.deepEqual(freeGrants(game, far, RULES), []);
  // Once used, Determination is gone for the turn; an exhausted Warlord gives no We Obey.
  const used = viewAfter(granted[0]).game;
  assert.deepEqual(freeGrants(used, used.units.find((u) => u.id === warlord.id), RULES), []);
  warlord.fatigue = 3;
  assert.deepEqual(freeGrants(game, near, RULES), []);
});
