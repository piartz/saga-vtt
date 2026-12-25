import assert from "node:assert/strict";
import { readFile } from "node:fs/promises";
import test from "node:test";
import ts from "typescript";

// The actual pure view reducer, checked against a shooting turn produced by the server tests.
const source = await readFile(new URL("../src/ui/sagaView.ts", import.meta.url), "utf8");
const { outputText } = ts.transpileModule(source, { compilerOptions: { module: ts.ModuleKind.ESNext, target: ts.ScriptTarget.ES2022 } });
const { deriveSagaView } = await import(`data:text/javascript;base64,${Buffer.from(outputText).toString("base64")}`);
const fixture = JSON.parse(await readFile(new URL("./fixtures/shooting.json", import.meta.url), "utf8"));
const index = (type, from = 0) => fixture.events.findIndex((e, i) => i >= from && e.type === type);
const viewAfter = (i) => deriveSagaView([fixture.initial, ...fixture.events.slice(0, i + 1)]);

test("shooting events produce the same public game as the server snapshot", () => {
  const events = [fixture.initial, ...fixture.events];
  const before = structuredClone(events);
  const view = deriveSagaView(events);
  assert.deepEqual(view.game, fixture.final.payload.game);
  assert.deepEqual(events, before, "derivation must not mutate server events");
  assert.equal(view.game.combat, null);
  assert.ok(view.game.last_combat);
});

test("a shot waits on each opportunity, then on the defender's casualty choice", () => {
  const started = viewAfter(index("SHOOTING_STARTED"));
  assert.equal(started.game.combat.step, "abilities");
  assert.equal(started.game.combat.next_seat_id, started.game.combat.attacker_seat_id);
  const bonus = index("COMBAT_ABILITY_TRIGGERED");
  const afterBonus = viewAfter(bonus);
  assert.equal(afterBonus.game.dice.find((d) => d.id === fixture.events[bonus].payload.die_id).state, "available");
  assert.equal(afterBonus.game.combat.next_seat_id, afterBonus.game.combat.defender_seat_id);
  const choosing = viewAfter(index("DEFENCE_ROLLED"));
  assert.equal(choosing.game.combat.step, "casualties");
  assert.equal(choosing.game.combat.suggested_casualty_ids.length, choosing.game.combat.casualties);
  const removed = index("CASUALTIES_REMOVED");
  const target = fixture.events[removed].payload.unit_id;
  const before = viewAfter(removed - 1).game.units.find((u) => u.id === target).figures.length;
  assert.equal(viewAfter(removed).game.units.find((u) => u.id === target).figures.length, before - 1);
});

test("a destroyed unit leaves the table and its friends nearby gain fatigue", () => {
  const destroyed = index("UNIT_DESTROYED");
  const view = viewAfter(destroyed + 1);
  assert.ok(!view.game.units.some((u) => u.id === fixture.events[destroyed].payload.unit_id));
  const tired = fixture.events.slice(destroyed).find((e) => e.type === "FATIGUE_CHANGED" && e.payload.reason === "unit_destroyed");
  assert.equal(view.game.units.find((u) => u.id === tired.payload.unit_id).fatigue, 1);
});

test("resync replay after a snapshot cannot apply combat events twice", () => {
  assert.deepEqual(deriveSagaView([fixture.final, ...fixture.events]).game, fixture.final.payload.game);
});
