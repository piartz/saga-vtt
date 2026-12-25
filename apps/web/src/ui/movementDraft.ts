// Local move previews only. The server validates paths, gaps, and the final formation on Move.
import type { FigurePosition, SagaDie, SagaGame, SagaUnit } from "../protocol.generated";
import { cohesionLinks, inReach, referenceFigure } from "./deploymentDraft";
import { moveSlowed } from "./terrainDraft";

export type Face = "normal" | "uncommon" | "rare";

export function faceOf(game: SagaGame, die: SagaDie): Face | null {
  return die.value === null ? null : game.battle_board.faces[die.value - 1];
}

/** Abilities a single die can pay for (every generic cost is one die of a listed face). */
export function payableAbilities(game: SagaGame, die: SagaDie): string[] {
  const face = faceOf(game, die);
  return game.battle_board.abilities
    .filter((a) => a.costs.some((cost) => cost.length === 1 && cost[0] === face))
    .map((a) => a.id);
}

/** Units of the seat that the die's Activation ability may activate (troop class by profile id). */
export function activatableUnits(
  game: SagaGame, die: SagaDie | undefined, seatId: string | null, troopClasses: Record<string, string>,
): SagaUnit[] {
  const ability = game.battle_board.abilities.find((a) => a.id === die?.ability_id);
  if (!ability || !ability.timings.includes("activation")) return [];
  return game.units.filter((u) => u.seat_id === seatId && ability.troop_classes.includes(troopClasses[u.profile_id]));
}

export function isMounted(game: SagaGame, unit: SagaUnit): boolean {
  return unit.figures[0]?.radius_q === game.board.mounted_radius_q;
}

/** ``reduced``: the opponent spent one of the unit's fatigue to limit this move to S (P08.1). */
export function moveHint(game: SagaGame, unit: SagaUnit, ends: FigurePosition[], reduced = false): string | null {
  const b = game.board;
  const mounted = isMounted(game, unit);
  const radius = unit.figures[0]?.radius_q ?? b.foot_radius_q;
  const slowed = moveSlowed(game, unit.figures, ends, radius);
  const allowance = (slowed || reduced ? 4 : mounted ? 12 : 6) * b.q_per_inch;
  if (unit.figures.some((f, i) => !inReach(f, ends[i], allowance))) {
    return reduced ? "Your opponent limited this move to S."
      : slowed ? "In uneven or dangerous terrain the whole unit moves at most S."
      : `Each figure may move at most ${mounted ? "L" : "M"} from where it started.`;
  }
  if (ends.some((f, i) => ends.slice(0, i).some((g) => (f.x_q - g.x_q) ** 2 + (f.y_q - g.y_q) ** 2 < (2 * radius) ** 2))) {
    return "Separate the overlapping bases.";
  }
  for (const other of game.units) {
    if (other.id === unit.id) continue;
    const enemy = other.seat_id !== unit.seat_id;
    for (const g of other.figures) {
      if (ends.some((f) => inReach(f, g, radius + g.radius_q))) {
        return enemy ? "Moving into contact with the enemy needs a charge, which comes with combat."
          : "Figures cannot end in contact with another friendly unit.";
      }
    }
  }
  if (cohesionLinks(ends, 2 * b.q_per_inch + 2 * radius).length < ends.length - 1) {
    return "Keep the figures in one connected group within VS.";
  }
  if (referenceFigure(ends, (mounted ? 6 : 4) * b.q_per_inch, radius) < 0) {
    return `Fit every base inside a circle of radius ${mounted ? "M" : "S"} centred on one figure.`;
  }
  return null;
}
