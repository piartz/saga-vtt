// A local SAGA dice placement draft for the Orders step: rolled dice are dragged onto abilities and
// rearranged freely, then confirmed in one PLACE_SAGA_DICE command (all or nothing on the server).
import type { SagaGame } from "../protocol.generated";
import { payableAbilities } from "./movementDraft";

/** Die id -> ability id, for dice rolled this Orders step and not yet confirmed. */
export type Placements = Record<string, string>;

/** The draft with ``dieId`` moved onto ``abilityId``, or back to the rolled dice when null; or why it cannot go there. */
export function placeInDraft(
  game: SagaGame, seatId: string | null, placements: Placements, dieId: string, abilityId: string | null,
): Placements | string {
  const die = game.dice.find((d) => d.id === dieId);
  if (!die || die.seat_id !== seatId || die.state !== "inactive") return "Only dice you rolled this Orders step can be placed.";
  const rest = Object.fromEntries(Object.entries(placements).filter(([id]) => id !== dieId));
  if (abilityId === null) return rest;
  if (!payableAbilities(game, die).includes(abilityId)) {
    const name = game.battle_board.abilities.find((a) => a.id === abilityId)?.name ?? "that ability";
    return `A ${die.value} cannot pay for ${name}.`;
  }
  return { ...rest, [dieId]: abilityId };
}

/** The entries that still apply: dice of the seat that are still rolled and unplaced. */
export function liveDraft(game: SagaGame, seatId: string | null, placements: Placements): Placements {
  const rolled = new Set(game.dice.filter((d) => d.seat_id === seatId && d.state === "inactive").map((d) => d.id));
  return Object.fromEntries(Object.entries(placements).filter(([id]) => rolled.has(id)));
}

/** The PLACE_SAGA_DICE payload for a draft, in die order. */
export function draftCommand(placements: Placements): { placements: { die_id: string; ability_id: string }[] } {
  const number = (id: string) => Number(id.split("/").at(-1));
  return {
    placements: Object.entries(placements)
      .sort(([a], [b]) => number(a) - number(b))
      .map(([die_id, ability_id]) => ({ die_id, ability_id })),
  };
}
