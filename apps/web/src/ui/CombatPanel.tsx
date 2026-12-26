import type { CSSProperties } from "react";
import type { CasualtyPrevention, CommandType, SagaGame, SagaMeleeSide } from "../protocol.generated";
import { guardRoom } from "./casualties";
import { faceOf } from "./movementDraft";

// The combat being resolved (shooting or melee) and the last result. Both seats see it; whoever
// has the opportunity acts, even out of turn.

type Theme = { surface: string; border: string; text: string; muted: string; inputBg: string; accent: string };
type Props = {
  game: SagaGame;
  seatId: string | null;
  canAct: boolean;
  theme: Theme;
  command: (type: CommandType, payload: unknown) => void;
  casualtyIds: string[];
  pickCasualties: (ids: string[]) => void;
  unitName: (id: string | undefined) => string;
  ownCount: number;
  resilience: number;
  setResilience: (exchanges: number) => void;
  guardIds: string[];
};

/** ``count`` is the incoming casualties, uncapped when ``prevention`` is offered (P11.2). */
export type Chooser = { unitId: string; count: number; size: number; suggested: string[]; prevention: CasualtyPrevention | null };

/** Whose casualties are being chosen right now, if anyone's. */
export function casualtyChooser(game: SagaGame): Chooser | null {
  const combat = game.combat;
  if (!combat || combat.step !== "casualties") return null;
  const size = (unitId: string) => game.units.find((u) => u.id === unitId)?.figures.length ?? 0;
  if (combat.kind === "shooting") {
    return {
      unitId: combat.target_unit_id, count: combat.casualties ?? 0, size: size(combat.target_unit_id),
      suggested: combat.suggested_casualty_ids, prevention: combat.prevention,
    };
  }
  const side = combat.next_seat_id === combat.attacker_seat_id ? combat.attacker : combat.defender;
  return {
    unitId: side.unit_id, count: side.casualties ?? 0, size: size(side.unit_id), suggested: side.suggested_casualty_ids,
    prevention: side.prevention,
  };
}

const plural = (n: number, one: string, many: string) => `${n} ${n === 1 ? one : many}`;

export function CombatPanel({
  game, seatId, canAct, theme, command, casualtyIds, pickCasualties, unitName, ownCount, resilience, setResilience, guardIds,
}: Props) {
  const combat = game.combat;
  const row: CSSProperties = { display: "flex", flexWrap: "wrap", gap: 10, alignItems: "center" };
  const button = (chosen = false): CSSProperties => ({
    border: `1px solid ${chosen ? theme.accent : theme.border}`, borderRadius: 6, padding: "7px 12px",
    background: chosen ? theme.accent : theme.inputBg, color: chosen ? "#101827" : theme.text, cursor: "pointer",
  });
  const card: CSSProperties = { border: "1px solid #f59e0b", borderRadius: 8, padding: 10, background: theme.inputBg, display: "grid", gap: 8 };
  if (!combat) return lastResult();
  const mine = canAct && combat.next_seat_id === seatId;
  const attacking = combat.attacker_seat_id === seatId;
  const timing = combat.kind === "melee" ? "melee" : attacking ? "shooting" : "shooting_reaction";
  const bonusDice = game.dice.filter((d) => d.seat_id === seatId && d.state === "placed" &&
    game.battle_board.abilities.some((a) => a.id === d.ability_id && a.id === "combat_bonus" && a.timings.includes(timing)));
  const enemyUnitId = attacking ? combat.target_unit_id : combat.attacker_unit_id;
  const enemyFatigue = game.units.find((u) => u.id === enemyUnitId)?.fatigue ?? 0;
  const chooser = casualtyChooser(game);
  const waiting = <span style={{ color: theme.muted }}>Waiting for {combat.next_seat_id} (Saga abilities and fatigue; two passes in a row roll the dice).</span>;

  const prevention = chooser?.prevention ?? null;
  const preventionStep = chooser && prevention && mine && <div style={{ display: "grid", gap: 6 }}>
    <span>{unitName(chooser.unitId)} suffers {plural(chooser.count, "casualty", "casualties")}.</span>
    {prevention.resilience_max > 0 && <div style={row}>
      <span>Resilience: take a fatigue to cancel {plural(prevention.resilience_x, "casualty", "casualties")} (up to {prevention.resilience_max})</span>
      <button style={button()} aria-label="Less Resilience" disabled={resilience === 0} onClick={() => setResilience(resilience - 1)}>−</button>
      <strong aria-label="Resilience fatigue">{resilience}</strong>
      <button style={button()} aria-label="More Resilience" disabled={resilience >= prevention.resilience_max}
        onClick={() => setResilience(resilience + 1)}>+</button>
    </div>}
    {prevention.bodyguard_ids.length > 0 && <span>Bodyguards: click violet Hearthguards within S to remove them instead
      ({guardIds.length} of at most {guardRoom(chooser.count, prevention, resilience)} chosen).</span>}
    <span>{ownCount === 0 ? "The unit itself loses nothing." : ownCount >= chooser.size ? "The unit itself is wiped out."
      : `The unit itself loses ${plural(ownCount, "figure", "figures")}.`}</span>
  </div>;
  const casualtyStep = chooser && (mine ? <div style={{ display: "grid", gap: 8 }}>
    {preventionStep}
    <div style={row}>
      {ownCount > 0 && ownCount < chooser.size && <span>Choose {plural(ownCount, "casualty", "casualties")} on the board ({casualtyIds.length} chosen);
        {combat.kind === "melee" ? " keep the unit's chain and a figure in contact." : " the unit must keep its chain."}</span>}
      <button style={button(true)} disabled={casualtyIds.length !== ownCount}
        onClick={() => command("REMOVE_CASUALTIES", prevention
          ? { figure_ids: casualtyIds, resilience, bodyguard_ids: guardIds } : { figure_ids: casualtyIds })}>Remove casualties</button>
      {ownCount > 0 && <button style={button()} onClick={() => pickCasualties(chooser.suggested.slice(0, ownCount))}>Suggest</button>}
    </div>
  </div> : <span style={{ color: theme.muted }}>Waiting for {combat.next_seat_id} to remove {plural(chooser.count, "casualty", "casualties")}.</span>);

  if (combat.kind === "shooting") {
    return <div style={card}>
      <strong>Shooting: {unitName(combat.attacker_unit_id)} at {unitName(combat.target_unit_id)}</strong>
      <span>{plural(combat.shooter_ids.length, "figure has", "figures have")} range and sight:
        {" "}{plural(combat.starting_pool, "attack die", "attack dice")}, now {combat.attack_dice} (at most {2 * combat.starting_pool}).
        {" "}Target Armour {combat.armour}{combat.cover !== "none" ? `, ${combat.cover} cover` : ""}; each defence die of {combat.save_on}+ cancels a hit.
        {combat.defence_bonus > 0 && ` Defence bonus dice: ${combat.defence_bonus}.`}</span>
      {combat.attack_rolls.length > 0 && <span>Attack rolls: {combat.attack_rolls.join(", ")} → {plural(combat.hits ?? 0, "hit", "hits")}.
        {" "}{combat.defence_rolls.length > 0 && `Defence rolls: ${combat.defence_rolls.join(", ")} → ${combat.cancelled} cancelled.`}</span>}
      {combat.step === "abilities" && (mine ? <div style={row}>
        <span>Your opportunity:</span>
        {bonusDice.map((d) => <button key={d.id} style={button(true)} onClick={() => command("TRIGGER_COMBAT_ABILITY", { die_id: d.id })}>
          Combat Bonus with {d.value} (+{faceOf(game, d) === "rare" ? 2 : 1} {attacking ? "attack" : "defence"})</button>)}
        {!attacking && enemyFatigue > 0 && <button style={button()} onClick={() => command("USE_ENEMY_FATIGUE", {})}>
          Use a fatigue of the shooters: +1 Armour</button>}
        <button style={button()} onClick={() => command("PASS_COMBAT", {})}>Pass</button>
      </div> : waiting)}
      {casualtyStep}
    </div>;
  }

  const side = (label: string, s: SagaMeleeSide) => <div style={{ display: "grid", gap: 2, minWidth: 260 }}>
    <strong>{label}: {unitName(s.unit_id)}</strong>
    <span>{s.starting_pool} dice to start, {s.attack_dice} now (at most {2 * s.starting_pool}); defence bonus {s.defence_bonus}.</span>
    <span>Armour {s.armour}; saves on {s.save_on}+{s.exhausted ? "; exhausted: -1 to attack dice" : ""}.</span>
    {s.attack_rolls.length > 0 && <span>Attacks: {s.attack_rolls.join(", ")} → {plural(s.hits ?? 0, "hit", "hits")}.</span>}
    {s.defence_rolls.length > 0 && <span>Defence: {s.defence_rolls.join(", ")} → {s.cancelled} cancelled.</span>}
    {s.removed_ids.length > 0 && <span>Lost {plural(s.removed_ids.length, "figure", "figures")}.</span>}
  </div>;
  return <div style={card}>
    <strong>Melee: {unitName(combat.attacker_unit_id)} charged {unitName(combat.target_unit_id)}
      {combat.defender_cover === "solid" ? " (defender in solid cover)" : ""}{combat.closed_ranks ? " (defender closed ranks)" : ""}</strong>
    <div style={{ ...row, alignItems: "flex-start" }}>{side("Attacker", combat.attacker)}{side("Defender", combat.defender)}</div>
    {combat.step === "close_ranks" && (mine ? <div style={row}>
      <span>Close ranks? Your unit discards half its attack dice (rounded up) but counts as in solid cover:
        hits are cancelled on 4+, and the attacker withdraws unless it outnumbers you.</span>
      <button style={button(true)} onClick={() => command("CLOSE_RANKS", { close: true })}>Close ranks</button>
      <button style={button()} onClick={() => command("CLOSE_RANKS", { close: false })}>Fight normally</button>
    </div> : <span style={{ color: theme.muted }}>Waiting for {combat.defender_seat_id} to decide whether to close ranks.</span>)}
    {combat.step === "abilities" && (mine ? <div style={row}>
      <span>Your opportunity:</span>
      {bonusDice.map((d) => {
        const n = faceOf(game, d) === "rare" ? 2 : 1;
        return <span key={d.id} style={row}>
          <button style={button(true)} onClick={() => command("TRIGGER_COMBAT_ABILITY", { die_id: d.id, bonus: "attack" })}>
            Combat Bonus {d.value}: +{n} attack</button>
          <button style={button()} onClick={() => command("TRIGGER_COMBAT_ABILITY", { die_id: d.id, bonus: "defence" })}>
            +{n} defence</button>
        </span>;
      })}
      {enemyFatigue > 0 && <>
        <button style={button()} onClick={() => command("USE_ENEMY_FATIGUE", { effect: "raise_armour" })}>Enemy fatigue: +1 own Armour</button>
        <button style={button()} onClick={() => command("USE_ENEMY_FATIGUE", { effect: "lower_armour" })}>Enemy fatigue: -1 their Armour</button>
      </>}
      <button style={button()} onClick={() => command("PASS_COMBAT", {})}>Pass</button>
    </div> : waiting)}
    {casualtyStep}
  </div>;

  function prevented(side: { resilience_cancelled: number; bodyguard_ids: string[] }, who = "") {
    const parts = [
      side.resilience_cancelled > 0 && `Resilience cancelled ${side.resilience_cancelled}`,
      side.bodyguard_ids.length > 0 && `Bodyguards gave ${plural(side.bodyguard_ids.length, "Hearthguard", "Hearthguards")}`,
    ].filter(Boolean);
    return parts.length ? ` ${who}${parts.join(", ")}.` : "";
  }

  function lastResult() {
    const last = game.last_combat;
    if (!last) return null;
    if (last.kind === "shooting") {
      return <small style={{ color: theme.muted }}>
        Last shooting: {last.attack_rolls.join(", ") || "no dice"} against Armour {last.armour} → {plural(last.hits, "hit", "hits")};
        {" "}defence {last.defence_rolls.join(", ") || "none"} ({last.save_on}+) → {last.cancelled} cancelled;
        {" "}{plural(last.casualty_ids.length, "casualty", "casualties")}{last.destroyed ? ", unit destroyed" : ""}.
        {prevented(last)}
      </small>;
    }
    const outcome = last.outcome === "draw" ? "a draw" : `won by the ${last.outcome}`;
    return <small style={{ color: theme.muted }}>
      Last melee, {outcome}: attacker lost {last.attacker.casualty_ids.length}, defender lost {last.defender.casualty_ids.length}
      {last.destroyed_unit_ids.length > 0 && `; destroyed: ${last.destroyed_unit_ids.map((id) => unitName(id)).join(", ")}`}
      {last.withdrawn_unit_id && `; ${unitName(last.withdrawn_unit_id)} withdrew`}.
      {prevented(last.attacker, "Attacker: ")}{prevented(last.defender, "Defender: ")}
    </small>;
  }
}
