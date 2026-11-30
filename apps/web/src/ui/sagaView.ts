// Pure derivation of the enforced SAGA table view from the event log (no React).
import type { EventEnvelope, FigureCount, SagaGame, SeatState, TableStatus } from "../protocol.generated";

export type SagaView = {
  snapshotSeq: number;
  status: TableStatus;
  seats: SeatState[];
  selfSeatId: string | null;
  game: SagaGame | null;
  stateVersion: number;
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
        lastError: null,
      };
      continue;
    }
    if (!view) continue;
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
      case "ERROR":
        view.lastError = p.message as string;
        break;
      default:
        break;
    }
  }
  return view;
}
