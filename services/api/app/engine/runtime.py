"""Run commands against one game's state and event stream (ADR 0002).

``GameEngine.execute`` is one transaction. In order, it:

1. Looks up the dedupe receipt for a player command with a ``client_msg_id``. A retry with
   the same payload returns the original receipt, before any version check, and draws
   nothing; the same ID with a different payload is rejected.
2. Refuses a command whose ``expected_state_version`` is not the current version.
3. Decides, then reduces the planned events into a working state. When the plan asks for
   draws, draws them from the injected RNG, records and reduces each as a ``RANDOM_DRAWN``
   fact, and asks the rules to ``resume``.
4. Commits the events with the receipt, and only then replaces the live state.

A rejection, an empty plan, a reducer failure, or a version conflict leaves the state and the
stream untouched. The transport serializes calls per room; the engine is synchronous.

Building an engine over a stream that already has events rehydrates its state by replay, which
folds stored events through ``reduce`` and never calls ``decide`` or draws.
"""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass
from typing import Generic

from app.engine.contract import (
    RANDOM_DRAWN,
    Command,
    Decision,
    DomainEvent,
    Rejection,
    Rules,
    StateT,
    canonical_event,
    command_digest,
)
from app.engine.rng import Rng, SystemRng
from app.engine.store import Commit, EventStore, Receipt, ReceiptKey, StoredEvent, StreamHead

MAX_RESUME_ROUNDS = 64


@dataclass(frozen=True)
class Accepted:
    """An accepted command. ``commit`` is None when the plan had no events."""

    commit: Commit | None

    @property
    def events(self) -> tuple[StoredEvent, ...]:
        return () if self.commit is None else self.commit.events

    @property
    def receipt(self) -> Receipt | None:
        return None if self.commit is None else self.commit.receipt


@dataclass(frozen=True)
class Duplicate:
    """A retry of an already committed command: nothing new happened."""

    receipt: Receipt


ExecuteResult = Accepted | Duplicate | Rejection


def replay(rules: Rules[StateT], initial_state: StateT, events: Iterable[StoredEvent]) -> StateT:
    state = initial_state
    for stored in events:
        state = rules.reduce(state, stored.event)
    return state


class GameEngine(Generic[StateT]):
    def __init__(
        self,
        game_id: str,
        rules: Rules[StateT],
        initial_state: StateT,
        store: EventStore,
        rng: Rng | None = None,
    ) -> None:
        self.game_id = game_id
        self._rules = rules
        self._store = store
        self._rng = rng or SystemRng()
        history = store.read(game_id)
        self._state = replay(rules, initial_state, history)
        self._head = store.head(game_id)

    @property
    def state(self) -> StateT:
        return self._state

    @property
    def head(self) -> StreamHead:
        return self._head

    def store_events(self, after_position: int = 0) -> tuple[StoredEvent, ...]:
        """Committed events after a cursor, for clients catching up."""
        return self._store.read(self.game_id, after_position)

    def execute(self, command: Command) -> ExecuteResult:
        receipt_key = None
        actor, msg_id = command.actor_player_id, command.client_msg_id
        if actor is not None and msg_id is not None:
            digest = command_digest(command)
            existing = self._store.receipt(self.game_id, actor, msg_id)
            if existing is not None:
                if existing.command_digest == digest:
                    return Duplicate(existing)
                return Rejection(
                    "client_msg_id_reused", "client_msg_id was already used for another command."
                )
            receipt_key = ReceiptKey(actor, msg_id, digest)

        expected = command.expected_state_version
        if expected is not None and expected != self._head.state_version:
            return Rejection(
                "stale_version",
                f"Expected state version {expected}, but the game is at "
                f"{self._head.state_version}.",
            )

        decision = self._rules.decide(self._state, command)
        if isinstance(decision, Rejection):
            return decision
        next_state, events = self._resolve(decision)
        if not events:
            return Accepted(commit=None)

        commit = self._store.append(self.game_id, self._head.state_version, events, receipt_key)
        self._state = next_state
        self._head = StreamHead(
            state_version=commit.state_version, position=commit.events[-1].position
        )
        return Accepted(commit=commit)

    def _resolve(self, decision: Decision) -> tuple[StateT, tuple[DomainEvent, ...]]:
        state = self._state
        events: list[DomainEvent] = []
        for _ in range(MAX_RESUME_ROUNDS):
            if isinstance(decision, Rejection):
                raise RuntimeError(f"Rules rejected after drawing: {decision.message}")
            for planned in decision.events:
                if planned.type == RANDOM_DRAWN:
                    raise ValueError(f"Rules cannot plan {RANDOM_DRAWN}; request a draw instead.")
                event = canonical_event(planned)
                state = self._rules.reduce(state, event)
                events.append(event)
            if not decision.draws:
                return state, tuple(events)
            for draw in decision.draws:
                values = [self._rng.randbelow(draw.sides) + 1 for _ in range(draw.count)]
                payload = {"purpose": draw.purpose, "sides": draw.sides, "values": values}
                event = canonical_event(DomainEvent(RANDOM_DRAWN, payload))
                state = self._rules.reduce(state, event)
                events.append(event)
            decision = self._rules.resume(state)
        raise RuntimeError(f"Rules kept requesting draws after {MAX_RESUME_ROUNDS} rounds.")
