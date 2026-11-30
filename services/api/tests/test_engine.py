"""The decide/reduce runtime and the in-memory event store (ADR 0002)."""

from __future__ import annotations

import math

import pytest
from tally_rules import TallyRules, TallyState

from app.engine import (
    Accepted,
    Command,
    DomainEvent,
    GameEngine,
    InMemoryEventStore,
    Rejection,
    StreamHead,
    VersionConflict,
    canonical_event,
    replay,
)

GAME = "g1"


def make_engine(store: InMemoryEventStore | None = None) -> GameEngine[TallyState]:
    return GameEngine(GAME, TallyRules(), TallyState(), store or InMemoryEventStore())


def add(amount: object, actor: str = "p1") -> Command:
    return Command("ADD", actor, {"amount": amount})


def test_accepted_command_commits_its_events_and_updates_state() -> None:
    store = InMemoryEventStore()
    engine = make_engine(store)

    result = engine.execute(add(3))

    assert isinstance(result, Accepted)
    assert result.commit is not None
    assert result.commit.state_version == 1
    assert [(e.position, e.state_version) for e in result.events] == [(1, 1)]
    assert result.events[0].event == DomainEvent("ADDED", {"amount": 3}, "p1")
    assert engine.state == TallyState(total=3, contributors=("p1",))
    assert engine.head == StreamHead(state_version=1, position=1) == store.head(GAME)


def test_state_version_counts_commits_and_position_counts_events() -> None:
    engine = make_engine()

    first = engine.execute(Command("ADD_EACH", "p1", {"amounts": [1, 2, 3]}))
    second = engine.execute(add(4, actor="p2"))

    assert isinstance(first, Accepted) and isinstance(second, Accepted)
    assert [(e.position, e.state_version) for e in first.events] == [(1, 1), (2, 1), (3, 1)]
    assert [(e.position, e.state_version) for e in second.events] == [(4, 2)]
    assert engine.head == StreamHead(state_version=2, position=4)
    assert engine.state == TallyState(total=10, contributors=("p1", "p1", "p1", "p2"))


@pytest.mark.parametrize(
    ("command", "code"),
    [
        (add(-1), "invalid_amount"),
        (add(True), "invalid_amount"),
        (Command("ADD", "p1"), "invalid_amount"),
        (Command("SURRENDER", "p1"), "unknown_command"),
    ],
)
def test_rejected_command_changes_nothing(command: Command, code: str) -> None:
    store = InMemoryEventStore()
    engine = make_engine(store)
    engine.execute(add(2))

    result = engine.execute(command)

    assert isinstance(result, Rejection)
    assert result.code == code
    assert engine.state == TallyState(total=2, contributors=("p1",))
    assert engine.head == store.head(GAME) == StreamHead(state_version=1, position=1)
    assert len(store.read(GAME)) == 1


def test_accepted_command_without_events_does_not_commit() -> None:
    store = InMemoryEventStore()
    engine = make_engine(store)

    result = engine.execute(Command("NOOP", "p1"))

    assert result == Accepted(commit=None)
    assert result.events == ()
    assert engine.head == store.head(GAME) == StreamHead()
    assert store.read(GAME) == ()


def test_reducer_failure_commits_nothing() -> None:
    store = InMemoryEventStore()
    engine = make_engine(store)
    engine.execute(add(2))

    with pytest.raises(ValueError, match="cannot apply BROKEN"):
        engine.execute(Command("BREAK", "p1"))

    # The first planned event was reduced into a working state, but nothing was committed.
    assert engine.state == TallyState(total=2, contributors=("p1",))
    assert engine.head == store.head(GAME) == StreamHead(state_version=1, position=1)
    assert len(store.read(GAME)) == 1


def test_replay_rebuilds_live_state_without_deciding() -> None:
    store = InMemoryEventStore()
    engine = make_engine(store)
    engine.execute(add(2))
    engine.execute(Command("ADD_EACH", "p2", {"amounts": [5, 1]}))
    engine.execute(add(-3))
    engine.execute(add(4))

    fresh_rules = TallyRules()
    assert replay(fresh_rules, TallyState(), store.read(GAME)) == engine.state
    assert fresh_rules.commands == []

    rehydrated = GameEngine(GAME, fresh_rules, TallyState(), store)
    assert rehydrated.state == engine.state
    assert rehydrated.head == engine.head == StreamHead(state_version=3, position=4)
    assert fresh_rules.commands == []

    result = rehydrated.execute(add(1))
    assert isinstance(result, Accepted)
    assert [(e.position, e.state_version) for e in result.events] == [(5, 4)]


def test_live_reducer_sees_exactly_what_replay_sees() -> None:
    store = InMemoryEventStore()
    live_rules = TallyRules()
    engine = GameEngine(GAME, live_rules, TallyState(), store)
    engine.execute(Command("ADD_EACH", "p1", {"amounts": [1, 2]}))
    engine.execute(Command("ADD_TAGGED", "p2", {"tags": ["x", "y"]}))

    replay_rules = TallyRules()
    replay(replay_rules, TallyState(), store.read(GAME))

    assert live_rules.reduced == replay_rules.reduced == [e.event for e in store.read(GAME)]
    assert live_rules.reduced[-1].payload == {"amount": 1, "tags": ["x", "y"]}


def test_canonical_event_is_the_stored_json_form() -> None:
    event = DomainEvent("PLACED", {"at": (1, 2), "by_id": {3: "three"}}, "p1")

    assert canonical_event(event) == DomainEvent(
        "PLACED", {"at": [1, 2], "by_id": {"3": "three"}}, "p1"
    )


def test_stale_engine_cannot_overwrite_a_newer_commit() -> None:
    store = InMemoryEventStore()
    first = make_engine(store)
    stale = make_engine(store)
    first.execute(add(2))

    with pytest.raises(VersionConflict) as conflict:
        stale.execute(add(7))

    assert (conflict.value.expected, conflict.value.actual) == (0, 1)
    assert stale.state == TallyState()
    assert [e.event.payload for e in store.read(GAME)] == [{"amount": 2}]


def test_store_commits_all_events_or_none() -> None:
    store = InMemoryEventStore()
    events = [DomainEvent("ADDED", {"amount": 1}), DomainEvent("ADDED", {"bad": object()})]

    with pytest.raises(ValueError, match="not JSON-serializable"):
        store.append(GAME, 0, events)

    assert store.head(GAME) == StreamHead()
    assert store.read(GAME) == ()


@pytest.mark.parametrize(
    "event",
    [
        DomainEvent("", {}),
        DomainEvent("ADDED", {"amount": math.nan}),
        DomainEvent("ADDED", ["not", "an", "object"]),  # type: ignore[arg-type]
        DomainEvent("ADDED", {}, actor_player_id=7),  # type: ignore[arg-type]
    ],
)
def test_store_rejects_events_it_cannot_store_faithfully(event: DomainEvent) -> None:
    store = InMemoryEventStore()

    with pytest.raises(ValueError):
        store.append(GAME, 0, [event])

    assert store.read(GAME) == ()


def test_store_rejects_wrong_expected_version_and_empty_commits() -> None:
    store = InMemoryEventStore()

    with pytest.raises(VersionConflict):
        store.append(GAME, 1, [DomainEvent("ADDED", {"amount": 1})])
    with pytest.raises(ValueError, match="at least one event"):
        store.append(GAME, 0, [])

    assert store.head(GAME) == StreamHead()


def test_stored_history_is_detached_from_callers() -> None:
    store = InMemoryEventStore()
    payload = {"amount": 1, "tags": ["first"]}
    commit = store.append(GAME, 0, [DomainEvent("ADDED", payload)])

    payload["amount"] = 99
    payload["tags"].append("edited")
    commit.events[0].event.payload["tags"].append("edited")  # type: ignore[index]
    store.read(GAME)[0].event.payload["tags"].append("edited")  # type: ignore[index]

    assert store.read(GAME)[0].event.payload == {"amount": 1, "tags": ["first"]}


def test_streams_are_per_game_and_readable_from_a_cursor() -> None:
    store = InMemoryEventStore()
    store.append("a", 0, [DomainEvent("ADDED", {"amount": n}) for n in (1, 2)])
    store.append("b", 0, [DomainEvent("ADDED", {"amount": 10})])
    store.append("a", 1, [DomainEvent("ADDED", {"amount": 3})])

    assert store.head("a") == StreamHead(state_version=2, position=3)
    assert store.head("b") == StreamHead(state_version=1, position=1)
    assert [(e.position, e.event.payload["amount"]) for e in store.read("a", 1)] == [(2, 2), (3, 3)]
    assert store.read("a", 3) == ()
    assert store.read("missing") == ()
    with pytest.raises(ValueError):
        store.read("a", -1)
