import assert from "node:assert/strict";
import { readFile } from "node:fs/promises";
import test from "node:test";
import { load } from "./load.mjs";

// The opponent spends an activated unit's fatigue (P08.1), checked against the server's own events.
const { deriveSagaView } = await load("sagaView");
const { moveHint } = await load("movementDraft");
const fixture = JSON.parse(await readFile(new URL("./fixtures/response.json", import.meta.url), "utf8"));
const indices = (type) => fixture.events.flatMap((e, i) => (e.type === type ? [i] : []));
const viewAfter = (i) => deriveSagaView([fixture.initial, ...fixture.events.slice(0, i + 1)]);

test("reduce, accept, and cancel produce the same public game as the server snapshot", () => {
  const events = [fixture.initial, ...fixture.events];
  const before = structuredClone(events);
  assert.deepEqual(deriveSagaView(events).game, fixture.final.payload.game);
  assert.deepEqual(events, before, "derivation must not mutate server events");
});

test("an offered response waits, then each answer closes the window", () => {
  const offered = indices("ACTIVATION_RESPONSE_OFFERED");
  assert.equal(offered.length, 3);
  const answers = new Set(["ACTIVATION_ACCEPTED", "ACTIVATION_REDUCED", "ACTIVATION_CANCELLED"]);
  for (const i of offered) {
    assert.deepEqual(viewAfter(i).game.turn.pending_response, fixture.events[i].payload.response);
    const answered = fixture.events.findIndex((e, j) => j > i && answers.has(e.type));
    assert.notEqual(viewAfter(answered - 1).game.turn.pending_response, null);
    assert.equal(viewAfter(answered).game.turn.pending_response, null);
  }
  const [reduce, accept, cancel] = offered.map((i) => fixture.events[i].payload.response);
  assert.deepEqual([reduce.can_cancel, reduce.can_reduce], [false, true]);
  assert.deepEqual([accept.can_cancel, accept.can_reduce], [false, true]);
  assert.deepEqual([cancel.can_cancel, cancel.can_reduce], [true, true]);
});

test("a reduced move is limited to S until it resolves", () => {
  const [reducedAt] = indices("ACTIVATION_REDUCED");
  const game = viewAfter(reducedAt).game;
  assert.equal(game.turn.pending_activation.reduced, true);
  const unit = game.units.find((u) => u.id === game.turn.pending_activation.unit_id);
  const ahead = (dy) => unit.figures.map((f) => ({ x_q: f.x_q, y_q: f.y_q + dy }));
  assert.equal(moveHint(game, unit, ahead(4 * 254), true), null);
  assert.match(moveHint(game, unit, ahead(4 * 254 + 1), true), /limited this move to S/);
  assert.equal(moveHint(game, unit, ahead(4 * 254 + 1)), null);
  const resolved = fixture.events.findIndex((e, i) => i > reducedAt && e.type === "ACTIVATION_RESOLVED");
  assert.equal(viewAfter(resolved).game.turn.pending_activation, null);
});

test("a cancelled activation clears the pending move and is not counted", () => {
  const [cancelledAt] = indices("ACTIVATION_CANCELLED");
  const before = viewAfter(cancelledAt - 1).game;
  const after = viewAfter(cancelledAt).game;
  const unitId = fixture.events[cancelledAt].payload.unit_id;
  assert.equal(before.turn.pending_activation.unit_id, unitId);
  assert.equal(after.turn.pending_activation, null);
  const counted = (game) => game.units.find((u) => u.id === unitId).activations_this_turn;
  assert.equal(counted(after), counted(before));
});
