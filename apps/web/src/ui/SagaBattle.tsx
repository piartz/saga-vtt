import { useEffect, useRef, useState } from "react";
import type { CSSProperties, DragEvent, PointerEvent } from "react";
import type { CommandType, FigurePosition, FreeGrant, SagaDie, SagaGame, SagaUnit } from "../protocol.generated";
import { cohesionLinks, dragFormation, referenceFigure, resetFormation } from "./deploymentDraft";
import type { Point } from "./deploymentDraft";
import {
  activatableUnits, bendVector, faceOf, freeGrants, isMounted, manoeuvreBlock, moveHint, payableAbilities, usableDice,
} from "./movementDraft";
import type { Turn } from "./movementDraft";
import { TerrainLayer } from "./TerrainLayer";
import { casualtyChooser, CombatPanel } from "./CombatPanel";
import { guardRoom, ownLosses } from "./casualties";
import { draftCommand, liveDraft, placeInDraft } from "./diceDraft";
import type { Placements } from "./diceDraft";
import { massacrePoints, TURN_LIMIT } from "./scoring";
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
type Picked = { key: string; ids: string[]; guards: string[]; resilience: number };
type Selection = {
  key: string; dieId: string | null; unitId: string | null; reclaim: string[]; aiming?: "shoot" | "charge" | null;
  grant?: FreeGrant | null;
};
type Drag = { pointerId: number; figureIndex: number | null; origin: Point; original: FigurePosition[] };

const NAMES: Record<string, string> = { warlord: "Warlord", hearthguards: "Hearthguards", warriors: "Warriors", levies: "Levies" };
const MARKS: Record<string, string> = { warlord: "W", hearthguards: "H", warriors: "W", levies: "L" };
const FACE_COLORS: Record<string, string> = { normal: "#cbd5e1", uncommon: "#7dd3fc", rare: "#fcd34d" };
const FACE_MARKS: Record<string, string> = { normal: "N", uncommon: "U", rare: "R" };
const SEAT_COLORS: Record<string, string> = { "seat-1": "#60a5fa", "seat-2": "#fb923c" };
const EXHAUSTED = 3;
const GRANT_NAMES: Record<FreeGrant["rule_id"], string> = { determination: "Determination", we_obey: "We Obey" };
const RESPONSE_ACTIONS: Record<string, string> = { move: "move", manoeuvre: "manoeuvre", charge: "charge", shoot: "shoot at", rest: "rest" };

function dieNumber(die: SagaDie): number {
  return Number(die.id.split("/").at(-1));
}

export function SagaBattle({ game, seatId, canAct, apiBaseUrl, theme, lastError, command }: Props) {
  const [troopClasses, setTroopClasses] = useState<Record<string, string>>({});
  const [rulesByProfile, setRulesByProfile] = useState<Record<string, string[]>>({});
  const [ranged, setRanged] = useState<Set<string>>(new Set());
  const [picked, setPicked] = useState<Picked | null>(null);
  const [selection, setSelection] = useState<Selection>({ key: "", dieId: null, unitId: null, reclaim: [] });
  // ``turn``: the first M stick when a mounted unit splits its L move (p.17).
  const [draft, setDraft] = useState<{ key: string; positions: FigurePosition[]; turn?: Turn | null } | null>(null);
  const [bendingKey, setBendingKey] = useState<string | null>(null);
  // Dice placement is a local draft until confirmed (drag and drop, or click a die then an ability).
  const [dicePlan, setDicePlan] = useState<{ key: string; placements: Placements } | null>(null);
  const [draggingDie, setDraggingDie] = useState<string | null>(null);
  const [placeError, setPlaceError] = useState<string | null>(null);
  // Conceding takes two deliberate steps: open the confirmation, then type CONCEDE.
  const [conceding, setConceding] = useState(false);
  const [concedeText, setConcedeText] = useState("");
  const [drag, setDrag] = useState<Drag | null>(null);
  const [tool, setTool] = useState<"unit" | "figure">("unit");
  const [zoom, setZoom] = useState(1);
  const boardRef = useRef<SVGSVGElement>(null);

  useEffect(() => {
    const controller = new AbortController();
    fetch(`${apiBaseUrl}/rules/packs/${game.pack_id}/${game.pack_version}`, { signal: controller.signal })
      .then((r) => r.json())
      .then((data: {
        profiles: { id: string; troop_class: string; special_rule_ids: string[] }[];
        loadouts: { id: string; equipment_ids: string[] }[];
        equipment: { id: string; ranged_range: string | null }[];
      }) => {
        setTroopClasses(Object.fromEntries(data.profiles.map((p) => [p.id, p.troop_class])));
        setRulesByProfile(Object.fromEntries(data.profiles.map((p) => [p.id, p.special_rule_ids])));
        const shootingGear = new Set(data.equipment.filter((e) => e.ranged_range).map((e) => e.id));
        setRanged(new Set(data.loadouts.filter((l) => l.equipment_ids.some((e) => shootingGear.has(e))).map((l) => l.id)));
      })
      .catch(() => undefined);
    return () => controller.abort();
  }, [apiBaseUrl, game.pack_id, game.pack_version]);

  const b = game.board;
  const turn = game.turn;
  const step = turn?.step ?? null;
  const ended = game.phase === "ended";
  const myTurn = !!turn && turn.active_seat_id === seatId && !ended;
  const active = canAct && myTurn;
  const pending = turn?.pending_activation ?? null;
  const pendingUnit = pending ? game.units.find((u) => u.id === pending.unit_id) : undefined;
  const reduced = !!pending?.reduced;
  // The opponent may spend the activated unit's fatigue before it acts (P08.1).
  const response = ended ? null : turn?.pending_response ?? null;
  const responseUnit = response ? game.units.find((u) => u.id === response.unit_id) : undefined;
  // Local choices belong to one step of one turn; a new step starts with a clean selection.
  const stepKey = `${turn?.number}:${step}:${pending?.unit_id ?? ""}`;
  const sel = selection.key === stepKey ? selection : { key: stepKey, dieId: null, unitId: null, reclaim: [] };
  const select = (change: Partial<Selection>) => setSelection({ ...sel, ...change });
  // One draft per activation: a later move or charge of the same unit starts afresh.
  const draftKey = pending && turn && pendingUnit
    ? `${turn.number}:${pending.unit_id}:${pendingUnit.activations_this_turn}:${pending.action}` : null;
  const charging = pending?.action === "charge";
  // A charge starts from the server's suggested placement; a move starts where the unit stands.
  const startPositions = pendingUnit?.figures.map((f) => {
    const suggested = charging ? pending?.suggested_figures.find((s) => s.id === f.id) : undefined;
    return { x_q: suggested?.x_q ?? f.x_q, y_q: suggested?.y_q ?? f.y_q };
  }) ?? null;
  const positions = draft && draft.key === draftKey ? draft.positions : startPositions;
  const turnLeg = draft && draft.key === draftKey ? draft.turn ?? null : null;
  const bending = !!draftKey && bendingKey === draftKey;
  const setBending = (on: boolean) => setBendingKey(on ? draftKey : null);
  const vias = turnLeg && pendingUnit ? pendingUnit.figures.map((f) => ({ x_q: f.x_q + turnLeg.dx, y_q: f.y_q + turnLeg.dy })) : null;

  const ownDice = game.dice.filter((d) => d.seat_id === seatId);
  // The draft belongs to this Orders step and these rolled dice; new rolls start a new one.
  const planKey = `${turn?.number}:${step}:${ownDice.filter((d) => d.state === "inactive").map((d) => d.id).join(",")}`;
  const placements = dicePlan && dicePlan.key === planKey ? liveDraft(game, seatId, dicePlan.placements) : {};
  const draftCount = Object.keys(placements).length;
  const availableCount = ownDice.filter((d) => d.state === "available").length;
  // A die spent by an activation (even a cancelled one) is back among the available dice: no longer selected.
  const selectedDie = game.dice.find((d) => d.id === sel.dieId && d.state !== "available");
  const selectedUnit = game.units.find((u) => u.id === sel.unitId);
  const payable = selectedDie?.state === "inactive" ? payableAbilities(game, selectedDie) : [];
  const eligible = new Set(step === "activation" && !pending && selectedDie?.state === "placed"
    ? activatableUnits(game, selectedDie, seatId, troopClasses).map((u) => u.id) : []);
  const selectedAbility = game.battle_board.abilities.find((a) => a.id === selectedDie?.ability_id);
  // Free activations from Determination or We Obey (P11.1); a used one drops out of the list.
  const grants = step === "activation" && !pending && !response && selectedUnit && selectedUnit.seat_id === seatId
    ? freeGrants(game, selectedUnit, rulesByProfile) : [];
  const chosenGrant = grants.find((g) => g.rule_id === sel.grant?.rule_id && g.source_unit_id === sel.grant?.source_unit_id) ?? null;
  // Clicking one of your units shows what can activate it; the die it would spend defaults to the first that can.
  const ownSelected = selectedUnit && selectedUnit.seat_id === seatId ? selectedUnit : undefined;
  const unitDice = ownSelected ? usableDice(game, ownSelected, troopClasses) : [];
  const spendDie = chosenGrant ? null : unitDice.find((d) => d.id === selectedDie?.id) ?? unitDice[0] ?? null;
  const manoeuvreWhy = ownSelected ? manoeuvreBlock(game, ownSelected) : null;
  const hint = pendingUnit && positions && !charging
    ? moveHint(game, pendingUnit, positions, reduced, turnLeg, pending?.action === "manoeuvre") : null;
  const slowed = !!pendingUnit && !!positions && !turnLeg && moveSlowed(game, pendingUnit.figures, positions, pendingUnit.figures[0].radius_q);
  const allowanceInches = slowed || reduced ? 4 : turnLeg ? 6 : pendingUnit && isMounted(game, pendingUnit) ? 12 : 6;
  // Only an unlimited L move can split into two M moves; charges never do (p.17, R23).
  const canBend = !!pendingUnit && !charging && !reduced && isMounted(game, pendingUnit);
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
      select({ dieId: sel.dieId === die.id ? null : die.id, grant: null });
    }
  }

  function putDie(dieId: string, abilityId: string | null) {
    const next = placeInDraft(game, seatId, placements, dieId, abilityId);
    if (typeof next === "string") {
      setPlaceError(next);
      return;
    }
    setDicePlan({ key: planKey, placements: next });
    setPlaceError(null);
    select({ dieId: null });
  }

  function clickAbility(abilityId: string) {
    if (active && step === "orders" && selectedDie?.state === "inactive") putDie(selectedDie.id, abilityId);
  }

  const canDrag = (die: SagaDie) => active && step === "orders" && die.seat_id === seatId && die.state === "inactive";
  const dragProps = (die: SagaDie) => canDrag(die) ? {
    draggable: true,
    onDragStart: (e: DragEvent) => { e.dataTransfer.setData("text/plain", die.id); e.dataTransfer.effectAllowed = "move"; setDraggingDie(die.id); },
    onDragEnd: () => setDraggingDie(null),
  } : {};
  const dragged = game.dice.find((d) => d.id === draggingDie);
  const dropProps = (abilityId: string | null) => ({
    onDragOver: (e: DragEvent) => {
      if (dragged && (abilityId === null ? !!placements[dragged.id] : payableAbilities(game, dragged).includes(abilityId))) {
        e.preventDefault();
        e.dataTransfer.dropEffect = "move";
      }
    },
    onDrop: (e: DragEvent) => {
      e.preventDefault();
      const id = e.dataTransfer.getData("text/plain") || draggingDie;
      if (id) putDie(id, abilityId);
      setDraggingDie(null);
    },
  });

  function activate(unit: SagaUnit, action: "move" | "rest" | "manoeuvre") {
    const grant = action === "manoeuvre" ? null : chosenGrant;
    command("ACTIVATE_UNIT", { unit_id: unit.id, action, die_id: action === "manoeuvre" || grant ? null : spendDie?.id ?? null, grant });
  }

  function unitInfo(unit: SagaUnit) {
    return `${unitName(unit.id)} · ${unit.figures.length} ${unit.figures.length === 1 ? "figure" : "figures"} · fatigue ${unit.fatigue}`
      + `${unit.fatigue >= EXHAUSTED ? " (exhausted)" : ""}.`;
  }

  /** What an activation of ``unit`` would cost or risk, before the player commits (pp.31-32). */
  function activationNotes(unit: SagaUnit): string[] {
    const notes: string[] = [];
    if (unit.fatigue >= EXHAUSTED) notes.push("Exhausted: it can only rest, which removes one fatigue.");
    else if (unit.move_charge_shoot_this_turn > 0) {
      notes.push(`Moving, charging, or shooting again this turn will add 1 fatigue after the activation${unit.fatigue + 1 >= EXHAUSTED ? ", leaving it exhausted" : ""}.`);
    }
    if (unit.fatigue >= 1) {
      notes.push(`When it activates, your opponent may spend its fatigue: ${unit.fatigue >= 2 ? "two to cancel the activation, or " : ""}one to limit a move or charge to S.`);
    }
    return notes;
  }

  function clickUnit(unit: SagaUnit) {
    if (pending || combat || response) return;
    if (sel.aiming && selectedUnit && unit.seat_id !== seatId) {
      command("ACTIVATE_UNIT", {
        unit_id: selectedUnit.id, action: sel.aiming, die_id: chosenGrant ? null : spendDie?.id ?? null, target_unit_id: unit.id,
        grant: chosenGrant,
      });
      select({ aiming: null });
      return;
    }
    select({ unitId: unit.id, aiming: null, grant: unit.id === sel.unitId ? sel.grant : null });
  }

  // Combat (MVP M5): both seats see the shooting or melee; whoever has the opportunity acts.
  const combat = game.combat;
  const chooser = casualtyChooser(game);
  const combatKey = combat ? `${combat.kind}:${combat.attacker_unit_id}:${combat.target_unit_id}:${chooser?.unitId}:${chooser?.count}` : "";
  const current = picked && picked.key === combatKey ? picked : null;
  // Resilience and Bodyguards (P11.2) reduce how many of its own figures the unit must remove.
  const prevention = chooser?.prevention ?? null;
  const resilience = current?.resilience ?? 0;
  const guardIds = current?.guards ?? [];
  const ownCount = !chooser ? 0 : prevention
    ? ownLosses(chooser.count, chooser.size, prevention.resilience_x, resilience, guardIds.length) : chooser.count;
  const casualtyIds = !chooser ? [] : current && (!prevention || current.ids.length === ownCount)
    ? current.ids : chooser.suggested.slice(0, ownCount);
  const myOpportunity = !!combat && canAct && combat.next_seat_id === seatId;
  const choose = (change: Partial<Omit<Picked, "key">>) =>
    setPicked({ key: combatKey, ids: casualtyIds, guards: guardIds, resilience, ...change });
  const unitName = (id: string | undefined) => {
    const u = game.units.find((x) => x.id === id);
    return u ? `${NAMES[u.profile_id] ?? u.profile_id}${u.loadout_id.endsWith("bow") ? " (bows)" : ""} of ${u.seat_id}` : "a destroyed unit";
  };
  function toggleCasualty(figureId: string) {
    if (!chooser || !myOpportunity) return;
    if (ownCount === 0) return;
    const ids = casualtyIds.includes(figureId) ? casualtyIds.filter((id) => id !== figureId)
      : [...casualtyIds, figureId].slice(-ownCount);
    choose({ ids });
  }
  function toggleGuard(figureId: string) {
    if (!chooser || !prevention || !myOpportunity) return;
    const guards = guardIds.includes(figureId) ? guardIds.filter((id) => id !== figureId)
      : [...guardIds, figureId].slice(-guardRoom(chooser.count, prevention, resilience));
    choose({ guards, ids: [] });
  }
  function setResilience(exchanges: number) {
    if (!chooser || !prevention) return;
    choose({ resilience: exchanges, guards: guardIds.slice(0, guardRoom(chooser.count, prevention, exchanges)), ids: [] });
  }

  function confirmMove(stay = false) {
    if (!pendingUnit || !positions) return;
    if (charging && pending) {
      // Charges keep the suggested move order: the first figure is the one in contact.
      const at = new Map(pendingUnit.figures.map((f, i) => [f.id, positions[i]]));
      command("CHARGE_UNIT", { figures: pending.suggested_figures.map((s) => ({ id: s.id, ...at.get(s.id)! })) });
      return;
    }
    command("MOVE_UNIT", {
      figures: pendingUnit.figures.map((f, i) => ({
        id: f.id, x_q: stay ? f.x_q : positions[i].x_q, y_q: stay ? f.y_q : positions[i].y_q,
      })),
      vias: stay || !vias ? [] : pendingUnit.figures.map((f, i) => ({ id: f.id, ...vias[i] })),
    });
  }

  function point(event: PointerEvent): Point | null {
    const matrix = boardRef.current?.getScreenCTM();
    if (!matrix) return null;
    const p = new DOMPoint(event.clientX, event.clientY).matrixTransform(matrix.inverse());
    return { x: Math.round(p.x), y: Math.round(p.y) };
  }

  function startDrag(event: PointerEvent, unit: SagaUnit, index: number) {
    if (!active || response || !pendingUnit || unit.id !== pendingUnit.id || !positions || event.button !== 0) return;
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
    setDraft({ key: draftKey, positions: moved, turn: turnLeg });
  }

  function pointerUp(event: PointerEvent<SVGSVGElement>) {
    if (!drag || drag.pointerId !== event.pointerId) return;
    setDrag(null);
    if (bending && pendingUnit && positions && draftKey && drag.figureIndex === null) {
      // The drag only gives the direction: the unit goes a full M that way, then moves on from there.
      const leg = bendVector(positions[0].x_q - pendingUnit.figures[0].x_q, positions[0].y_q - pendingUnit.figures[0].y_q, 6 * b.q_per_inch);
      if (leg) setDraft({ key: draftKey, turn: leg, positions: pendingUnit.figures.map((f) => ({ x_q: f.x_q + leg.dx, y_q: f.y_q + leg.dy })) });
      setBending(false);
    }
    if (event.currentTarget.hasPointerCapture(event.pointerId)) event.currentTarget.releasePointerCapture(event.pointerId);
  }

  function dieChip(die: SagaDie, draft = false) {
    const face = faceOf(game, die);
    const chosen = sel.dieId === die.id;
    const reclaiming = sel.reclaim.includes(die.id);
    const own = die.seat_id === seatId;
    return <button key={die.id} onClick={(e) => { e.stopPropagation(); clickDie(die); }} disabled={!own || !active}
      {...dragProps(die)}
      title={`Die ${dieNumber(die)}: ${die.value ?? "-"} (${face ?? "not rolled"})${reclaiming ? " · taking back" : ""}${draft ? " · not confirmed yet" : ""}`}
      style={{ width: 38, height: 38, borderRadius: 7, fontWeight: 700, cursor: canDrag(die) ? "grab" : own && active ? "pointer" : "default",
        background: face ? FACE_COLORS[face] : theme.surface, color: "#101827", opacity: reclaiming || draggingDie === die.id ? 0.4 : 1,
        border: `3px ${draft ? "dashed" : "solid"} ${chosen ? "#6ee7b7" : reclaiming ? "#fb7185" : draft ? "#101827" : "transparent"}` }}>
      {die.value}<span style={{ fontSize: 10 }}>{face ? FACE_MARKS[face] : ""}</span>
    </button>;
  }

  function boardColumn(seat: string) {
    const own = seat === seatId;
    const inactive = game.dice.filter((d) => d.seat_id === seat && d.state === "inactive" && !(own && placements[d.id]))
      .sort((x, y) => dieNumber(x) - dieNumber(y));
    const available = game.dice.filter((d) => d.seat_id === seat && d.state === "available").length;
    return <div key={seat} style={{ display: "grid", gap: 8, flex: "1 1 320px" }}>
      <strong style={{ color: SEAT_COLORS[seat] }}>{own ? "Your battle board" : `${seat} battle board`}</strong>
      {game.battle_board.abilities.map((a) => {
        const dice = game.dice.filter((d) => d.seat_id === seat && d.state === "placed" && d.ability_id === a.id)
          .sort((x, y) => dieNumber(x) - dieNumber(y));
        const drafted = own ? game.dice.filter((d) => placements[d.id] === a.id).sort((x, y) => dieNumber(x) - dieNumber(y)) : [];
        const target = own && active && step === "orders"
          && (payable.includes(a.id) || (!!dragged && payableAbilities(game, dragged).includes(a.id)));
        return <div key={a.id} onClick={() => clickAbility(a.id)} role={target ? "button" : undefined} aria-label={own ? `Ability ${a.name}` : undefined}
          {...(own ? dropProps(a.id) : {})}
          style={{ ...card, cursor: target ? "pointer" : "default", border: `1px ${dragged && target ? "dashed" : "solid"} ${target ? "#6ee7b7" : theme.border}` }}>
          <div style={{ ...row, justifyContent: "space-between" }}>
            <strong>{a.name}</strong>
            <small style={{ color: theme.muted }}>{a.timings.join(" · ")} · {a.costs.map((c) => c.join("+")).join(" / ")}</small>
          </div>
          {dice.length + drafted.length > 0 && <div style={{ ...row, marginTop: 6 }}>
            {dice.map((d) => dieChip(d))}{drafted.map((d) => dieChip(d, true))}</div>}
        </div>;
      })}
      <div style={{ ...row, padding: 6, borderRadius: 8, border: `1px dashed ${own && dragged && placements[dragged.id] ? "#6ee7b7" : "transparent"}` }}
        aria-label={own ? "Rolled dice" : undefined} {...(own ? dropProps(null) : {})}
        onClick={() => { if (own && selectedDie && placements[selectedDie.id]) putDie(selectedDie.id, null); }}>
        <span style={{ color: theme.muted }}>Rolled, not placed:</span>
        {inactive.length ? inactive.map((d) => dieChip(d)) : <span style={{ color: theme.muted }}>none</span>}
        <span style={{ color: theme.muted }}>· {available} available</span>
      </div>
    </div>;
  }

  // During your Orders the battle boards come before the battlefield, next to the placement controls.
  const ordersFirst = myTurn && (step === "roll" || step === "orders");
  const boards = <div style={{ ...row, alignItems: "flex-start" }}>
    {[...new Set(game.dice.map((d) => d.seat_id))].sort((x, y) => (x === seatId ? -1 : y === seatId ? 1 : x.localeCompare(y))).map(boardColumn)}
  </div>;

  const header = ended ? "Game over" : !turn ? "Battle" : turn.number === 0 ? "Pregame SAGA dice"
    : `Turn ${turn.number} of ${TURN_LIMIT} · round ${Math.ceil(turn.number / 2)} · ${step === "activation" ? "Activation" : "Orders"}`;
  const status = ended || !turn ? "" : turn.number === 0
    ? `${turn.active_seat_id} rolls three SAGA dice and places them all; they cannot trigger abilities.`
    : `${turn.active_seat_id === seatId ? "Your" : `${turn.active_seat_id}'s`} turn.`;
  const seats = [...new Set(game.dice.map((d) => d.seat_id))].sort();
  const live = seats.map((seat) => massacrePoints(game, troopClasses, seat));
  const result = game.result;
  const reasons: Record<string, string> = {
    turn_limit: "after six turns each",
    no_saga_dice: "the losing warband generated no SAGA dice at the start of its turn",
    concession: "the other player conceded",
  };

  return (
    <section style={{ border: `1px solid ${theme.border}`, borderRadius: 10, padding: 14, background: theme.surface, display: "grid", gap: 12 }}>
      <div style={{ ...row, justifyContent: "space-between" }}>
        <div><h2 style={{ margin: 0 }}>{header}</h2><small style={{ color: theme.muted }}>{status}</small></div>
        <div style={{ ...row, justifyContent: "flex-end" }}>
          {turn && !ended && <strong style={{ color: myTurn ? "#6ee7b7" : theme.muted }}>{myTurn ? "Your turn" : `Waiting for ${turn.active_seat_id}`}</strong>}
        </div>
      </div>
      {!ended && <small style={{ color: theme.muted }}>Massacre points so far: {live.map((sc) => `${sc.seat_id} ${sc.points}`).join(" · ")}
        {" "}(a win needs at least 8 and a lead of 2 after turn {TURN_LIMIT})</small>}
      {result && <div role="status" style={{ ...card, display: "grid", gap: 8, border: `2px solid ${theme.accent}` }}>
        <h3 style={{ margin: 0 }}>{result.winner_seat_id ? `${result.winner_seat_id === seatId ? "You win" : `${result.winner_seat_id} wins`}` : "Draw"}</h3>
        <span>{result.reason === "turn_limit" && !result.winner_seat_id ? "After six turns each, neither side reached 8 massacre points with a lead of 2."
          : `Game over: ${reasons[result.reason]}.`} Turns played: {result.turns_played}.</span>
        <table style={{ borderCollapse: "collapse" }}>
          <thead><tr>{["Seat", "Heroes", "Hearthguards", "Warriors", "Levies", "Units destroyed", "Total"].map((h) =>
            <th key={h} style={{ textAlign: "left", padding: "4px 10px", color: theme.muted }}>{h}</th>)}</tr></thead>
          <tbody>{result.scores.map((sc) => <tr key={sc.seat_id}>
            {[sc.seat_id, sc.heroes, sc.hearthguards, sc.warriors, sc.levies, sc.destroyed_units].map((v, i) =>
              <td key={i} style={{ padding: "4px 10px" }}>{v}</td>)}
            <td style={{ padding: "4px 10px", fontWeight: 700 }}>{sc.points}</td>
          </tr>)}</tbody>
        </table>
        <small style={{ color: theme.muted }}>Points come from enemy losses: 4 per Hero, 1 per Hearthguard, half the Warriors and a third of the Levies (rounded up), and 1 per destroyed unit.</small>
      </div>}
      {lastError && <div role="alert" style={{ color: "#fda4af", padding: 10, border: "1px solid #fb7185", borderRadius: 6 }}>{lastError}</div>}

      {turn && myTurn && step === "roll" && <div style={{ ...card, ...row, justifyContent: "space-between" }}>
        <span>{turn.number === 0 ? "Roll your three pregame dice." : <>You generate {turn.dice_to_roll} SAGA {turn.dice_to_roll === 1 ? "die" : "dice"}.
          Click dice on your board to take them back before rolling.</>}</span>
        <button style={button(true)} disabled={!active} onClick={() => command("ROLL_SAGA_DICE", { reclaim_die_ids: sel.reclaim })}>
          Roll {toRoll} {toRoll === 1 ? "die" : "dice"}
        </button>
      </div>}
      {turn && myTurn && step === "orders" && <div style={{ ...card, display: "grid", gap: 8 }}>
        <span>{selectedDie?.state === "inactive" ? placements[selectedDie.id]
          ? "Click another ability to move the die, or the rolled dice to take it back."
          : "Click a highlighted ability to put the die there."
          : selectedAbility?.timings.includes("orders") && selectedDie?.state === "placed" && turn.number > 0 ? `Trigger ${selectedAbility.name}?`
          : "Drag your rolled dice onto abilities (or click a die, then an ability). Rearrange them freely: nothing is placed until you confirm."}</span>
        <div style={row}>
          <button style={button(draftCount > 0)} disabled={!active || draftCount === 0}
            onClick={() => command("PLACE_SAGA_DICE", draftCommand(placements))}>
            Confirm placement{draftCount ? ` (${draftCount} ${draftCount === 1 ? "die" : "dice"})` : ""}</button>
          {draftCount > 0 && <button style={button()} onClick={() => setDicePlan(null)}>Clear draft</button>}
          {selectedDie?.state === "placed" && selectedAbility?.timings.includes("orders") && turn.number > 0 &&
            <button style={button(true)} disabled={!active || draftCount > 0} onClick={() => command("TRIGGER_ORDERS_ABILITY", { die_id: selectedDie.id })}>
              Trigger {selectedAbility.name}</button>}
          <button style={button()} disabled={!active || draftCount > 0}
            title={draftCount > 0 ? "Confirm or clear your dice placement first." : undefined}
            onClick={() => command("END_ORDERS", {})}>
            {turn.number === 0 ? "Finish pregame placement" : "End Orders"}</button>
        </div>
        {placeError && <div role="alert" style={{ color: "#fda4af" }}>{placeError}</div>}
      </div>}
      {myTurn && step === "activation" && !pending && !combat && !response && <div style={{ ...card, display: "grid", gap: 8 }}>
        <span>{sel.aiming === "shoot" ? "Click the enemy unit to shoot at. Figures without range or sight do not shoot."
          : sel.aiming === "charge" ? "Click the enemy unit to charge; the server suggests a placement you can adjust."
          : !selectedUnit ? selectedDie ? eligible.size ? "The highlighted units can use this die. Click one."
          : "That die cannot activate one of your units."
          : "Click one of your units to see how it can activate, or pick a die on your battle board to highlight the units it can activate."
          : null}</span>
        {ownSelected && !sel.aiming && <div style={{ display: "grid", gap: 6 }}>
          <strong>{NAMES[ownSelected.profile_id]} · unit {ownSelected.id.split("/").at(-1)} · {ownSelected.figures.length} {ownSelected.figures.length === 1 ? "figure" : "figures"} · fatigue {ownSelected.fatigue}{ownSelected.fatigue >= EXHAUSTED ? " (exhausted)" : ""}</strong>
          <small style={{ color: theme.muted }}>{ownSelected.activations_this_turn
            ? `Activated ${ownSelected.activations_this_turn}× this turn${ownSelected.move_charge_shoot_this_turn ? ` (${ownSelected.move_charge_shoot_this_turn} move, charge, or shot)` : ""}.`
            : "Not activated yet this turn."}</small>
          <div style={row}>
            <span>Activate with:</span>
            {[...new Set(unitDice.map((d) => d.ability_id))].map((abilityId) => {
              // Dice on one Activation ability are interchangeable: one choice per ability.
              const dice = unitDice.filter((d) => d.ability_id === abilityId);
              const chosen = !!spendDie && spendDie.ability_id === abilityId;
              const ability = game.battle_board.abilities.find((a) => a.id === abilityId);
              return <button key={abilityId} style={button(chosen)} aria-pressed={chosen} disabled={!active}
                onClick={() => select({ dieId: dice[0].id, grant: null })}>
                {ability?.name}{dice.length > 1 ? ` (${dice.length} dice)` : ""}</button>;
            })}
            {grants.map((g) => {
              const chosen = g === chosenGrant;
              return <button key={g.rule_id} style={button(chosen)} aria-pressed={chosen} disabled={!active}
                onClick={() => select({ grant: chosen ? null : g, dieId: null, aiming: null })}>
                Free: {GRANT_NAMES[g.rule_id]}</button>;
            })}
            {!unitDice.length && !grants.length && <span style={{ color: theme.muted }}>no die on your battle board can activate it.</span>}
          </div>
          {(spendDie || chosenGrant) && <div style={row}>
            <button style={button(true)} disabled={!active || ownSelected.fatigue >= EXHAUSTED} onClick={() => activate(ownSelected, "move")}>Move</button>
            <button style={button()} disabled={!active || ownSelected.activations_this_turn > 0}
              title={ownSelected.activations_this_turn > 0 ? "Rest must be the unit's first activation this turn." : undefined}
              onClick={() => activate(ownSelected, "rest")}>Rest</button>
            <button style={button()} disabled={!active || ownSelected.fatigue >= EXHAUSTED}
              onClick={() => select({ aiming: "charge" })}>Charge</button>
            {ranged.has(ownSelected.loadout_id) && <button style={button()} disabled={!active || ownSelected.fatigue >= EXHAUSTED}
              onClick={() => select({ aiming: "shoot" })}>Shoot</button>}
          </div>}
          <div style={row}>
            <button style={button()} disabled={!active || !!manoeuvreWhy} onClick={() => activate(ownSelected, "manoeuvre")}>Manoeuvre (free)</button>
            {manoeuvreWhy && <small style={{ color: theme.muted }}>No manoeuvre: {manoeuvreWhy}</small>}
          </div>
          {activationNotes(ownSelected).map((note) => <div key={note} role="note" style={{ color: "#fbbf24" }}>⚠ {note}</div>)}
        </div>}
        {sel.aiming && <div><button style={button()} onClick={() => select({ aiming: null })}>
          {sel.aiming === "charge" ? "Cancel charge" : "Cancel shooting"}</button></div>}
        {selectedUnit && !ownSelected && <span>{unitInfo(selectedUnit)}</span>}
        <div><button style={button()} disabled={!active} onClick={() => command("END_TURN", {})}>End turn</button></div>
      </div>}
      {!myTurn && step === "activation" && selectedUnit && !combat && <div style={card}>{unitInfo(selectedUnit)}</div>}
      {response && responseUnit && <div style={{ ...card, display: "grid", gap: 8 }}>
        <span>{unitName(response.unit_id)} activates to {RESPONSE_ACTIONS[response.action]}
          {response.target_unit_id ? ` ${unitName(response.target_unit_id)}` : ""} with {responseUnit.fatigue} fatigue. {myTurn
            ? `Waiting: your opponent may spend that fatigue to ${[response.can_cancel && "cancel the activation", response.can_reduce && "limit it to S"].filter(Boolean).join(" or ")}.`
            : "You may spend that fatigue against it."}</span>
        {!myTurn && canAct && <div style={row}>
          {response.can_cancel && <button style={button()} onClick={() => command("RESPOND_TO_ACTIVATION", { response: "cancel" })}>
            Cancel the activation (2 fatigue)</button>}
          {response.can_reduce && <button style={button()} onClick={() => command("RESPOND_TO_ACTIVATION", { response: "reduce" })}>
            Limit to S (1 fatigue)</button>}
          <button style={button(true)} onClick={() => command("RESPOND_TO_ACTIVATION", { response: "accept" })}>Let it happen</button>
        </div>}
      </div>}
      {myTurn && pendingUnit && !response && <div style={{ ...card, display: "grid", gap: 8 }}>
        <span>{charging ? `Charge ${unitName(pending?.target_unit_id ?? undefined)}${reduced ? " (limited to S by your opponent)" : ""}: the suggested placement puts the first figure in contact and closes the others in. Adjust it if you like, then confirm.`
          : pending?.action === "manoeuvre" ? "Manoeuvre: stay further than L from every enemy figure."
          : turnLeg ? "Move: a full M, then each figure up to M more from the turning point."
          : bending ? "Drag the unit in the direction of its first M stick; it moves a full M that way."
          : `Move: each figure up to ${reduced ? "S (limited by your opponent)" : slowed ? "S (uneven or dangerous terrain)" : isMounted(game, pendingUnit) ? "L, or a full M then M (Turn after M)" : "M"}.`} Drag the unit, or choose Arrange figures.</span>
        <div style={row}>
          <button style={button(tool === "unit")} aria-pressed={tool === "unit"} onClick={() => setTool("unit")}>Move unit</button>
          <button style={button(tool === "figure")} aria-pressed={tool === "figure"} onClick={() => setTool("figure")}>Arrange figures</button>
          <button style={button(true)} disabled={!active || drag !== null} onClick={() => confirmMove()}>{charging ? "Confirm charge" : "Confirm move"}</button>
          <button style={button()} disabled={!active || !positions || !draftKey} onClick={() => {
            if (positions && draftKey) setDraft({ key: draftKey, positions: resetFormation(positions, pendingUnit.figures[0].radius_q,
              { x0: 0, y0: 0, x1: b.width_q, y1: b.height_q }) });
          }}>Reset formation</button>
          {canBend && <button style={button(bending || !!turnLeg)} aria-pressed={bending || !!turnLeg} disabled={!active}
            onClick={() => { if (turnLeg) setDraft(null); setBending(!bending && !turnLeg); setTool("unit"); }}>
            {turnLeg ? "Straight move" : bending ? "Drag the first M…" : "Turn after M"}</button>}
          <button style={button()} disabled={!active} onClick={() => { setDraft(null); setBending(false); }}>{charging ? "Back to suggestion" : "Back to start"}</button>
          {!charging && <button style={button()} disabled={!active} onClick={() => confirmMove(true)}>Stay in place</button>}
        </div>
        <div role="status" style={{ color: hint ? "#fda4af" : theme.muted }}>{hint ?? "The server checks paths, gaps between other units' figures, and cohesion."}</div>
      </div>}

      <CombatPanel game={game} seatId={seatId} canAct={canAct} theme={theme} command={command}
        casualtyIds={casualtyIds} pickCasualties={(ids) => choose({ ids })} unitName={unitName}
        ownCount={ownCount} resilience={resilience} setResilience={setResilience} guardIds={guardIds} />

      {ordersFirst && boards}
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
            {pendingUnit.figures.map((f, i) => {
              const from = vias ? vias[i] : f;
              return <g key={f.id}>
                <circle cx={from.x_q} cy={from.y_q} r={allowanceInches * b.q_per_inch} fill="none"
                  stroke="#6ee7b7" strokeWidth={6} strokeDasharray="30 40" opacity={0.25} />
                {vias && <line x1={f.x_q} y1={f.y_q} x2={from.x_q} y2={from.y_q} stroke="#6ee7b7" strokeWidth={14} opacity={0.6} />}
                <line x1={from.x_q} y1={from.y_q} x2={positions[i].x_q} y2={positions[i].y_q} stroke="#6ee7b7" strokeWidth={14} opacity={0.6} />
              </g>;
            })}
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
              unit.id === response?.unit_id ||
              (!!sel.aiming && unit.seat_id !== seatId);
            const shown = isPending && positions ? positions : unit.figures;
            return <g key={unit.id}>
              {unit.figures.map((f, index) => <g key={f.id} onPointerDown={(e) => startDrag(e, unit, index)}
                onClick={() => {
                  if (chooser && unit.id === chooser.unitId) toggleCasualty(f.id);
                  else if (prevention?.bodyguard_ids.includes(f.id)) toggleGuard(f.id);
                  else clickUnit(unit);
                }}
                style={{ cursor: isPending && active ? "grab" : "pointer" }}>
                <circle cx={shown[index].x_q} cy={shown[index].y_q} r={f.radius_q + (highlighted ? 28 : 0)}
                  fill={isPending && hint ? "#fb7185" : SEAT_COLORS[unit.seat_id] ?? theme.accent}
                  fillOpacity={unit.fatigue >= EXHAUSTED ? 0.35 : 0.85}
                  stroke={casualtyIds.includes(f.id) || guardIds.includes(f.id) ? "#f43f5e"
                    : prevention?.bodyguard_ids.includes(f.id) ? "#a78bfa"
                    : unit.id === combat?.target_unit_id ? "#f59e0b" : highlighted ? "#6ee7b7" : theme.text}
                  strokeWidth={casualtyIds.includes(f.id) || guardIds.includes(f.id) || prevention?.bodyguard_ids.includes(f.id)
                    || unit.id === combat?.target_unit_id || highlighted ? 22 : 10} />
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

      {!ordersFirst && boards}

      <div style={{ display: "grid", gap: 6 }}>
        <strong>Units</strong>
        {game.units.map((unit) => <button key={unit.id} onClick={() => clickUnit(unit)}
          style={{ ...button(unit.id === sel.unitId), textAlign: "left", opacity: unit.fatigue >= EXHAUSTED ? 0.7 : 1 }}>
          {unit.seat_id === seatId ? "You" : unit.seat_id} · {NAMES[unit.profile_id]}{isMounted(game, unit) ? " (mounted)" : ""} · {unit.figures.length} {unit.figures.length === 1 ? "figure" : "figures"}
          {" "}· fatigue {unit.fatigue}{unit.fatigue >= EXHAUSTED ? " (exhausted)" : ""}
          {unit.activations_this_turn > 0 ? ` · activated ${unit.activations_this_turn}× this turn` : ""}
        </button>)}
      </div>
      {!ended && seatId && <div style={{ ...row, justifyContent: "flex-end" }}>
        {!conceding ? <button style={{ ...button(), fontSize: 12, opacity: 0.75 }} disabled={!canAct} onClick={() => setConceding(true)}>Concede…</button>
          : <div role="dialog" aria-label="Concede the game" style={{ ...card, border: "1px solid #fb7185", display: "grid", gap: 8, maxWidth: 460 }}>
            <strong>Concede the game?</strong>
            <span>Your opponent wins at once and the game ends. This cannot be undone. Type CONCEDE to confirm.</span>
            <input aria-label="Type CONCEDE to confirm" value={concedeText} autoComplete="off" onChange={(e) => setConcedeText(e.target.value)}
              style={{ background: theme.inputBg, color: theme.text, border: `1px solid ${theme.border}`, borderRadius: 6, padding: "6px 8px" }} />
            <div style={row}>
              <button style={button(true)} onClick={() => { setConceding(false); setConcedeText(""); }}>Keep playing</button>
              <button style={{ ...button(), background: "#7f1d1d", borderColor: "#fb7185", color: "#fff" }}
                disabled={!canAct || concedeText.trim().toUpperCase() !== "CONCEDE"} onClick={() => command("CONCEDE", {})}>Concede the game</button>
            </div>
          </div>}
      </div>}
    </section>
  );
}
