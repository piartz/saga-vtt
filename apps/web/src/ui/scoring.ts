// Massacre points from the public loss ledger (Clash of Warlords, p.49): the same formula as the
// server, for the live score. The server's final result stays authoritative.
import type { SagaGame, SagaLoss, SagaScore } from "../protocol.generated";

export const TURN_LIMIT = 12;

export function recordLoss(losses: SagaLoss[], seatId: string, profileId: string, figures: number, units: number): SagaLoss[] {
  const others = losses.filter((l) => l.seat_id !== seatId || l.profile_id !== profileId);
  const old = losses.find((l) => l.seat_id === seatId && l.profile_id === profileId)
    ?? { seat_id: seatId, profile_id: profileId, figures: 0, units_destroyed: 0 };
  const entry = { ...old, figures: old.figures + figures, units_destroyed: old.units_destroyed + units };
  return [...others, entry].sort((a, b) => a.seat_id.localeCompare(b.seat_id) || a.profile_id.localeCompare(b.profile_id));
}

export function massacrePoints(game: SagaGame, troopClasses: Record<string, string>, scorer: string): SagaScore {
  const slain: Record<string, number> = { hero: 0, hearthguards: 0, warriors: 0, levies: 0 };
  let destroyed = 0;
  for (const loss of game.losses) {
    if (loss.seat_id === scorer) continue;
    const kind = troopClasses[loss.profile_id];
    if (kind in slain) slain[kind] += loss.figures;
    destroyed += loss.units_destroyed;
  }
  const score = {
    seat_id: scorer, heroes: 4 * slain.hero, hearthguards: slain.hearthguards,
    warriors: Math.ceil(slain.warriors / 2), levies: Math.ceil(slain.levies / 3), destroyed_units: destroyed,
  };
  return { ...score, points: score.heroes + score.hearthguards + score.warriors + score.levies + destroyed };
}
