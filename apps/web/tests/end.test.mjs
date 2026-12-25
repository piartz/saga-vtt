import assert from "node:assert/strict";
import { readFile } from "node:fs/promises";
import test from "node:test";
import { load } from "./load.mjs";

const { deriveSagaView } = await load("sagaView");
const { massacrePoints, recordLoss } = await load("scoring");
const end = JSON.parse(await readFile(new URL("./fixtures/end.json", import.meta.url), "utf8"));
const shooting = JSON.parse(await readFile(new URL("./fixtures/shooting.json", import.meta.url), "utf8"));
const classes = { warlord: "hero", hearthguards: "hearthguards", warriors: "warriors", levies: "levies" };

test("a concession ends the game for both seats with the server's result", () => {
  const view = deriveSagaView([end.initial, ...end.events]);
  assert.deepEqual(view.game, end.final.payload.game);
  assert.equal(view.game.phase, "ended");
  assert.equal(view.game.result.reason, "concession");
  assert.equal(view.game.result.winner_seat_id, "seat-1");
});

test("the loss ledger mirrors the server and scores like the server", () => {
  const view = deriveSagaView([shooting.initial, ...shooting.events]);
  assert.deepEqual(view.game.losses, shooting.final.payload.game.losses);
  // One Warrior and the whole Warlord unit: 1 (half of one, rounded up) + 4 + 1 destroyed unit.
  assert.equal(massacrePoints(view.game, classes, "seat-1").points, 6);
  assert.equal(massacrePoints(view.game, classes, "seat-2").points, 0);
});

test("massacre points round up on each class total", () => {
  let losses = recordLoss([], "seat-2", "warriors", 3, 0);
  losses = recordLoss(losses, "seat-2", "warriors", 2, 1);
  losses = recordLoss(losses, "seat-2", "levies", 4, 0);
  const score = massacrePoints({ losses }, classes, "seat-1");
  assert.deepEqual([score.warriors, score.levies, score.destroyed_units, score.points], [3, 2, 1, 6]);
});
