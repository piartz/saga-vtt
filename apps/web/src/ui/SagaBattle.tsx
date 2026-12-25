import { useEffect, useRef, useState } from "react";
import type { CSSProperties, PointerEvent } from "react";
import type { CommandType, FigurePosition, SagaDie, SagaGame, SagaUnit } from "../protocol.generated";
import { cohesionLinks, dragFormation, referenceFigure, resetFormation } from "./deploymentDraft";
import type { Point } from "./deploymentDraft";
import { activatableUnits, faceOf, isMounted, moveHint, payableAbilities } from "./movementDraft";
import { TerrainLayer } from "./TerrainLayer";
import { moveSlowed } from "./terrainDraft";

// Pregame dice and the Orders/Activation turn loop (MVP M3). The server validates every command;
// highlights and move hints here are advisory.

type Theme = { surface: string; border: string; text: string; muted: string; inputBg: string; accent: string };
type Props = {
  game: SagaGame;
  seatId: string | null;
  canAct: boolean;
  apiBaseUrl: string;
  theme: Theme;
  lastError: string | null;
  command: (type: CommandType, payload: unknown) => void;
};
type Selection = { key: string; dieId: string | null; unitId: string | null; reclaim: string[]; aiming?: boolean };
type Drag = { pointerId: number; figureIndex: number | null; origin: Point; original: FigurePosition[] };

const NAMES: Record<string, string> = { warlord: "Warlord", hearthguards: "Hearthguards", warriors: "Warriors", levies: "Levies" };
const MARKS: Record<string, string> = { warlord: "W", hearthguards: "H", warriors: "W", levies: "L" };
const FACE_COLORS: Record<string, string> = { normal: "#cbd5e1", uncommon: "#7dd3fc", rare: "#fcd34d" };
const FACE_MARKS: Record<string, string> = { normal: "N", uncommon: "U", rare: "R" };
const SEAT_COLORS: Record<string, string> = { "seat-1": "#60a5fa", "seat-2": "#fb923c" };
const EXHAUSTED = 3;

function dieNumber(die: SagaDie): number {
  return Number(die.id.split("/").at(-1));
}

export function SagaBattle({ game, seatId, canAct, apiBaseUrl, theme, lastError, command }: Props) {
  const [troopClasses, setTroopClasses] = useState<Record<string, string>>({});
  const [ranged, setRanged] = useState<Set<string>>(new Set());
  const [picked, setPicked] = useState<{ key: string; ids: string[] } | null>(null);
  const [selection, setSelection] = useState<Selection>({ key: "", dieId: null, unitId: null, reclaim: [] });
  const [draft, setDraft] = useState<{ key: string; positions: FigurePosition[] } | null>(null);
  const [drag, setDrag] = useState<Drag | null>(null);
  const [tool, setTool] = useState<"unit" | "figure">("unit");
  const [zoom, setZoom] = useState(1);
  const boardRef = useRef<SVGSVGElement>(null);

  useEffect(() => {
    const controller = new AbortController();
    fetch(`${apiBaseUrl}/rules/packs/${game.pack_id}/${game.pack_version}`, { signal: controller.signal })
      .then((r) => r.json())
      .then((data: {
        profiles: { id: string; troop_class: string }[];
        loadouts: { id: string; equipment_ids: string[] }[];
        equipment: { id: string; ranged_range: string | null }[];
      }) => {
        setTroopClasses(Object.fromEntries(data.profiles.map((p) => [p.id, p.troop_class])));
        const shootingGear = new Set(data.equipment.filter((e) => e.ranged_range).map((e) => e.id));
        setRanged(new Set(data.loadouts.filter((l) => l.equipment_ids.some((e) => shootingGear.has(e))).map((l) => l.id)));
      })
      .catch(() => undefined);
    return () => controller.abort();
  }, [apiBaseUrl, game.pack_id, game.pack_version]);

  const b = game.board;
  const turn = game.turn;
  const step = turn?.step ?? null;
  const myTurn = !!turn && turn.active_seat_id === seatId;
  const active = canAct && myTurn;
  const pending = turn?.pending_activation ?? null;
  const pendingUnit = pending ? game.units.find((u) => u.id === pending.unit_id) : undefined;
  // Local choices belong to one step of one turn; a new step starts with a clean selection.
  const stepKey = `${turn?.number}:${step}:${pending?.unit_id ?? ""}`;
  const sel = selection.key === stepKey ? selection : { key: stepKey, dieId: null, unitId: null, reclaim: [] };
  const select = (change: Partial<Selection>) => setSelection({ ...sel, ...change });
  const draftKey = pending && turn ? `${turn.number}:${pending.unit_id}` : null;
  const positions = draft && draft.key === draftKey ? draft.positions
    : pendingUnit?.figures.map((f) => ({ x_q: f.x_q, y_q: f.y_q })) ?? null;

  const ownDice = game.dice.filter((d) => d.seat_id === seatId);
  const availableCount = ownDice.filter((d) => d.state === "available").length;
  const selectedDie = game.dice.find((d) => d.id === sel.dieId);
  const selectedUnit = game.units.find((u) => u.id === sel.unitId);
  const payable = selectedDie?.state === "inactive" ? payableAbilities(game, selectedDie) : [];
  const eligible = new Set(step === "activation" && !pending && selectedDie?.state === "placed"
    ? activatableUnits(game, selectedDie, seatId, troopClasses).map((u) => u.id) : []);
  const selectedAbility = game.battle_board.abilities.find((a) => a.id === selectedDie?.ability_id);
  const hint = pendingUnit && positions ? moveHint(game, pendingUnit, positions) : null;
  const slowed = !!pendingUnit && !!positions && moveSlowed(game, pendingUnit.figures, positions, pendingUnit.figures[0].radius_q);
  const allowanceInches = slowed ? 4 : pendingUnit && isMounted(game, pendingUnit) ? 12 : 6;
  const toRoll = turn ? Math.min(turn.dice_to_roll, availableCount + sel.reclaim.length) : 0;
  const row: CSSProperties = { display: "flex", flexWrap: "wrap", gap: 10, alignItems: "center" };
  const button = (chosen = false): CSSProperties => ({
    border: `1px solid ${chosen ? theme.accent : theme.border}`, borderRadius: 6, padding: "7px 12px",
    background: chosen ? theme.accent : theme.inputBg, color: chosen ? "#101827" : theme.text, cursor: "pointer",
  });
  const card: CSSProperties = { border: `1px solid ${theme.border}`, borderRadius: 8, padding: 10, background: theme.inputBg };

  function clickDie(die: SagaDie) {
    if (!active || die.seat_id !== seatId) return;
    if (step === "roll" && die.state === "placed") {
      select({ reclaim: sel.reclaim.includes(die.id) ? sel.reclaim.filter((id) => id !== die.id) : [...sel.reclaim, die.id] });
    } else if (die.state !== "available") {
      select({ dieId: sel.dieId === die.id ? null : die.id });
    }
  }

  function clickAbility(abilityId: string) {
    if (active && step === "orders" && selectedDie?.state === "inactive" && payable.includes(abilityId)) {
      command("PLACE_SAGA_DIE", { die_id: selectedDie.id, ability_id: abilityId });
    }
  }

  function activate(unit: SagaUnit, action: "move" | "rest" | "manoeuvre") {
    command("ACTIVATE_UNIT", { unit_id: unit.id, action, die_id: action === "manoeuvre" ? null : selectedDie?.id ?? null });
  }

  function clickUnit(unit: SagaUnit) {
    if (pending || combat) return;
    if (sel.aiming && selectedUnit && unit.seat_id !== seatId) {
      command("ACTIVATE_UNIT", { unit_id: selectedUnit.id, action: "shoot", die_id: selectedDie?.id ?? null, target_unit_id: unit.id });
      select({ aiming: false });
      return;
    }
    select({ unitId: unit.id, aiming: false });
  }

  // Combat (MVP M5a): both seats see the shooting attack; whoever has the opportunity acts.
  const combat = game.combat;
  const combatKey = combat ? `${combat.attacker_unit_id}:${combat.target_unit_id}:${combat.step}:${combat.casualties}` : "";
  const casualtyIds = combat?.step === "casualties"
    ? picked && picked.key === combatKey ? picked.ids : combat.suggested_casualty_ids : [];
  const myOpportunity = !!combat && canAct && combat.next_seat_id === seatId;
  const attacking = combat?.attacker_seat_id === seatId;
  const combatDice = game.dice.filter((d) => d.seat_id === seatId && d.state === "placed" &&
    game.battle_board.abilities.some((a) => a.id === d.ability_id &&
      a.timings.includes(attacking ? "shooting" : "shooting_reaction") && a.id === "combat_bonus"));
  const unitName = (id: string | undefined) => {
    const u = game.units.find((x) => x.id === id);
    return u ? `${NAMES[u.profile_id] ?? u.profile_id}${u.loadout_id.endsWith("bow") ? " (bows)" : ""} of ${u.seat_id}` : "a destroyed unit";
  };
  function toggleCasualty(figureId: string) {
    if (!combat || combat.step !== "casualties" || !myOpportunity) return;
    const ids = casualtyIds.includes(figureId) ? casualtyIds.filter((id) => id !== figureId)
      : [...casualtyIds, figureId].slice(-(combat.casualties ?? 0));
    setPicked({ key: combatKey, ids });
  }

  function confirmMove(stay = false) {
    if (!pendingUnit || !positions) return;
    command("MOVE_UNIT", { figures: pendingUnit.figures.map((f, i) => ({
      id: f.id, x_q: stay ? f.x_q : positions[i].x_q, y_q: stay ? f.y_q : positions[i].y_q,
    })) });
  }

  function point(event: PointerEvent): Point | null {
    const matrix = boardRef.current?.getScreenCTM();
    if (!matrix) return null;
    const p = new DOMPoint(event.clientX, event.clientY).matrixTransform(matrix.inverse());
    return { x: Math.round(p.x), y: Math.round(p.y) };
  }

  function startDrag(event: PointerEvent, unit: SagaUnit, index: number) {
    if (!active || !pendingUnit || unit.id !== pendingUnit.id || !positions || event.button !== 0) return;
    const p = point(event);
    if (!p) return;
    event.stopPropagation();
    boardRef.current?.setPointerCapture(event.pointerId);
    setDrag({ pointerId: event.pointerId, figureIndex: tool === "figure" ? index : null, origin: p, original: positions });
  }

  function pointerMove(event: PointerEvent<SVGSVGElement>) {
    if (!drag || drag.pointerId !== event.pointerId || !pendingUnit || !draftKey) return;
    const p = point(event);
    if (!p) return;
    const moved = dragFormation(drag.original, drag.origin, p, drag.figureIndex,
      pendingUnit.figures[0].radius_q, b.width_q, b.height_q);
    setDraft({ key: draftKey, positions: moved });
  }

  function pointerUp(event: PointerEvent<SVGSVGElement>) {
    if (!drag || drag.pointerId !== event.pointerId) return;
    setDrag(null);
    if (event.currentTarget.hasPointerCapture(event.pointerId)) event.currentTarget.releasePointerCapture(event.pointerId);
  }

  function dieChip(die: SagaDie) {
    const face = faceOf(game, die);
    const chosen = sel.dieId === die.id;
    const reclaiming = sel.reclaim.includes(die.id);
    const own = die.seat_id === seatId;
    return <button key={die.id} onClick={(e) => { e.stopPropagation(); clickDie(die); }} disabled={!own || !active}
      title={`Die ${dieNumber(die)}: ${die.value ?? "-"} (${face ?? "not rolled"})${reclaiming ? " · taking back" : ""}`}
      style={{ width: 38, height: 38, borderRadius: 7, fontWeight: 700, cursor: own && active ? "pointer" : "default",
        background: face ? FACE_COLORS[face] : theme.surface, color: "#101827", opacity: reclaiming ? 0.4 : 1,
        border: `3px solid ${chosen ? "#6ee7b7" : reclaiming ? "#fb7185" : "transparent"}` }}>
      {die.value}<span style={{ fontSize: 10 }}>{face ? FACE_MARKS[face] : ""}</span>
    </button>;
  }

  function boardColumn(seat: string) {
    const own = seat === seatId;
    const inactive = game.dice.filter((d) => d.seat_id === seat && d.state === "inactive").sort((x, y) => dieNumber(x) - dieNumber(y));
    const available = game.dice.filter((d) => d.seat_id === seat && d.state === "available").length;
    return <div key={seat} style={{ display: "grid", gap: 8, flex: "1 1 320px" }}>
      <strong style={{ color: SEAT_COLORS[seat] }}>{own ? "Your battle board" : `${seat} battle board`}</strong>
      {game.battle_board.abilities.map((a) => {
        const dice = game.dice.filter((d) => d.seat_id === seat && d.state === "placed" && d.ability_id === a.id)
          .sort((x, y) => dieNumber(x) - dieNumber(y));
        const target = own && active && step === "orders" && payable.includes(a.id);
        return <div key={a.id} onClick={() => clickAbility(a.id)} role={target ? "button" : undefined}
          style={{ ...card, cursor: target ? "pointer" : "default", border: `1px solid ${target ? "#6ee7b7" : theme.border}` }}>
          <div style={{ ...row, justifyContent: "space-between" }}>
            <strong>{a.name}</strong>
            <small style={{ color: theme.muted }}>{a.timings.join(" · ")} · {a.costs.map((c) => c.join("+")).join(" / ")}</small>
          </div>
          {dice.length > 0 && <div style={{ ...row, marginTop: 6 }}>{dice.map(dieChip)}</div>}
        </div>;
      })}
      <div style={row}>
        <span style={{ color: theme.muted }}>Rolled, not placed:</span>
        {inactive.length ? inactive.map(dieChip) : <span style={{ color: theme.muted }}>none</span>}
        <span style={{ color: theme.muted }}>· {available} available</span>
      </div>
    </div>;
  }

  const header = !turn ? "Battle" : turn.number === 0 ? "Pregame SAGA dice"
    : `Turn ${turn.number} · round ${Math.ceil(turn.number / 2)} · ${step === "activation" ? "Activation" : "Orders"}`;
  const status = !turn ? "" : turn.number === 0
    ? `${turn.active_seat_id} rolls three SAGA dice and places them all; they cannot trigger abilities.`
    : `${turn.active_seat_id === seatId ? "Your" : `${turn.active_seat_id}'s`} turn.`;

  return (
    <section style={{ border: `1px solid ${theme.border}`, borderRadius: 10, padding: 14, background: theme.surface, display: "grid", gap: 12 }}>
      <div style={{ ...row, justifyContent: "space-between" }}>
        <div><h2 style={{ margin: 0 }}>{header}</h2><small style={{ color: theme.muted }}>{status}</small></div>
        {turn && <strong style={{ color: myTurn ? "#6ee7b7" : theme.muted }}>{myTurn ? "Your turn" : `Waiting for ${turn.active_seat_id}`}</strong>}
      </div>
      {lastError && <div role="alert" style={{ color: "#fda4af", padding: 10, border: "1px solid #fb7185", borderRadius: 6 }}>{lastError}</div>}

      {turn && myTurn && step === "roll" && <div style={{ ...card, ...row, justifyContent: "space-between" }}>
        <span>{turn.number === 0 ? "Roll your three pregame dice." : <>You generate {turn.dice_to_roll} SAGA {turn.dice_to_roll === 1 ? "die" : "dice"}.
          Click dice on your board to take them back before rolling.</>}</span>
        <button style={button(true)} disabled={!active} onClick={() => command("ROLL_SAGA_DICE", { reclaim_die_ids: sel.reclaim })}>
          Roll {toRoll} {toRoll === 1 ? "die" : "dice"}
        </button>
      </div>}
      {turn && myTurn && step === "orders" && <div style={{ ...card, ...row, justifyContent: "space-between" }}>
        <span>{selectedDie?.state === "inactive" ? "Click a highlighted ability to place the die."
          : selectedAbility?.timings.includes("orders") && turn.number > 0 ? `Trigger ${selectedAbility.name}?`
            : "Select a rolled die, then the ability to place it on."}</span>
        <div style={row}>
          {selectedDie?.state === "placed" && selectedAbility?.timings.includes("orders") && turn.number > 0 &&
            <button style={button(true)} disabled={!active} onClick={() => command("TRIGGER_ORDERS_ABILITY", { die_id: selectedDie.id })}>
              Trigger {selectedAbility.name}</button>}
          <button style={button()} disabled={!active} onClick={() => command("END_ORDERS", {})}>
            {turn.number === 0 ? "Finish pregame placement" : "End Orders"}</button>
        </div>
      </div>}
      {myTurn && step === "activation" && !pending && !combat && <div style={{ ...card, display: "grid", gap: 8 }}>
        <span>{sel.aiming ? "Click the enemy unit to shoot at. Figures without range or sight do not shoot."
          : selectedDie ? eligible.size ? "Choose a highlighted unit, then move, rest, or shoot."
          : "That die cannot activate one of your units." : "Select a die on an Activation ability, or select a unit to manoeuvre."}</span>
        {selectedUnit && selectedUnit.seat_id === seatId && <div style={row}>
          <strong>{NAMES[selectedUnit.profile_id]} · unit {selectedUnit.id.split("/").at(-1)}</strong>
          {eligible.has(selectedUnit.id) && <>
            <button style={button(true)} disabled={!active || selectedUnit.fatigue >= EXHAUSTED} onClick={() => activate(selectedUnit, "move")}>Move</button>
            <button style={button()} disabled={!active || selectedUnit.activations_this_turn > 0} onClick={() => activate(selectedUnit, "rest")}>Rest</button>
            {ranged.has(selectedUnit.loadout_id) && <button style={button(!!sel.aiming)} disabled={!active || selectedUnit.fatigue >= EXHAUSTED}
              onClick={() => select({ aiming: !sel.aiming })}>{sel.aiming ? "Cancel shooting" : "Shoot"}</button>}
          </>}
          <button style={button()} disabled={!active || selectedUnit.activations_this_turn > 0 || selectedUnit.fatigue >= EXHAUSTED}
            onClick={() => activate(selectedUnit, "manoeuvre")}>Manoeuvre (free)</button>
        </div>}
        <div><button style={button()} disabled={!active} onClick={() => command("END_TURN", {})}>End turn</button></div>
      </div>}
      {myTurn && pendingUnit && <div style={{ ...card, display: "grid", gap: 8 }}>
        <span>{pending?.action === "manoeuvre" ? "Manoeuvre: stay further than L from every enemy figure."
          : `Move: each figure up to ${slowed ? "S (uneven or dangerous terrain)" : isMounted(game, pendingUnit) ? "L" : "M"}.`} Drag the unit, or choose Arrange figures.</span>
        <div style={row}>
          <button style={button(tool === "unit")} aria-pressed={tool === "unit"} onClick={() => setTool("unit")}>Move unit</button>
          <button style={button(tool === "figure")} aria-pressed={tool === "figure"} onClick={() => setTool("figure")}>Arrange figures</button>
          <button style={button(true)} disabled={!active || drag !== null} onClick={() => confirmMove()}>Confirm move</button>
          <button style={button()} disabled={!active || !positions || !draftKey} onClick={() => {
            if (positions && draftKey) setDraft({ key: draftKey, positions: resetFormation(positions, pendingUnit.figures[0].radius_q,
              { x0: 0, y0: 0, x1: b.width_q, y1: b.height_q }) });
          }}>Reset formation</button>
          <button style={button()} disabled={!active} onClick={() => setDraft(null)}>Back to start</button>
          <button style={button()} disabled={!active} onClick={() => confirmMove(true)}>Stay in place</button>
        </div>
        <div role="status" style={{ color: hint ? "#fda4af" : theme.muted }}>{hint ?? "The server checks paths, gaps between other units' figures, and cohesion."}</div>
      </div>}

      {combat && <div style={{ ...card, display: "grid", gap: 8, border: "1px solid #f59e0b" }}>
        <strong>Shooting: {unitName(combat.attacker_unit_id)} at {unitName(combat.target_unit_id)}</strong>
        <span>{combat.shooter_ids.length} {combat.shooter_ids.length === 1 ? "figure has" : "figures have"} range and sight:
          {" "}{combat.starting_pool} attack {combat.starting_pool === 1 ? "die" : "dice"}, now {combat.attack_dice} (at most {2 * combat.starting_pool}).
          {" "}Target Armour {combat.armour}{combat.cover !== "none" ? `, ${combat.cover} cover` : ""}; each defence die of {combat.save_on}+ cancels a hit.
          {combat.defence_bonus > 0 && ` Defence bonus dice: ${combat.defence_bonus}.`}</span>
        {combat.attack_rolls.length > 0 && <span>Attack rolls: {combat.attack_rolls.join(", ")} → {combat.hits} {combat.hits === 1 ? "hit" : "hits"}.
          {" "}{combat.defence_rolls.length > 0 && `Defence rolls: ${combat.defence_rolls.join(", ")} → ${combat.cancelled} cancelled.`}</span>}
        {combat.step === "abilities" && (myOpportunity ? <div style={row}>
          <span>Your opportunity:</span>
          {combatDice.map((d) => <button key={d.id} style={button(true)} onClick={() => command("TRIGGER_COMBAT_ABILITY", { die_id: d.id })}>
            Combat Bonus with {d.value} (+{faceOf(game, d) === "rare" ? 2 : 1} {attacking ? "attack" : "defence"} {faceOf(game, d) === "rare" ? "dice" : "die"})</button>)}
          {!attacking && (game.units.find((u) => u.id === combat.attacker_unit_id)?.fatigue ?? 0) > 0 &&
            <button style={button()} onClick={() => command("USE_ENEMY_FATIGUE", {})}>Use a fatigue of the shooters: +1 Armour</button>}
          <button style={button()} onClick={() => command("PASS_COMBAT", {})}>Pass</button>
        </div> : <span style={{ color: theme.muted }}>Waiting for {combat.next_seat_id} (Saga abilities and fatigue; two passes in a row roll the dice).</span>)}
        {combat.step === "casualties" && (myOpportunity ? <div style={row}>
          <span>Choose {combat.casualties} {combat.casualties === 1 ? "casualty" : "casualties"} on the board ({casualtyIds.length} chosen); the unit must keep its chain.</span>
          <button style={button(true)} disabled={casualtyIds.length !== combat.casualties}
            onClick={() => command("REMOVE_CASUALTIES", { figure_ids: casualtyIds })}>Remove casualties</button>
          <button style={button()} onClick={() => setPicked({ key: combatKey, ids: combat.suggested_casualty_ids })}>Suggest</button>
        </div> : <span style={{ color: theme.muted }}>Waiting for {combat.defender_seat_id} to remove {combat.casualties} {combat.casualties === 1 ? "casualty" : "casualties"}.</span>)}
      </div>}
      {!combat && game.last_combat && <small style={{ color: theme.muted }}>
        Last shooting: {game.last_combat.attack_rolls.join(", ") || "no dice"} against Armour {game.last_combat.armour} → {game.last_combat.hits} {game.last_combat.hits === 1 ? "hit" : "hits"};
        {" "}defence {game.last_combat.defence_rolls.join(", ") || "none"} ({game.last_combat.save_on}+) → {game.last_combat.cancelled} cancelled;
        {" "}{game.last_combat.casualty_ids.length} {game.last_combat.casualty_ids.length === 1 ? "casualty" : "casualties"}{game.last_combat.destroyed ? ", unit destroyed" : ""}.
      </small>}

      <div style={row}>
        <span style={{ color: theme.muted, fontSize: 12 }}>Grid: S (4 inches) · blue: seat-1 · orange: seat-2 · numbers: fatigue</span>
        <button style={button()} aria-label="Zoom out" disabled={zoom === 1} onClick={() => setZoom(Math.max(1, zoom - 0.5))}>−</button>
        <span>{Math.round(zoom * 100)}%</span>
        <button style={button()} aria-label="Zoom in" disabled={zoom === 3} onClick={() => setZoom(Math.min(3, zoom + 0.5))}>+</button>
      </div>
      <div style={{ overflow: "auto", maxHeight: "75vh", border: `1px solid ${theme.border}`, borderRadius: 8 }}>
        <svg ref={boardRef} role="img" aria-label="SAGA battlefield" viewBox={`0 0 ${b.width_q} ${b.height_q}`}
          onPointerMove={pointerMove} onPointerUp={pointerUp} onPointerCancel={() => setDrag(null)}
          style={{ display: "block", width: `min(${zoom * 100}%, ${zoom * 100}vh)`, margin: "0 auto", background: theme.inputBg, touchAction: "none" }}>
          <rect width={b.width_q} height={b.height_q} fill={theme.inputBg} />
          {Array.from({ length: 13 }, (_, i) => <line key={`x${i}`} x1={i * 4 * b.q_per_inch} x2={i * 4 * b.q_per_inch} y2={b.height_q} stroke={theme.border} strokeWidth={8} />)}
          {Array.from({ length: 10 }, (_, i) => <line key={`y${i}`} y1={i * 4 * b.q_per_inch} y2={i * 4 * b.q_per_inch} x2={b.width_q} stroke={theme.border} strokeWidth={8} />)}
          <g style={{ pointerEvents: "none" }}><TerrainLayer game={game} textColor={theme.text} /></g>
          {pendingUnit && positions && <g style={{ pointerEvents: "none" }}>
            {pendingUnit.figures.map((f, i) => <g key={f.id}>
              <circle cx={f.x_q} cy={f.y_q} r={allowanceInches * b.q_per_inch} fill="none"
                stroke="#6ee7b7" strokeWidth={6} strokeDasharray="30 40" opacity={0.25} />
              <line x1={f.x_q} y1={f.y_q} x2={positions[i].x_q} y2={positions[i].y_q} stroke="#6ee7b7" strokeWidth={14} opacity={0.6} />
            </g>)}
            {cohesionLinks(positions, 2 * b.q_per_inch + 2 * pendingUnit.figures[0].radius_q).map(([i, j]) =>
              <line key={`${i}:${j}`} x1={positions[i].x_q} y1={positions[i].y_q} x2={positions[j].x_q} y2={positions[j].y_q} stroke="#6ee7b7" strokeWidth={18} opacity={0.4} />)}
            {(() => {
              const radius = (isMounted(game, pendingUnit) ? 6 : 4) * b.q_per_inch;
              const ref = referenceFigure(positions, radius, pendingUnit.figures[0].radius_q);
              return ref >= 0 && positions.length > 1 && <circle cx={positions[ref].x_q} cy={positions[ref].y_q} r={radius}
                fill="none" stroke="#6ee7b7" strokeWidth={10} strokeDasharray="40 35" opacity={0.5} />;
            })()}
          </g>}
          {game.units.map((unit) => {
            const isPending = unit.id === pendingUnit?.id;
            const highlighted = eligible.has(unit.id) || unit.id === sel.unitId || unit.id === combat?.attacker_unit_id ||
              (!!sel.aiming && unit.seat_id !== seatId);
            const shown = isPending && positions ? positions : unit.figures;
            return <g key={unit.id}>
              {unit.figures.map((f, index) => <g key={f.id} onPointerDown={(e) => startDrag(e, unit, index)}
                onClick={() => { if (combat?.step === "casualties" && unit.id === combat.target_unit_id) toggleCasualty(f.id); else clickUnit(unit); }}
                style={{ cursor: isPending && active ? "grab" : "pointer" }}>
                <circle cx={shown[index].x_q} cy={shown[index].y_q} r={f.radius_q + (highlighted ? 28 : 0)}
                  fill={isPending && hint ? "#fb7185" : SEAT_COLORS[unit.seat_id] ?? theme.accent}
                  fillOpacity={unit.fatigue >= EXHAUSTED ? 0.35 : 0.85}
                  stroke={casualtyIds.includes(f.id) ? "#f43f5e" : unit.id === combat?.target_unit_id ? "#f59e0b" : highlighted ? "#6ee7b7" : theme.text}
                  strokeWidth={casualtyIds.includes(f.id) || unit.id === combat?.target_unit_id || highlighted ? 22 : 10} />
                <text x={shown[index].x_q} y={shown[index].y_q + 48} textAnchor="middle" fill="#101827" fontSize={140} fontWeight={700}
                  style={{ pointerEvents: "none", userSelect: "none" }}>{MARKS[unit.profile_id] ?? "•"}</text>
                <title>{NAMES[unit.profile_id]} · {unit.seat_id} · fatigue {unit.fatigue}</title>
              </g>)}
              {unit.fatigue > 0 && <g style={{ pointerEvents: "none" }}>
                <circle cx={shown[0].x_q + 170} cy={shown[0].y_q - 170} r={90} fill="#f43f5e" />
                <text x={shown[0].x_q + 170} y={shown[0].y_q - 130} textAnchor="middle" fill="white" fontSize={120} fontWeight={700}>{unit.fatigue}</text>
              </g>}
            </g>;
          })}
        </svg>
      </div>

      <div style={{ ...row, alignItems: "flex-start" }}>
        {[...new Set(game.dice.map((d) => d.seat_id))].sort((x, y) => (x === seatId ? -1 : y === seatId ? 1 : x.localeCompare(y))).map(boardColumn)}
      </div>

      <div style={{ display: "grid", gap: 6 }}>
        <strong>Units</strong>
        {game.units.map((unit) => <button key={unit.id} onClick={() => clickUnit(unit)}
          style={{ ...button(unit.id === sel.unitId), textAlign: "left", opacity: unit.fatigue >= EXHAUSTED ? 0.7 : 1 }}>
          {unit.seat_id === seatId ? "You" : unit.seat_id} · {NAMES[unit.profile_id]}{isMounted(game, unit) ? " (mounted)" : ""} · {unit.figures.length} {unit.figures.length === 1 ? "figure" : "figures"}
          {" "}· fatigue {unit.fatigue}{unit.fatigue >= EXHAUSTED ? " (exhausted)" : ""}
          {unit.activations_this_turn > 0 ? ` · activated ${unit.activations_this_turn}× this turn` : ""}
        </button>)}
      </div>
    </section>
  );
}
