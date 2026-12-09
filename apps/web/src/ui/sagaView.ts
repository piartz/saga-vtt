// Pure derivation of the enforced SAGA table view from the event log (no React).
import type { EventEnvelope, FigureCount, SagaGame, SagaUnit, SeatState, TableStatus } from "../protocol.generated";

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
          stage: "declaration",
        };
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
