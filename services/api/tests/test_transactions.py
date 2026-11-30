"""Serialized transactions, dedupe receipts, expected versions, and injected RNG (ADR 0002)."""

from __future__ import annotations

import asyncio
import json
from typing import Any

import pytest
from fastapi.testclient import TestClient
from tally_rules import TallyRules, TallyState

from app.commands import Emit, dispatch_message
from app.engine import (
    RANDOM_DRAWN,
    Accepted,
    Command,
    Decision,
    DomainEvent,
    DrawRequest,
    Duplicate,
    DuplicateReceipt,
    GameEngine,
    InMemoryEventStore,
    Plan,
    ReceiptKey,
    Rejection,
    ScriptedRng,
    StreamHead,
    SystemRng,
    TableState,
    replay,
    seated_engine,
)
from app.main import handle_text
from app.rooms import ROOMS, GameRoom, create_room
from app.rules import DEFAULT_RULES_MODULE_ID, require_rules_module

GAME = "tx"


def tally(rng: ScriptedRng | None = None, store: InMemoryEventStore | None = None) -> Any:
    rules = TallyRules()
    engine = GameEngine(GAME, rules, TallyState(), store or InMemoryEventStore(), rng)
    return engine, rules


def roll(msg_id: str = "m1", version: int | None = 0, actor: str = "p1") -> Command:
    return Command("ADD_ROLLED", actor, {}, msg_id, version)


# Draws


def test_requested_draws_become_recorded_facts_and_the_rules_resume() -> None:
    rng = ScriptedRng([3])  # randbelow(6) -> 3, so the d6 shows 4
    engine, _ = tally(rng)

    result = engine.execute(roll())

    assert isinstance(result, Accepted)
    assert [(e.event.type, dict(e.event.payload)) for e in result.events] == [
        ("ROLL_REQUESTED", {}),
        (RANDOM_DRAWN, {"purpose": "tally", "sides": 6, "values": [4]}),
        ("ADDED", {"amount": 4}),
    ]
    assert {e.state_version for e in result.events} == {1}  # one transaction
    assert rng.draws == 1
    assert engine.state.total == 4


def test_replay_reads_recorded_draws_and_never_draws_again() -> None:
    store = InMemoryEventStore()
    engine, _ = tally(ScriptedRng([3, 0]), store)
    engine.execute(roll("m1"))
    engine.execute(roll("m2", version=1))

    no_more_values = ScriptedRng([])
    rebuilt, _ = tally(no_more_values, store)

    assert rebuilt.state == engine.state == replay(TallyRules(), TallyState(), store.read(GAME))
    assert engine.state.total == 5
    assert no_more_values.draws == 0


class ScriptRules:
    """Rules whose decide and resume return whatever the test scripts."""

    def __init__(self, decide: Decision, resume: Decision) -> None:
        self._decide, self._resume = decide, resume

    def decide(self, state: TallyState, command: Command) -> Decision:
        return self._decide

    def reduce(self, state: TallyState, event: DomainEvent) -> TallyState:
        return state

    def resume(self, state: TallyState) -> Decision:
        return self._resume


DRAW = Plan(draws=(DrawRequest("test", sides=6),))


@pytest.mark.parametrize(
    ("rules", "error", "match"),
    [
        (
            ScriptRules(Plan((DomainEvent(RANDOM_DRAWN, {"values": [6]}),)), Plan()),
            ValueError,
            "cannot plan",
        ),
        (ScriptRules(DRAW, Rejection("late", "Changed my mind.")), RuntimeError, "rejected after"),
        (ScriptRules(DRAW, DRAW), RuntimeError, "kept requesting draws"),
    ],
)
def test_rules_cannot_fake_draws_reject_after_drawing_or_draw_forever(
    rules: ScriptRules, error: type[Exception], match: str
) -> None:
    store = InMemoryEventStore()
    engine = GameEngine(GAME, rules, TallyState(), store, ScriptedRng([0] * 100))

    with pytest.raises(error, match=match):
        engine.execute(Command("GO", "p1"))

    assert store.head(GAME) == StreamHead()


@pytest.mark.parametrize(
    "kwargs",
    [
        {"purpose": "", "sides": 6},
        {"purpose": "x", "sides": 1},
        {"purpose": "x", "sides": True},
        {"purpose": "x", "sides": 6, "count": 0},
        {"purpose": "x", "sides": 6, "count": 101},
        {"purpose": "x", "sides": 6, "count": 2.0},
    ],
)
def test_draw_requests_are_validated(kwargs: dict[str, Any]) -> None:
    with pytest.raises(ValueError):
        DrawRequest(**kwargs)


def test_rng_sources() -> None:
    scripted = ScriptedRng([5])
    with pytest.raises(AssertionError, match="outside"):
        scripted.randbelow(5)
    assert scripted.randbelow(6) == 5
    with pytest.raises(AssertionError, match="ran out"):
        scripted.randbelow(6)

    system = SystemRng()
    assert {system.randbelow(6) for _ in range(500)} == set(range(6))


# Receipts and versions


def test_a_retry_returns_the_original_receipt_before_any_version_check() -> None:
    rng = ScriptedRng([3])
    engine, rules = tally(rng)
    first = engine.execute(roll())
    assert isinstance(first, Accepted) and first.receipt is not None
    assert first.receipt.positions == (1, 2, 3)

    retry = engine.execute(roll())  # expected version 0 is stale now; the receipt wins

    assert retry == Duplicate(first.receipt)
    assert rng.draws == 1
    assert len(rules.commands) == 1
    assert engine.head == StreamHead(state_version=1, position=3)
    assert engine.state.total == 4


def test_a_reused_client_msg_id_with_another_payload_is_rejected() -> None:
    engine, _ = tally()
    engine.execute(Command("ADD", "p1", {"amount": 1}, "m1", 0))

    result = engine.execute(Command("ADD", "p1", {"amount": 2}, "m1", 1))

    assert isinstance(result, Rejection) and result.code == "client_msg_id_reused"
    assert engine.state.total == 1


def test_a_stale_command_is_refused_before_the_rules_see_it() -> None:
    engine, rules = tally()
    engine.execute(Command("ADD", "p1", {"amount": 1}, "m1", 0))

    stale = engine.execute(Command("ADD", "p2", {"amount": 5}, "m2", 0))

    assert isinstance(stale, Rejection) and stale.code == "stale_version"
    assert [c.client_msg_id for c in rules.commands] == ["m1"]
    assert isinstance(engine.execute(Command("ADD", "p2", {"amount": 5}, "m2", 1)), Accepted)


def test_only_commits_leave_receipts_and_receipts_are_per_actor() -> None:
    engine, _ = tally()

    assert isinstance(engine.execute(Command("ADD", "p1", {"amount": -1}, "m1")), Rejection)
    assert engine.execute(Command("NOOP", "p1", {}, "m2")) == Accepted(commit=None)

    for msg_id in ("m1", "m2"):  # neither left a receipt, so both IDs are still free
        assert isinstance(engine.execute(Command("ADD", "p1", {"amount": 1}, msg_id)), Accepted)
    assert isinstance(engine.execute(Command("ADD", "p2", {"amount": 1}, "m1")), Accepted)
    assert engine.state.total == 3


def test_the_store_writes_a_receipt_only_with_its_commit() -> None:
    store = InMemoryEventStore()
    key = ReceiptKey("p1", "m1", "digest")

    with pytest.raises(ValueError):
        store.append(GAME, 0, [DomainEvent("ADDED", {"bad": object()})], key)
    assert store.receipt(GAME, "p1", "m1") is None

    commit = store.append(GAME, 0, [DomainEvent("ADDED", {"amount": 1})], key)
    assert store.receipt(GAME, "p1", "m1") == commit.receipt
    with pytest.raises(DuplicateReceipt):
        store.append(GAME, 1, [DomainEvent("ADDED", {"amount": 1})], key)
    assert store.head(GAME) == StreamHead(state_version=1, position=1)


# Enforced rooms


def seated(rng: ScriptedRng | None = None) -> tuple[GameRoom, list[Any], list[str]]:
    """An active room with fake recording sockets; returns the room, sockets, and player ids."""
    engine = seated_engine(GAME, TallyRules(), TallyState(), InMemoryEventStore(), rng=rng)
    module = require_rules_module(DEFAULT_RULES_MODULE_ID)
    room = GameRoom(game_id=GAME, rules_module=module, mode="enforced", engine=engine)
    sockets = [RecordingSocket(), RecordingSocket()]
    players = [room.connections.add(ws)["id"] for ws in sockets]  # type: ignore[arg-type]
    for player_id, seat_id in zip(players, ("seat-1", "seat-2")):
        claim = {"kind": "COMMAND", "type": "CLAIM_SEAT", "payload": {"seat_id": seat_id}}
        dispatch_message(room, player_id, json.dumps(claim))
    return room, sockets, players


def play(command_type: str, payload: Any, msg_id: str, version: int) -> str:
    return json.dumps(
        {
            "kind": "COMMAND",
            "type": command_type,
            "payload": payload,
            "client_msg_id": msg_id,
            "expected_state_version": version,
        }
    )


def test_a_retried_gameplay_command_gets_the_same_receipt_and_rolls_once() -> None:
    rng = ScriptedRng([3])
    room, _, (player, _) = seated(rng)

    first = dispatch_message(room, player, play("ADD_ROLLED", {}, "m1", 2))
    retry = dispatch_message(room, player, play("ADD_ROLLED", {}, "m1", 2))

    receipt = {"client_msg_id": "m1", "state_version": 3, "positions": [3, 4, 5]}
    assert [(e.event_type, e.audience, e.cursor) for e in first] == [
        ("ROLL_REQUESTED", "room", (3, 3)),
        (RANDOM_DRAWN, "room", (4, 3)),
        ("ADDED", "room", (5, 3)),
        ("COMMAND_RECEIPT", "sender", None),
    ]
    assert first[-1].payload == {**receipt, "duplicate": False}
    assert retry == [Emit("COMMAND_RECEIPT", {**receipt, "duplicate": True}, "sender", "seat-1")]
    assert rng.draws == 1


def test_two_seats_cannot_both_act_on_the_same_state_version() -> None:
    room, _, (first, second) = seated()

    accepted = dispatch_message(room, first, play("ADD", {"amount": 1}, "a1", 2))
    stale = dispatch_message(room, second, play("ADD", {"amount": 9}, "b1", 2))

    assert accepted[-1].event_type == "COMMAND_RECEIPT"
    assert stale == [
        Emit(
            "ERROR",
            {
                "message": "Expected state version 2, but the game is at 3.",
                "code": "stale_version",
                "client_msg_id": "b1",
            },
            "sender",
            second,
        )
    ]
    assert room.engine is not None and room.engine.state.rules.total == 1


class RecordingSocket:
    """A fake websocket whose sends yield to the event loop, so concurrent senders interleave."""

    def __init__(self) -> None:
        self.received: list[dict[str, Any]] = []

    async def send_text(self, text: str) -> None:
        await asyncio.sleep(0)
        self.received.append(json.loads(text))


def test_the_room_lock_keeps_every_connection_in_commit_order() -> None:
    room, sockets, (first, second) = seated()

    async def race() -> None:
        await asyncio.gather(
            handle_text(room, sockets[0], first, play("ADD_EACH", {"amounts": [1, 2]}, "a1", 2)),
            handle_text(room, sockets[1], second, play("ADD_EACH", {"amounts": [3, 4]}, "b1", 3)),
        )

    asyncio.run(race())

    for ws in sockets:
        positions = [e["position"] for e in ws.received if "position" in e]
        assert positions == [3, 4, 5, 6]


def test_private_traffic_never_creates_gaps_in_the_domain_cursor(client: TestClient) -> None:
    engine = seated_engine("tx-ws", TallyRules(), TallyState(), InMemoryEventStore())
    create_room("tx-ws", mode="enforced", engine=engine)
    try:
        with client.websocket_connect("/games/tx-ws/ws") as ws1:
            with client.websocket_connect("/games/tx-ws/ws") as ws2:
                seen: dict[int, list[dict[str, Any]]] = {1: [], 2: []}

                def read(ws: Any, n: int, who: int) -> None:
                    seen[who].extend(ws.receive_json() for _ in range(n))

                read(ws1, 2, 1)
                read(ws2, 2, 2)
                read(ws1, 1, 1)  # PLAYER_JOINED
                for ws, who, seat_id in ((ws1, 1, "seat-1"), (ws2, 2, "seat-2")):
                    ws.send_text(
                        json.dumps(
                            {
                                "kind": "COMMAND",
                                "type": "CLAIM_SEAT",
                                "payload": {"seat_id": seat_id},
                            }
                        )
                    )
                    read(ws, 2, who)
                    read(ws2 if who == 1 else ws1, 1, 3 - who)

                ws2.send_text(play("ADD", {"amount": -1}, "b1", 2))  # private rejection
                read(ws2, 1, 2)
                ws2.send_text(json.dumps({"kind": "COMMAND", "type": "MOVE_TOKEN"}))  # private
                read(ws2, 1, 2)
                ws1.send_text(play("ADD", {"amount": 2}, "a1", 2))
                read(ws1, 2, 1)  # ADDED, COMMAND_RECEIPT
                read(ws2, 1, 2)
                ws1.send_text(play("ADD", {"amount": 3}, "a2", 3))
                read(ws1, 2, 1)
                read(ws2, 1, 2)

        for who in (1, 2):
            domain = [(e["type"], e["position"]) for e in seen[who] if "position" in e]
            assert domain == [("SEAT_CLAIMED", 1), ("SEAT_CLAIMED", 2), ("ADDED", 3), ("ADDED", 4)]
        seqs = [e["seq"] for e in seen[1]]
        assert seqs != list(range(seqs[0], seqs[0] + len(seqs)))  # transport seq does have gaps
    finally:
        ROOMS.pop("tx-ws", None)


def test_table_engines_take_an_injected_rng() -> None:
    rng = ScriptedRng([0])
    engine = seated_engine(GAME, TallyRules(), TallyState(), InMemoryEventStore(), rng=rng)
    engine.execute(Command("CLAIM_SEAT", "c1", {"seat_id": "seat-1"}))
    engine.execute(Command("CLAIM_SEAT", "c2", {"seat_id": "seat-2"}))

    result = engine.execute(Command("ADD_ROLLED", "seat-1", {}, "m1", 2))

    assert isinstance(result, Accepted) and rng.draws == 1
    state: TableState[TallyState] = engine.state
    assert state.rules.total == 1
