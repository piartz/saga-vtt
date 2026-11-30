"""Run commands against one game's state and event stream (ADR 0002).

``GameEngine.execute`` decides, reduces the planned events into a working state, commits them,
and only then replaces the live state. A rejection, an empty plan, a reducer failure, or a
version conflict leaves the state and the stream untouched.

Building an engine over a stream that already has events rehydrates its state by replay, which
folds stored events through ``reduce`` and never calls ``decide``.

Per-room serialization, dedupe receipts, and expected versions from clients arrive in P01.3.
"""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass
from typing import Generic

from app.engine.contract import Command, Rejection, Rules, StateT, canonical_event
from app.engine.store import Commit, EventStore, StoredEvent, StreamHead


@dataclass(frozen=True)
class Accepted:
    """An accepted command. ``commit`` is None when the plan had no events."""

    commit: Commit | None

    @property
    def events(self) -> tuple[StoredEvent, ...]:
        return () if self.commit is None else self.commit.events


ExecuteResult = Accepted | Rejection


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
    ) -> None:
        self.game_id = game_id
        self._rules = rules
        self._store = store
        history = store.read(game_id)
        self._state = replay(rules, initial_state, history)
        self._head = store.head(game_id)

    @property
    def state(self) -> StateT:
        return self._state

    @property
    def head(self) -> StreamHead:
        return self._head

    def execute(self, command: Command) -> ExecuteResult:
        decision = self._rules.decide(self._state, command)
        if isinstance(decision, Rejection):
            return decision
        if not decision.events:
            return Accepted(commit=None)

        events = tuple(canonical_event(event) for event in decision.events)
        next_state = self._state
        for event in events:
            next_state = self._rules.reduce(next_state, event)

        commit = self._store.append(self.game_id, self._head.state_version, events)
        self._state = next_state
        self._head = StreamHead(
            state_version=commit.state_version, position=commit.events[-1].position
        )
        return Accepted(commit=commit)
