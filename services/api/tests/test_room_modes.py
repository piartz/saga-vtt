"""Sandbox and enforced room modes and the dispatch boundary between them (ADR 0003)."""

from __future__ import annotations

import copy
import json
from collections.abc import Iterator
from typing import Any

import pytest
from fastapi.testclient import TestClient
from tally_rules import TallyRules, TallyState

from app.commands import (
    SANDBOX_COMMAND_HANDLERS,
    SANDBOX_ONLY_COMMANDS,
    Emit,
    connection_closed,
    connection_opened,
    dispatch_message,
)
from app.engine import (
    SEAT_IDS,
    Command,
    GameEngine,
    InMemoryEventStore,
    StreamHead,
    TableState,
    seated_engine,
)
from app.protocol_generated import InitiativeState
from app.rooms import ROOMS, GameRoom, create_room
from app.rules import DEFAULT_RULES_MODULE_ID, require_rules_module

RULES_MODULE = require_rules_module(DEFAULT_RULES_MODULE_ID)
SEATED_HEAD = StreamHead(state_version=2, position=2)  # after both seats are claimed


def tally_engine(game_id: str) -> tuple[GameEngine[TableState[TallyState]], TallyRules]:
    rules = TallyRules()
    return seated_engine(game_id, rules, TallyState(), InMemoryEventStore()), rules


def enforced_room(game_id: str = "enforced-1") -> tuple[GameRoom, TallyRules]:
    engine, rules = tally_engine(game_id)
    room = GameRoom(game_id=game_id, rules_module=RULES_MODULE, mode="enforced", engine=engine)
    return room, rules


def connect(room: GameRoom) -> str:
    """Register a fake connection and return its presence player id."""
    return room.connections.add(object())["id"]  # type: ignore[arg-type]


def seated_room(game_id: str = "enforced-1") -> tuple[GameRoom, TallyRules, str]:
    """An active enforced room; returns the presence id of the connection holding seat-1."""
    room, rules = enforced_room(game_id)
    players = [connect(room) for _ in SEAT_IDS]
    for player_id, seat_id in zip(players, SEAT_IDS):
        dispatch_message(room, player_id, command("CLAIM_SEAT", {"seat_id": seat_id}))
    assert engine_of(room).state.status == "active"
    return room, rules, players[0]


def engine_of(room: GameRoom) -> GameEngine[TableState[Any]]:
    assert room.engine is not None
    return room.engine


def sandbox_room(game_id: str = "sandbox-1") -> GameRoom:
    return GameRoom(game_id=game_id, rules_module=RULES_MODULE)


def command(command_type: str, payload: Any = None, **envelope: Any) -> str:
    message: dict[str, Any] = {"kind": "COMMAND", "type": command_type, **envelope}
    if payload is not None:
        message["payload"] = payload
    return json.dumps(message)


def play(command_type: str, payload: Any = None, msg_id: str = "m1", version: int = 2) -> str:
    """A gameplay command with the dedupe ID and expected version enforced rooms require."""
    return command(command_type, payload, client_msg_id=msg_id, expected_state_version=version)


def private_error(actor: str, message: str, code: str, **details: Any) -> list[Emit]:
    return [Emit("ERROR", {"message": message, "code": code, **details}, "sender", actor)]


@pytest.fixture
def registered_room_ids() -> Iterator[list[str]]:
    game_ids: list[str] = []
    yield game_ids
    for game_id in game_ids:
        ROOMS.pop(game_id, None)


def test_rooms_default_to_sandbox_without_an_engine(
    client: TestClient, registered_room_ids: list[str]
) -> None:
    game_id = client.post("/games").json()["game_id"]
    registered_room_ids.append(game_id)

    assert ROOMS[game_id].mode == "sandbox"
    assert ROOMS[game_id].engine is None
    assert sandbox_room().mode == "sandbox"


@pytest.mark.parametrize("make_room", [sandbox_room, lambda: enforced_room()[0]])
def test_mode_engine_and_credentials_cannot_change_after_creation(make_room: Any) -> None:
    room: GameRoom = make_room()
    other_engine, _ = tally_engine(room.game_id)

    with pytest.raises(AttributeError, match="mode cannot change"):
        room.mode = "enforced" if room.mode == "sandbox" else "sandbox"
    with pytest.raises(AttributeError, match="engine cannot change"):
        room.engine = other_engine
    with pytest.raises(AttributeError, match="seat_credentials cannot change"):
        room.seat_credentials = room.seat_credentials

    room.phase = "running"  # ordinary room state stays mutable
    assert room.phase == "running"


@pytest.mark.parametrize(
    ("mode", "engine_game_id", "message"),
    [
        ("enforced", None, "needs a rules engine"),
        ("sandbox", "bad-room", "does not use a rules engine"),
        ("practice", None, "Unknown game mode"),
        ("enforced", "another-room", "does not match"),
    ],
)
def test_invalid_mode_configurations_are_refused(
    mode: str, engine_game_id: str | None, message: str
) -> None:
    engine = tally_engine(engine_game_id)[0] if engine_game_id else None

    with pytest.raises(ValueError, match=message):
        create_room("bad-room", mode=mode, engine=engine)  # type: ignore[arg-type]

    assert "bad-room" not in ROOMS


def test_enforced_rooms_need_a_seated_engine() -> None:
    bare = GameEngine("bad-room", TallyRules(), TallyState(), InMemoryEventStore())

    with pytest.raises(ValueError, match="needs a seated engine"):
        create_room("bad-room", mode="enforced", engine=bare)  # type: ignore[arg-type]

    assert "bad-room" not in ROOMS


def test_enforced_room_commits_accepted_commands_and_broadcasts_their_events() -> None:
    room, rules, player = seated_room()

    emits = dispatch_message(room, player, play("ADD_EACH", {"amounts": [2, 3]}))

    receipt = {"client_msg_id": "m1", "state_version": 3, "positions": [3, 4], "duplicate": False}
    assert emits == [
        Emit("ADDED", {"amount": 2}, "room", "seat-1", cursor=(3, 3)),
        Emit("ADDED", {"amount": 3}, "room", "seat-1", cursor=(4, 3)),
        Emit("COMMAND_RECEIPT", receipt, "sender", "seat-1"),
    ]
    assert rules.commands == [Command("ADD_EACH", "seat-1", {"amounts": [2, 3]}, "m1", 2)]
    assert engine_of(room).state.rules.total == 5
    assert engine_of(room).head == StreamHead(state_version=3, position=4)


def test_enforced_rejection_is_private_and_changes_nothing() -> None:
    room, _, player = seated_room()

    emits = dispatch_message(room, player, play("ADD", {"amount": -1}))

    assert emits == private_error(
        player, "ADD needs a positive integer amount.", "invalid_amount", client_msg_id="m1"
    )
    assert engine_of(room).head == SEATED_HEAD
    assert engine_of(room).state.rules == TallyState()


def test_sandbox_only_commands_are_exactly_the_bootstrap_token_dice_and_undo_commands() -> None:
    assert SANDBOX_ONLY_COMMANDS == {
        "MOVE_TOKEN",
        "ACTIVATE_TOKEN",
        "ROLL_DICE",
        "REQUEST_UNDO",
        "RESPOND_UNDO_REQUEST",
    }
    assert SANDBOX_ONLY_COMMANDS <= set(SANDBOX_COMMAND_HANDLERS)


@pytest.mark.parametrize(
    ("command_type", "payload"),
    [
        ("MOVE_TOKEN", {"token_id": "A", "x_mm": 200, "y_mm": 200}),
        ("ACTIVATE_TOKEN", {"token_id": "A", "activation_type": "move"}),
        ("ROLL_DICE", {"count": 3, "sides": 6}),
        ("REQUEST_UNDO", {}),
        ("RESPOND_UNDO_REQUEST", {"accept": True}),
    ],
)
def test_sandbox_only_commands_are_refused_in_enforced_rooms(
    command_type: str, payload: dict[str, Any]
) -> None:
    room, rules, player = seated_room()
    tokens_before = copy.deepcopy(room.tokens)

    emits = dispatch_message(room, player, command(command_type, payload))

    assert emits == private_error(
        player, f"{command_type} is only available in sandbox games.", "sandbox_only"
    )
    assert rules.commands == []
    assert room.tokens == tokens_before
    assert engine_of(room).head == SEATED_HEAD


@pytest.mark.parametrize(
    ("command_type", "payload"),
    [("START_GAME", {}), ("CHOOSE_TURN_ORDER", {"choice": "FIRST"}), ("END_TURN", {})],
)
def test_other_commands_in_enforced_rooms_go_to_the_rules_not_the_sandbox(
    command_type: str, payload: dict[str, Any]
) -> None:
    room, rules, player = seated_room()

    emits = dispatch_message(room, player, play(command_type, payload))

    assert emits == private_error(
        player, f"Unknown command {command_type}", "unknown_command", client_msg_id="m1"
    )
    assert [c.type for c in rules.commands] == [command_type]
    assert (room.phase, room.round, room.initiative) == ("lobby", 0, None)


def test_ping_in_an_enforced_room_does_not_touch_game_state() -> None:
    room, rules, player = seated_room()

    emits = dispatch_message(room, player, command("PING", {"client_time": "t0"}))

    assert emits == [Emit("PONG", {"echo": {"client_time": "t0"}}, "room", player)]
    assert rules.commands == []
    assert engine_of(room).head == SEATED_HEAD


def test_enforced_rooms_check_the_payload_and_envelope_shape() -> None:
    room, rules, player = seated_room()
    need_id = "Gameplay commands in enforced games need a client_msg_id."
    need_version = "Gameplay commands in enforced games need an expected_state_version."

    assert dispatch_message(room, player, command("ADD", [1])) == private_error(
        player, "Command payload must be an object.", "invalid_envelope"
    )
    bad_version = "expected_state_version must be a non-negative integer."
    for msg_id in (None, ""):
        message = command("ADD", {"amount": 1}, client_msg_id=msg_id, expected_state_version=2)
        assert dispatch_message(room, player, message) == private_error(
            player, need_id, "missing_client_msg_id"
        )
    message = command("ADD", {"amount": 1}, client_msg_id=42, expected_state_version=2)
    assert dispatch_message(room, player, message) == private_error(
        player, "client_msg_id must be a string.", "invalid_envelope"
    )
    message = command("ADD", {"amount": 1}, client_msg_id="m1", expected_state_version=None)
    assert dispatch_message(room, player, message) == private_error(
        player, need_version, "missing_expected_state_version", client_msg_id="m1"
    )
    for version in (True, -1, "2", 2.0):
        message = command("ADD", {"amount": 1}, client_msg_id="m1", expected_state_version=version)
        assert dispatch_message(room, player, message) == private_error(
            player, bad_version, "invalid_envelope", client_msg_id="m1"
        )
    assert rules.commands == []
    assert engine_of(room).head == SEATED_HEAD

    dispatch_message(room, player, play("ADD"))
    assert rules.commands == [Command("ADD", "seat-1", {}, "m1", 2)]


@pytest.mark.parametrize(
    ("message", "error", "details"),
    [
        ("{", "Invalid JSON", {"code": "invalid_json"}),
        ("[1]", "Envelope must be a JSON object.", {}),
        ('"PING"', "Envelope must be a JSON object.", {}),
        ('{"kind": "EVENT", "type": "PING"}', "Envelope kind must be COMMAND.", {}),
        ('{"kind": "COMMAND", "type": 7}', "Envelope type must be a non-empty string.", {}),
        (
            '{"kind": "COMMAND", "type": "PING", "client_msg_id": "m9", "extra": 1}',
            "Unknown envelope field: extra.",
            {"client_msg_id": "m9"},
        ),
        (
            '{"kind": "COMMAND", "type": "PING", "payload": {"marker": 1}}',
            "Invalid PING: payload.marker is not allowed.",
            {"code": "invalid_payload"},
        ),
        (
            '{"kind": "COMMAND", "type": "MOVE_TOKEN", "payload": {"token_id": "A", "x_mm": true, "y_mm": 1}}',
            "Invalid MOVE_TOKEN: payload.x_mm must be an integer.",
            {"code": "invalid_payload"},
        ),
        (
            '{"kind": "COMMAND", "type": "CLAIM_SEAT", "payload": {}}',
            "Invalid CLAIM_SEAT: payload.seat_id is required.",
            {"code": "invalid_payload"},
        ),
    ],
)
def test_envelopes_and_schema_payloads_are_validated_in_both_modes(
    message: str, error: str, details: dict[str, Any]
) -> None:
    for room in (sandbox_room(), enforced_room()[0]):
        expected = {"code": "invalid_envelope", **details}
        assert dispatch_message(room, "p1", message) == private_error("p1", error, **expected)


def test_unknown_commands_differ_by_mode() -> None:
    message = command("SURRENDER", {}, client_msg_id="m1")
    assert dispatch_message(sandbox_room(), "p1", message) == private_error(
        "p1", "Unknown command SURRENDER", "unknown_command", client_msg_id="m1"
    )
    # Enforced rooms hand commands outside the schema to the rules runtime (spectators stop here).
    assert dispatch_message(enforced_room()[0], "p1", message) == private_error(
        "p1", "Spectators cannot issue gameplay commands.", "spectator"
    )


def lobby_initiative(winner: str, loser: str) -> InitiativeState:
    return {
        "winner_player_id": winner,
        "loser_player_id": loser,
        "winner_roll": 15,
        "loser_roll": 4,
        "chooser_choice": None,
        "first_player_id": None,
        "second_player_id": None,
    }


def test_enforced_rooms_skip_the_sandbox_join_and_leave_policies() -> None:
    sandbox = sandbox_room()
    enforced, _ = enforced_room()
    emitted_types: dict[str, list[list[str]]] = {}

    for room in (sandbox, enforced):
        sockets: list[Any] = [object(), object(), object()]
        first, second, third = (room.connections.add(ws) for ws in sockets)
        room.initiative = lobby_initiative(first["id"], second["id"])
        joined = connection_opened(room, third)

        room.phase = "running"
        room.active_player_id = first["id"]
        room.connections.remove(sockets[0])
        left = connection_closed(room, first)
        emitted_types[room.mode] = [[e.event_type for e in joined], [e.event_type for e in left]]

    assert emitted_types["sandbox"] == [
        ["HELLO", "INITIATIVE_RESET", "PLAYER_JOINED"],
        ["TURN_CHANGED", "PLAYER_LEFT"],
    ]
    assert emitted_types["enforced"] == [
        ["HELLO", "TABLE_SNAPSHOT", "PLAYER_JOINED"],
        ["PLAYER_LEFT"],
    ]
    assert enforced.initiative is not None
    assert enforced.active_player_id is not None


def test_enforced_room_over_websockets(client: TestClient, registered_room_ids: list[str]) -> None:
    engine, _ = tally_engine("enforced-ws")
    create_room("enforced-ws", mode="enforced", engine=engine)
    registered_room_ids.append("enforced-ws")

    with client.websocket_connect("/games/enforced-ws/ws") as ws1:
        assert [ws1.receive_json()["type"] for _ in range(2)] == ["HELLO", "TABLE_SNAPSHOT"]
        with client.websocket_connect("/games/enforced-ws/ws") as ws2:
            assert [ws2.receive_json()["type"] for _ in range(2)] == ["HELLO", "TABLE_SNAPSHOT"]
            assert ws1.receive_json()["type"] == "PLAYER_JOINED"

            for ws, other, seat_id in ((ws1, ws2, "seat-1"), (ws2, ws1, "seat-2")):
                ws.send_text(command("CLAIM_SEAT", {"seat_id": seat_id}))
                assert [ws.receive_json()["type"] for _ in range(2)] == [
                    "SEAT_CLAIMED",
                    "SEAT_CREDENTIAL",
                ]
                assert other.receive_json()["payload"] == {"seat_id": seat_id}

            ws1.send_text(play("ADD", {"amount": 2}))
            for ws in (ws1, ws2):
                added = ws.receive_json()
                assert (added["type"], added["payload"]) == ("ADDED", {"amount": 2})
                assert added["actor_player_id"] == "seat-1"
                assert (added["position"], added["state_version"]) == (3, 3)
            assert ws1.receive_json()["type"] == "COMMAND_RECEIPT"

            ws1.send_text(command("MOVE_TOKEN", {"token_id": "A", "x_mm": 200, "y_mm": 200}))
            assert ws1.receive_json()["payload"] == {
                "message": "MOVE_TOKEN is only available in sandbox games.",
                "code": "sandbox_only",
            }
            # The error was private: the other client's next event is the PONG below.
            ws1.send_text(command("PING", {"client_time": "t0"}))
            assert ws2.receive_json()["type"] == "PONG"
            assert ws1.receive_json()["type"] == "PONG"

            # Close explicitly and read before leaving the block: on exit the test client
            # cancels the server task, which would cut its disconnect handling short.
            ws2.close(1000)
            assert [ws1.receive_json()["type"] for _ in range(3)] == [
                "SEAT_PRESENCE",
                "GAME_PAUSED",
                "PLAYER_LEFT",
            ]

    assert engine.state.rules == TallyState(total=2, contributors=("seat-1",))
    assert engine.state.status == "paused"
    assert ROOMS["enforced-ws"].engine is engine  # enforced rooms outlive their connections
