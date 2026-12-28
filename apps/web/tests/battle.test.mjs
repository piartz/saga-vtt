import assert from "node:assert/strict";
import { readFile } from "node:fs/promises";
import test from "node:test";
import { load } from "./load.mjs";

const { deriveSagaView } = await load("sagaView");
const { activatableUnits, bendVector, manoeuvreBlock, moveHint, payableAbilities, usableDice } = await load("movementDraft");
const { catalogProblem, moveSlowed, terrainPositionHint } = await load("terrainDraft");
const fixture = JSON.parse(await readFile(new URL("./fixtures/battle.json", import.meta.url), "utf8"));
const index = (type, from = 0) => fixture.events.findIndex((e, i) => i >= from && e.type === type);
const viewAfter = (i) => deriveSagaView([fixture.initial, ...fixture.events.slice(0, i + 1)]);

test("turn events produce the same public game as the server snapshot", () => {
  const events = [fixture.initial, ...fixture.events];
  const before = structuredClone(events);
  const view = deriveSagaView(events);
  assert.deepEqual(view.game, fixture.final.payload.game);
  assert.equal(view.stateVersion, fixture.final.payload.state_version);
  assert.deepEqual(events, before, "derivation must not mutate server events");
  assert.equal(view.game.phase, "battle");
  assert.equal(view.game.turn.number, 2);
});

test("pregame placement hands turn one to the first player", () => {
  assert.equal(fixture.initial.payload.game.phase, "pregame");
  assert.equal(fixture.initial.payload.game.turn.dice_to_roll, 3);
  const start = viewAfter(index("TURN_STARTED"));
  assert.equal(start.game.phase, "battle");
  assert.deepEqual([start.game.turn.number, start.game.turn.step], [1, "roll"]);
  const second = start.game.turn.active_seat_id === "seat-1" ? "seat-2" : "seat-1";
  assert.equal(start.game.dice.filter((d) => d.seat_id === second && d.state === "placed").length, 3);
});

test("activating spends the die and leaves a pending move until it resolves", () => {
  const activated = index("UNIT_ACTIVATED");
  const pending = viewAfter(activated);
  const { die_id: dieId, unit_id: unitId } = fixture.events[activated].payload;
  assert.equal(pending.game.dice.find((d) => d.id === dieId).state, "available");
  assert.deepEqual(pending.game.turn.pending_activation, {
    unit_id: unitId, action: "move", target_unit_id: null, suggested_figures: [], reduced: false,
  });
  const resolved = viewAfter(index("ACTIVATION_RESOLVED", activated));
  assert.equal(resolved.game.turn.pending_activation, null);
  const unit = resolved.game.units.find((u) => u.id === unitId);
  assert.deepEqual([unit.activations_this_turn, unit.move_charge_shoot_this_turn], [1, 1]);
  const ended = viewAfter(index("TURN_STARTED", activated));
  assert.ok(ended.game.units.every((u) => u.activations_this_turn === 0));
});

test("resync replay after a snapshot cannot apply turn events twice", () => {
  const view = deriveSagaView([fixture.final, ...fixture.events]);
  assert.deepEqual(view.game, fixture.final.payload.game);
});

test("dice previews follow the board's faces and troop classes", () => {
  const game = fixture.final.payload.game;
  const die = (value) => ({ id: "seat-1/die/1", seat_id: "seat-1", state: "inactive", value, ability_id: null });
  assert.deepEqual(payableAbilities(game, die(1)), ["activate_hero_or_hearthguards", "activate_warriors", "combat_bonus"]);
  assert.deepEqual(payableAbilities(game, die(5)), ["activate_hero_or_hearthguards", "activate_levies", "combat_bonus"]);
  assert.equal(payableAbilities(game, die(6)).length, 5);
  const classes = { warlord: "hero", hearthguards: "hearthguards", warriors: "warriors", levies: "levies" };
  const placed = { ...die(1), state: "placed", ability_id: "activate_hero_or_hearthguards" };
  const units = activatableUnits(game, placed, "seat-1", classes);
  assert.ok(units.length > 0 && units.every((u) => ["warlord", "hearthguards"].includes(u.profile_id)));
  assert.deepEqual(activatableUnits(game, { ...placed, ability_id: "combat_bonus" }, "seat-1", classes), []);
});

test("move hints flag allowance, overlap, contact, and cohesion", () => {
  const game = fixture.final.payload.game;
  const unit = game.units.find((u) => u.seat_id === "seat-1" && u.profile_id === "hearthguards");
  const shift = (dx, dy) => unit.figures.map((f) => ({ x_q: f.x_q + dx, y_q: f.y_q + dy }));
  assert.equal(moveHint(game, unit, shift(0, 6 * 254)), null);
  assert.match(moveHint(game, unit, shift(0, 6 * 254 + 1)), /at most M/);
  const stacked = shift(0, 100);
  stacked[1] = { ...stacked[0] };
  assert.match(moveHint(game, unit, stacked), /overlapping/);
  const scattered = shift(0, 100);
  scattered[7] = { x_q: scattered[7].x_q, y_q: scattered[7].y_q + 1300 };
  assert.match(moveHint(game, unit, scattered), /connected|reference/);
  const enemy = game.units.find((u) => u.seat_id === "seat-2").figures[0];
  const lone = game.units.find((u) => u.seat_id === "seat-1" && u.profile_id === "warlord");
  const onEnemy = { x_q: enemy.x_q, y_q: enemy.y_q - enemy.radius_q - lone.figures[0].radius_q };
  const far = moveHint(game, lone, [onEnemy]);
  assert.ok(/at most M|enemy/.test(far));
});

test("terrain previews follow the catalog, spacing, and slowing rules", () => {
  const game = structuredClone(fixture.final.payload.game);
  assert.equal(game.terrain.length, 3);
  assert.equal(catalogProblem(game, "rocky_ground", "small"), "all 1 placed");
  assert.equal(catalogProblem(game, "hill", "small"), "small pieces are not available");
  assert.equal(catalogProblem(game, "woods", "large"), null);
  const piece = game.terrain[0];
  const gap = 4 * 254 + piece.radius_q + 500;
  assert.equal(terrainPositionHint(game, { x_q: piece.x_q - gap, y_q: piece.y_q }, 500), null);
  assert.match(terrainPositionHint(game, { x_q: piece.x_q - gap + 1, y_q: piece.y_q }, 500), /at least S/);
  assert.match(terrainPositionHint(game, { x_q: 400, y_q: 4000 }, 500), /wholly on the table/);
  // A unit moving through the ruins is slowed to S; the same move beside it is not.
  const ruins = game.terrain.find((t) => t.type_id === "ruins");
  const start = [{ x_q: ruins.x_q, y_q: ruins.y_q - 2000 }];
  assert.equal(moveSlowed(game, start, [{ x_q: ruins.x_q, y_q: ruins.y_q }], 125), true);
  const beside = [{ x_q: ruins.x_q - ruins.radius_q - 126, y_q: ruins.y_q - 2000 }];
  assert.equal(moveSlowed(game, beside, [{ x_q: beside[0].x_q, y_q: ruins.y_q }], 125), false);
  const unit = game.units.find((u) => u.seat_id === "seat-1" && u.profile_id === "warlord");
  game.terrain = [...game.terrain, { id: "t", type_id: "marsh", size: "small", x_q: unit.figures[0].x_q, y_q: unit.figures[0].y_q + 1500, radius_q: 762 }];
  const ahead = (dy) => [{ x_q: unit.figures[0].x_q, y_q: unit.figures[0].y_q + dy }];
  assert.equal(moveHint(game, unit, ahead(4 * 254)), null);
  assert.match(moveHint(game, unit, ahead(4 * 254 + 1)), /at most S/);
});

test("terrain events build the same table as the server snapshot", () => {
  const deployment = fixture.events.filter((e) => e.type.startsWith("TERRAIN_"));
  assert.equal(deployment.length, 0, "the battle fixture starts after terrain setup");
  assert.deepEqual(fixture.initial.payload.game.terrain, fixture.final.payload.game.terrain);
});

test("a mounted move can turn after a full M, then go up to M more", () => {
  const game = fixture.final.payload.game;
  const m = 6 * 254;
  // The first stick is an integer vector a full M long, within one quantum, in any direction.
  for (const [dx, dy] of [[1, 0], [3, 4], [1, 1], [-7, 2], [123, -457], [0, -1]]) {
    const leg = bendVector(dx, dy, m);
    const length2 = leg.dx ** 2 + leg.dy ** 2;
    assert.ok(length2 <= m * m && length2 >= (m - 1) ** 2, `${dx},${dy}`);
    assert.ok(leg.dx * dx + leg.dy * dy > 0);
  }
  assert.equal(bendVector(0, 0, m), null);
  const rider = game.units.find((u) => u.seat_id === "seat-2" && u.profile_id === "warlord");
  const f = rider.figures[0];
  const turn = { dx: m, dy: 0 };
  assert.equal(moveHint(game, rider, [{ x_q: f.x_q + m, y_q: f.y_q - m }], false, turn), null);
  assert.match(moveHint(game, rider, [{ x_q: f.x_q + m, y_q: f.y_q - m - 1 }], false, turn), /After turning/);
  assert.match(moveHint(game, rider, [{ x_q: f.x_q + m, y_q: f.y_q - m }], true, turn), /limited to S/);
  const foot = game.units.find((u) => u.seat_id === "seat-1" && u.profile_id === "warlord");
  const g = foot.figures[0];
  assert.match(moveHint(game, foot, [{ x_q: g.x_q + m, y_q: g.y_q + 100 }], false, turn), /moves L/);
});

test("clicking a unit lists the dice that can activate it and why it cannot manoeuvre", () => {
  const game = structuredClone(fixture.final.payload.game);
  const classes = { warlord: "hero", hearthguards: "hearthguards", warriors: "warriors", levies: "levies" };
  const own = (profile) => game.units.find((u) => u.seat_id === "seat-1" && u.profile_id === profile);
  const warlord = own("warlord");
  game.dice = game.dice.map((d, i) => d.seat_id === "seat-1" && i < 2
    ? { ...d, state: "placed", value: 1, ability_id: i === 0 ? "activate_hero_or_hearthguards" : "activate_warriors" } : d);
  assert.deepEqual(usableDice(game, warlord, classes).map((d) => d.ability_id), ["activate_hero_or_hearthguards"]);
  assert.deepEqual(usableDice(game, own("warriors"), classes).map((d) => d.ability_id), ["activate_warriors"]);
  // A lone Warlord on an empty, open table, with one enemy figure placed at a chosen distance.
  const L = 12 * 254;
  const f = warlord.figures[0];
  const foe = { ...game.units.find((u) => u.seat_id === "seat-2"), figures: [{ id: "foe", x_q: f.x_q, y_q: 0, radius_q: 125 }] };
  const at = (edge) => ({ ...game, terrain: [], units: [{ ...warlord, activations_this_turn: 0, fatigue: 0 },
    { ...foe, figures: [{ ...foe.figures[0], y_q: f.y_q + f.radius_q + 125 + edge }] }] });
  assert.equal(manoeuvreBlock(at(L + 1), at(L + 1).units[0]), null);
  assert.match(manoeuvreBlock(at(L), at(L).units[0]), /within L/);
  assert.match(manoeuvreBlock(at(L + 1), { ...warlord, activations_this_turn: 1 }), /first activation/);
  assert.match(manoeuvreBlock(at(L + 1), { ...warlord, fatigue: 3 }), /exhausted/);
  // During the manoeuvre the unit may come to exactly L, never closer (p.19).
  const far = at(L + 600);
  const towards = (dy) => [{ x_q: f.x_q, y_q: f.y_q + dy }];
  assert.equal(moveHint(far, far.units[0], towards(600), false, null, true), null);
  assert.match(moveHint(far, far.units[0], towards(601), false, null, true), /at least L/);
  assert.equal(moveHint(far, far.units[0], towards(601)), null);  // an ordinary move may close in
});
