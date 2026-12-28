import assert from "node:assert/strict";
import { readFile } from "node:fs/promises";
import test from "node:test";
import { load } from "./load.mjs";

// Drag-and-drop dice placement drafts: local until confirmed in one PLACE_SAGA_DICE command.
const { draftCommand, liveDraft, placeInDraft } = await load("diceDraft");
const fixture = JSON.parse(await readFile(new URL("./fixtures/battle.json", import.meta.url), "utf8"));

function rolled(values) {
  const game = structuredClone(fixture.final.payload.game);
  let index = 0;
  game.dice = game.dice.map((d) => d.seat_id === "seat-1" && index < values.length
    ? { ...d, state: "inactive", value: values[index++], ability_id: null } : d);
  return game;
}

test("dice go onto abilities they can pay for, move between them, and come back", () => {
  const game = rolled([1, 4, 6]);
  const [one, four, six] = game.dice.filter((d) => d.seat_id === "seat-1" && d.state === "inactive").map((d) => d.id);
  let draft = placeInDraft(game, "seat-1", {}, one, "activate_warriors");
  assert.deepEqual(draft, { [one]: "activate_warriors" });
  draft = placeInDraft(game, "seat-1", draft, six, "activation_pool");
  // A normal face cannot pay for Activation Pool; the draft is unchanged and the reason is given.
  assert.match(placeInDraft(game, "seat-1", draft, one, "activation_pool"), /cannot pay for Activation Pool/);
  draft = placeInDraft(game, "seat-1", draft, one, "activate_hero_or_hearthguards");
  assert.deepEqual(draft, { [one]: "activate_hero_or_hearthguards", [six]: "activation_pool" });
  draft = placeInDraft(game, "seat-1", draft, four, "combat_bonus");
  draft = placeInDraft(game, "seat-1", draft, six, null);
  assert.deepEqual(draft, { [one]: "activate_hero_or_hearthguards", [four]: "combat_bonus" });
  // Only your own rolled dice can be drafted.
  const theirs = game.dice.find((d) => d.seat_id === "seat-2").id;
  assert.match(placeInDraft(game, "seat-2", draft, one, "combat_bonus"), /Only dice you rolled/);
  assert.match(placeInDraft(game, "seat-1", draft, theirs, "combat_bonus"), /Only dice you rolled/);
  assert.deepEqual(draftCommand(draft), {
    placements: [{ die_id: one, ability_id: "activate_hero_or_hearthguards" }, { die_id: four, ability_id: "combat_bonus" }],
  });
});

test("a confirmed die drops out of the draft", () => {
  const game = rolled([1, 4]);
  const [one, four] = game.dice.filter((d) => d.seat_id === "seat-1" && d.state === "inactive").map((d) => d.id);
  const draft = { [one]: "activate_warriors", [four]: "combat_bonus" };
  game.dice = game.dice.map((d) => d.id === one ? { ...d, state: "placed", ability_id: "activate_warriors" } : d);
  assert.deepEqual(liveDraft(game, "seat-1", draft), { [four]: "combat_bonus" });
});
