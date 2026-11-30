"""Seats and pause/resume for enforced games (ADR 0001).

``SeatedRules`` wraps any rules runtime with a table layer. The table has a fixed seat order
and a status:

- ``seating``: seats are still free. ``CLAIM_SEAT`` takes one; gameplay commands are refused.
- ``active``: every seat is claimed and gameplay commands reach the wrapped rules, issued by
  the seat that holds them.
- ``paused``: a seat lost its last connection. Gameplay commands are refused until every seat
  is connected again; the wrapped rules state is kept exactly as it was.

The server reports presence with ``SYNC_PRESENCE``, a server-only command (no actor) carrying
the connected seat IDs. Pausing and resuming are domain events, so they advance the state
version and replay like any other fact. Connection presence itself is not game state.

Table events are reserved: a wrapped runtime that plans one is a bug and raises.
"""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass, replace
from typing import Generic, Literal

from app.engine.contract import Command, Decision, DomainEvent, Plan, Rejection, Rules, StateT
from app.engine.rng import Rng
from app.engine.runtime import GameEngine
from app.engine.store import EventStore

SEAT_IDS: tuple[str, ...] = ("seat-1", "seat-2")

TableStatus = Literal["seating", "active", "paused"]

CLAIM_SEAT = "CLAIM_SEAT"
SYNC_PRESENCE = "SYNC_PRESENCE"

SEAT_CLAIMED = "SEAT_CLAIMED"
GAME_PAUSED = "GAME_PAUSED"
GAME_RESUMED = "GAME_RESUMED"
TABLE_EVENT_TYPES = frozenset({SEAT_CLAIMED, GAME_PAUSED, GAME_RESUMED})


@dataclass(frozen=True)
class TableState(Generic[StateT]):
    rules: StateT
    seat_ids: tuple[str, ...] = SEAT_IDS
    claimed_seat_ids: tuple[str, ...] = ()
    status: TableStatus = "seating"

    def in_seat_order(self, seat_ids: Iterable[str]) -> list[str]:
        wanted = set(seat_ids)
        return [seat_id for seat_id in self.seat_ids if seat_id in wanted]


class SeatedRules(Generic[StateT]):
    def __init__(self, rules: Rules[StateT]) -> None:
        self.rules = rules

    def decide(self, state: TableState[StateT], command: Command) -> Decision:
        actor = command.actor_player_id
        if actor is None:
            if command.type == SYNC_PRESENCE:
                return self._sync_presence(state, command)
            return Rejection("unknown_command", f"Unknown server command {command.type}")
        if command.type == SYNC_PRESENCE:
            return Rejection("unknown_command", f"Unknown command {command.type}")
        if command.type == CLAIM_SEAT:
            return self._claim_seat(state, command)

        if actor not in state.claimed_seat_ids:
            return Rejection("not_seated", "Only seated players can issue gameplay commands.")
        if state.status == "seating":
            return Rejection("seats_open", "The game starts once every seat is claimed.")
        if state.status == "paused":
            return Rejection("game_paused", "The game is paused until every seat reconnects.")

        return _checked(self.rules.decide(state.rules, command))

    def resume(self, state: TableState[StateT]) -> Decision:
        return _checked(self.rules.resume(state.rules))

    def reduce(self, state: TableState[StateT], event: DomainEvent) -> TableState[StateT]:
        if event.type == SEAT_CLAIMED:
            claimed = state.in_seat_order([*state.claimed_seat_ids, event.payload["seat_id"]])
            status: TableStatus = "active" if len(claimed) == len(state.seat_ids) else "seating"
            return replace(state, claimed_seat_ids=tuple(claimed), status=status)
        if event.type == GAME_PAUSED:
            return replace(state, status="paused")
        if event.type == GAME_RESUMED:
            return replace(state, status="active")
        return replace(state, rules=self.rules.reduce(state.rules, event))

    def _claim_seat(self, state: TableState[StateT], command: Command) -> Decision:
        seat_id = command.payload.get("seat_id")
        if not isinstance(seat_id, str) or seat_id not in state.seat_ids:
            choices = ", ".join(state.seat_ids)
            return Rejection("unknown_seat", f"CLAIM_SEAT needs a seat_id: one of {choices}.")
        if seat_id in state.claimed_seat_ids:
            return Rejection("seat_taken", f"{seat_id} is already claimed.")
        return Plan((DomainEvent(SEAT_CLAIMED, {"seat_id": seat_id}, seat_id),))

    def _sync_presence(self, state: TableState[StateT], command: Command) -> Decision:
        connected = command.payload.get("connected_seat_ids", [])
        absent = [s for s in state.claimed_seat_ids if s not in connected]
        if state.status == "active" and absent:
            return Plan((DomainEvent(GAME_PAUSED, {"absent_seat_ids": absent}),))
        if state.status == "paused" and not absent:
            return Plan((DomainEvent(GAME_RESUMED, {}),))
        return Plan()


def _checked(decision: Decision) -> Decision:
    if isinstance(decision, Plan):
        reserved = sorted({e.type for e in decision.events} & TABLE_EVENT_TYPES)
        if reserved:
            raise ValueError(f"Rules runtime planned reserved table events: {reserved}")
    return decision


def seated_engine(
    game_id: str,
    rules: Rules[StateT],
    initial_state: StateT,
    store: EventStore,
    seat_ids: tuple[str, ...] = SEAT_IDS,
    rng: Rng | None = None,
) -> GameEngine[TableState[StateT]]:
    """An engine whose state is a table of seats around ``rules``."""
    table = TableState(rules=initial_state, seat_ids=seat_ids)
    return GameEngine(game_id, SeatedRules(rules), table, store, rng)
