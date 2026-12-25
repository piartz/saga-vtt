"""Clash of Warlords end of game and massacre points (MVP M6; R25; pp.9, 49).

The game ends at the start of a player turn whose warband generates no SAGA dice (the opponent
wins), after six turns each, or when a seat concedes. Massacre points come from the loss ledger:
4 per enemy Hero (the Warlord included), 1 per Hearthguard, half the Warriors and a third of the
Levies slain (each rounded up on the class total), and 1 per entirely destroyed ordinary unit. A
side wins with at least 8 points and a lead of at least 2; anything else is a draw.

The generic pack has no mercenary or Legendary units, so their bonuses are not modelled yet.
"""

from __future__ import annotations

from math import ceil
from typing import TYPE_CHECKING

from app.engine import DomainEvent
from app.protocol_generated import SagaLoss, SagaResult, SagaScore
from app.rules.packs.models import Pack

if TYPE_CHECKING:
    from app.rules.saga import SagaState

TURN_LIMIT = 12  # six player turns each
WIN_POINTS = 8
WIN_MARGIN = 2


def score(pack: Pack, ledger: tuple[SagaLoss, ...], scorer: str) -> SagaScore:
    """Massacre points ``scorer`` earned from the other seat's losses."""
    classes = {p.id: p.troop_class for p in pack.profiles}
    slain: dict[str, int] = {"hero": 0, "hearthguards": 0, "warriors": 0, "levies": 0}
    destroyed = 0
    for entry in ledger:
        if entry["seat_id"] == scorer:
            continue
        slain[classes[entry["profile_id"]]] += entry["figures"]
        destroyed += entry["units_destroyed"]
    heroes = 4 * slain["hero"]
    hearthguards = slain["hearthguards"]
    warriors = ceil(slain["warriors"] / 2)
    levies = ceil(slain["levies"] / 3)
    return {
        "seat_id": scorer,
        "points": heroes + hearthguards + warriors + levies + destroyed,
        "heroes": heroes,
        "hearthguards": hearthguards,
        "warriors": warriors,
        "levies": levies,
        "destroyed_units": destroyed,
    }


def massacre_winner(scores: list[SagaScore]) -> str | None:
    best = max(scores, key=lambda s: s["points"])
    others = [s for s in scores if s is not best]
    if best["points"] >= WIN_POINTS and all(
        best["points"] - s["points"] >= WIN_MARGIN for s in others
    ):
        return best["seat_id"]
    return None


def game_over(pack: Pack, state: SagaState, reason: str, winner: str | None) -> list[DomainEvent]:
    scores = [score(pack, state.ledger, seat) for seat in state.seat_ids]
    if reason == "turn_limit":
        winner = massacre_winner(scores)
    result: SagaResult = {
        "reason": reason,  # type: ignore[typeddict-item]
        "winner_seat_id": winner,
        "turns_played": state.turn_number,
        "scores": scores,
    }
    return [
        DomainEvent("PHASE_CHANGED", {"phase": "ended"}),
        DomainEvent("GAME_ENDED", {"result": result}),
    ]


def record_loss(
    ledger: tuple[SagaLoss, ...], seat: str, profile: str, figures: int, units: int
) -> tuple[SagaLoss, ...]:
    """Add losses to the ledger, one entry per seat and profile, kept in a stable order."""
    entries: dict[tuple[str, str], SagaLoss] = {(e["seat_id"], e["profile_id"]): e for e in ledger}
    old = entries.get(
        (seat, profile),
        {"seat_id": seat, "profile_id": profile, "figures": 0, "units_destroyed": 0},
    )
    entries[(seat, profile)] = {
        **old,
        "figures": old["figures"] + figures,
        "units_destroyed": old["units_destroyed"] + units,
    }
    return tuple(entries[key] for key in sorted(entries))
