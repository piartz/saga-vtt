// Pure derivation of the enforced SAGA table view from the event log (no React).
import type {
  EventEnvelope, FigureCount, FigureMove, FreeGrant, PendingResponse, SagaAnyCombat, SagaDie, SagaGame, SagaResult,
  SagaTerrainPiece, SagaUnit, SeatState, TableStatus,
} from "../protocol.generated";
import { recordLoss } from "./scoring";

export type SagaView = {
  snapshotSeq: number;
  status: TableStatus;
  seats: SeatState[];
  selfSeatId: string | null;
  game: SagaGame | null;
  stateVersion: number;
  position: number;
  lastError: string | null;
};

export function payloadOf(event: EventEnvelope): Record<string, unknown> {
  return (event.payload ?? {}) as Record<string, unknown>;
}

function updateDice(game: SagaGame, ids: string[], change: (die: SagaDie) => SagaDie): void {
  const wanted = new Set(ids);
  game.dice = game.dice.map((die) => wanted.has(die.id) ? change(die) : die);
}

function updateUnit(game: SagaGame, unitId: unknown, change: (unit: SagaUnit) => SagaUnit): void {
  game.units = game.units.map((unit) => unit.id === unitId ? change(unit) : unit);
}

const toAvailable = (die: SagaDie): SagaDie => ({ ...die, state: "available", value: null, ability_id: null });

export function deriveSagaView(events: EventEnvelope[]): SagaView | null {
  let view: SagaView | null = null;
  for (const event of events) {
    const p = payloadOf(event);
    if (event.type === "TABLE_SNAPSHOT") {
      view = {
        snapshotSeq: event.seq,
        status: p.status as TableStatus,
        seats: structuredClone(p.seats as SeatState[]),
        selfSeatId: (p.self_seat_id as string | null) ?? null,
        game: p.game ? structuredClone(p.game as SagaGame) : null,
        stateVersion: p.state_version as number,
        position: p.position as number,
        lastError: null,
      };
      continue;
    }
    if (!view) continue;
    if (typeof event.position === "number") {
      if (event.position <= view.position) continue;
      view.position = event.position;
    }
    if (typeof event.state_version === "number") view.stateVersion = event.state_version;
    switch (event.type) {
      case "SEAT_CLAIMED": {
        view.seats = view.seats.map((s) =>
          s.seat_id === p.seat_id ? { ...s, claimed: true, connected: true } : s
        );
        if (view.seats.every((s) => s.claimed)) view.status = "active";
        break;
      }
      case "SEAT_CREDENTIAL":
      case "SEAT_RESUMED":
        view.selfSeatId = p.seat_id as string;
        break;
      case "SEAT_PRESENCE":
        view.seats = view.seats.map((s) =>
          s.seat_id === p.seat_id ? { ...s, connected: p.connected as boolean } : s
        );
        break;
      case "GAME_PAUSED":
        view.status = "paused";
        break;
      case "GAME_RESUMED":
        view.status = "active";
        break;
      case "RECRUITMENT_SUBMITTED":
        if (view.game) {
          const pool = { seat_id: p.seat_id as string, figures: p.figures as FigureCount[] };
          view.game = {
            ...view.game,
            pools: [...view.game.pools.filter((x) => x.seat_id !== pool.seat_id), pool].sort((a, b) =>
              a.seat_id.localeCompare(b.seat_id)
            ),
          };
        }
        break;
      case "PHASE_CHANGED":
        if (view.game) view.game = { ...view.game, phase: p.phase as SagaGame["phase"] };
        break;
      case "FIRST_PLAYER_DETERMINED":
        if (view.game) view.game.deployment = {
          ...view.game.deployment,
          first_seat_id: p.first_seat_id as string,
          active_seat_id: p.first_seat_id as string,
          first_player_rolls: p.rolls as number[],
          first_player_coin: p.coin as number | null,
          stage: "terrain",
        };
        break;
      case "TERRAIN_PLACED":
        if (view.game) {
          const seat = p.seat_id as string;
          view.game.terrain = [...view.game.terrain, structuredClone(p.piece as SagaTerrainPiece)];
          view.game.deployment = {
            ...view.game.deployment,
            active_seat_id: view.seats.find((s) => s.seat_id !== seat)?.seat_id ?? null,
          };
        }
        break;
      case "TERRAIN_MOVED":
        if (view.game) {
          const seat = p.seat_id as string;
          view.game.terrain = view.game.terrain.map((t) => t.id === p.piece_id
            ? { ...t, x_q: p.x_q as number, y_q: p.y_q as number } : t);
          view.game.deployment = {
            ...view.game.deployment, terrain_final_offer: true,
            active_seat_id: view.seats.find((s) => s.seat_id !== seat)?.seat_id ?? null,
          };
        }
        break;
      case "UNIT_COUNT_DECLARED":
        if (view.game) view.game.deployment = {
          ...view.game.deployment, declared_units: p.units as number, stage: "first_batch",
        };
        break;
      case "UNIT_PLACED":
        if (view.game) {
          const unit = structuredClone(p.unit as SagaUnit);
          view.game.units.push(unit);
          view.game.deployment.editable_unit_ids.push(unit.id);
          view.game.pools = view.game.pools.map((pool) => pool.seat_id !== unit.seat_id ? pool : {
            ...pool,
            figures: pool.figures.map((f) => f.profile_id !== unit.profile_id ? f : {
              ...f, count: f.count - unit.figures.length,
            }).filter((f) => f.count > 0),
          });
        }
        break;
      case "UNIT_REPOSITIONED":
        if (view.game) {
          const unit = structuredClone(p.unit as SagaUnit);
          view.game.units = view.game.units.map((u) => u.id === unit.id ? unit : u);
        }
        break;
      case "UNIT_RETURNED":
        if (view.game) {
          const unit = view.game.units.find((u) => u.id === p.unit_id);
          if (!unit) break;
          view.game.units = view.game.units.filter((u) => u.id !== unit.id);
          view.game.deployment.editable_unit_ids = view.game.deployment.editable_unit_ids.filter((id) => id !== unit.id);
          view.game.pools = view.game.pools.map((pool) => {
            if (pool.seat_id !== unit.seat_id) return pool;
            const figures = pool.figures.filter((f) => f.profile_id !== unit.profile_id);
            const before = pool.figures.find((f) => f.profile_id === unit.profile_id)?.count ?? 0;
            return { ...pool, figures: [...figures, { profile_id: unit.profile_id, count: before + unit.figures.length }]
              .sort((a, b) => a.profile_id.localeCompare(b.profile_id)) };
          });
        }
        break;
      case "DEPLOYMENT_FINISHED":
        if (view.game) view.game.deployment.editable_unit_ids = [];
        break;
      case "DEPLOYMENT_STAGE_CHANGED":
        if (view.game) {
          const d = view.game.deployment;
          d.stage = p.stage as typeof d.stage;
          d.active_seat_id = d.stage === "complete" ? null : d.stage === "opponent"
            ? view.seats.find((s) => s.seat_id !== d.first_seat_id)?.seat_id ?? null
            : d.first_seat_id;
        }
        break;
      case "TURN_STARTED":
        if (view.game) {
          view.game.turn = {
            number: p.turn as number, active_seat_id: p.seat_id as string, step: "roll",
            dice_to_roll: p.dice_to_roll as number, pending_activation: null, pending_response: null, grants_used: [],
          };
          view.game.units = view.game.units.map((u) => ({ ...u, activations_this_turn: 0, move_charge_shoot_this_turn: 0 }));
        }
        break;
      case "TURN_STEP_CHANGED":
        if (view.game?.turn) view.game.turn = { ...view.game.turn, step: p.step as "roll" | "orders" | "activation" };
        break;
      case "SAGA_DICE_RECLAIMED":
        if (view.game) updateDice(view.game, p.die_ids as string[], toAvailable);
        break;
      case "SAGA_DICE_ROLLED":
        if (view.game) {
          const values = new Map((p.dice as { id: string; value: number }[]).map((d) => [d.id, d.value]));
          updateDice(view.game, [...values.keys()], (die) => ({
            ...die, state: "inactive", value: values.get(die.id) ?? null, ability_id: null,
          }));
        }
        break;
      case "SAGA_DIE_PLACED":
        if (view.game) updateDice(view.game, [p.die_id as string], (die) => ({
          ...die, state: "placed", ability_id: p.ability_id as string,
        }));
        break;
      case "ORDERS_ABILITY_TRIGGERED":
        if (view.game) updateDice(view.game, [p.die_id as string], toAvailable);
        break;
      case "ORDERS_ENDED":
        if (view.game) updateDice(view.game, p.returned_die_ids as string[], toAvailable);
        break;
      case "UNIT_ACTIVATED":
        if (view.game) {
          if (typeof p.die_id === "string") updateDice(view.game, [p.die_id], toAvailable);
          // A free activation from Determination or We Obey is spent even if then cancelled (p.31).
          if (p.grant && view.game.turn) view.game.turn = {
            ...view.game.turn, grants_used: [...view.game.turn.grants_used, structuredClone(p.grant as FreeGrant)],
          };
          if ((p.action === "move" || p.action === "manoeuvre") && view.game.turn) view.game.turn = {
            ...view.game.turn,
            pending_activation: {
              unit_id: p.unit_id as string, action: p.action as "move" | "manoeuvre", target_unit_id: null, suggested_figures: [],
              reduced: false,
            },
          };
        }
        break;
      case "CHARGE_DECLARED":
        if (view.game?.turn) view.game.turn = {
          ...view.game.turn,
          pending_activation: {
            unit_id: p.unit_id as string, action: "charge", target_unit_id: p.target_unit_id as string,
            suggested_figures: structuredClone(p.suggested_figures as FigureMove[]),
            // A charge limited to S is declared again after ACTIVATION_REDUCED (P08.1).
            reduced: view.game.turn.pending_activation?.reduced ?? false,
          },
        };
        break;
      case "ACTIVATION_RESPONSE_OFFERED":
        if (view.game?.turn) view.game.turn = { ...view.game.turn, pending_response: structuredClone(p.response as PendingResponse) };
        break;
      case "ACTIVATION_ACCEPTED":
        if (view.game?.turn) view.game.turn = { ...view.game.turn, pending_response: null };
        break;
      case "ACTIVATION_REDUCED":
        if (view.game?.turn) {
          const pending = view.game.turn.pending_activation;
          view.game.turn = {
            ...view.game.turn, pending_response: null, pending_activation: pending ? { ...pending, reduced: true } : null,
          };
        }
        break;
      case "ACTIVATION_CANCELLED":
        // Not resolved: no activation is counted (p.31).
        if (view.game?.turn) view.game.turn = { ...view.game.turn, pending_response: null, pending_activation: null };
        break;
      case "UNIT_CHARGED":
      case "UNIT_WITHDREW":
        if (view.game) {
          const targets = new Map((p.figures as FigureMove[]).map((f) => [f.id, f]));
          updateUnit(view.game, p.unit_id, (unit) => ({
            ...unit,
            figures: unit.figures.map((f) => {
              const to = targets.get(f.id);
              return to ? { ...f, x_q: to.x_q, y_q: to.y_q } : f;
            }),
          }));
          if (event.type === "UNIT_CHARGED" && view.game.turn) view.game.turn = { ...view.game.turn, pending_activation: null };
        }
        break;
      case "UNIT_MOVED":
        if (view.game) {
          const targets = new Map((p.figures as FigureMove[]).map((f) => [f.id, f]));
          updateUnit(view.game, p.unit_id, (unit) => ({
            ...unit,
            figures: unit.figures.map((f) => {
              const to = targets.get(f.id);
              return to ? { ...f, x_q: to.x_q, y_q: to.y_q } : f;
            }),
          }));
        }
        break;
      case "FATIGUE_CHANGED":
        if (view.game) updateUnit(view.game, p.unit_id, (unit) => ({ ...unit, fatigue: p.fatigue as number }));
        break;
      case "ACTIVATION_RESOLVED":
        if (view.game) {
          const counted = ["move", "manoeuvre", "shoot", "charge"].includes(p.action as string) ? 1 : 0;
          updateUnit(view.game, p.unit_id, (unit) => ({
            ...unit,
            activations_this_turn: unit.activations_this_turn + 1,
            move_charge_shoot_this_turn: unit.move_charge_shoot_this_turn + counted,
          }));
          if (view.game.turn) view.game.turn = { ...view.game.turn, pending_activation: null };
        }
        break;
      case "SHOOTING_STARTED":
      case "COMBAT_FATIGUE_USED":
      case "COMBAT_PASSED":
      case "ATTACK_ROLLED":
      case "DEFENCE_ROLLED":
      case "MELEE_STARTED":
      case "RANKS_DECIDED":
      case "MELEE_ROLLED":
      case "CASUALTIES_REQUIRED":
        if (view.game) view.game.combat = structuredClone(p.combat as SagaAnyCombat);
        break;
      case "COMBAT_ABILITY_TRIGGERED":
        if (view.game) {
          view.game.combat = structuredClone(p.combat as SagaAnyCombat);
          updateDice(view.game, [p.die_id as string], toAvailable);
        }
        break;
      case "CASUALTIES_REMOVED":
        if (view.game) {
          const gone = new Set(p.figure_ids as string[]);
          const hit = view.game.units.find((u) => u.id === p.unit_id);
          if (hit) view.game.losses = recordLoss(view.game.losses, hit.seat_id, hit.profile_id, gone.size, 0);
          updateUnit(view.game, p.unit_id, (unit) => ({ ...unit, figures: unit.figures.filter((f) => !gone.has(f.id)) }));
        }
        break;
      case "UNIT_DESTROYED":
        if (view.game) {
          const lost = view.game.units.find((u) => u.id === p.unit_id);
          if (lost) view.game.losses = recordLoss(view.game.losses, lost.seat_id, lost.profile_id, 0, 1);
          view.game.units = view.game.units.filter((u) => u.id !== p.unit_id);
        }
        break;
      case "GAME_ENDED":
        if (view.game) {
          view.game.result = structuredClone(p.result as SagaResult);
          view.game.combat = null;
          if (view.game.turn) view.game.turn = { ...view.game.turn, pending_activation: null };
        }
        break;
      case "COMBAT_ENDED":
        if (view.game) {
          view.game.combat = null;
          view.game.last_combat = structuredClone(p.result as SagaGame["last_combat"]);
        }
        break;
      case "COMMAND_RECEIPT":
        view.lastError = null;
        break;
      case "ERROR":
        view.lastError = p.message as string;
        break;
      default:
        break;
    }
  }
  return view;
}
