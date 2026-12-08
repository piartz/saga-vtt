"""Incoming envelope/payload validation, generated types, and enforced-room resync."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest
from fastapi import WebSocketDisconnect
from fastapi.testclient import TestClient
from tally_rules import TallyRules, TallyState

from app import protocol_generated
from app.commands import Emit, dispatch_message
from app.commands.validation import Envelope, EnvelopeError, parse_envelope, schema_error
from app.engine import InMemoryEventStore, seated_engine
from app.main import PROTOCOL_MISMATCH_CLOSE_CODE
from app.protocol_generated import PROTOCOL_VERSION
from app.rooms import ROOMS, GameRoom
from app.rules import DEFAULT_RULES_MODULE_ID, require_rules_module

SCHEMA_PATH = Path(__file__).resolve().parents[3] / "schemas" / "protocol.json"


def test_generated_python_types_match_the_schema_file() -> None:
    assert protocol_generated.PROTOCOL_SCHEMA == json.loads(SCHEMA_PATH.read_text())
    # Mixed required/optional fields stay mixed instead of all becoming optional.
    assert protocol_generated.ERRORPayload.__required_keys__ == {"message", "code"}
    assert protocol_generated.ERRORPayload.__optional_keys__ == {"client_msg_id"}
    assert protocol_generated.ROLL_DICEPayload.__required_keys__ == {"count", "sides"}


# What the web client sends today (apps/web/src/ui/App.tsx) must keep validating.
WEB_COMMANDS = [
    ("PING", {"client_time": "2026-11-30T12:00:00Z"}),
    ("MOVE_TOKEN", {"token_id": "A", "x_mm": 10, "y_mm": 20}),
    ("ACTIVATE_TOKEN", {"token_id": "A", "activation_type": "charge"}),
    ("ROLL_DICE", {"count": 3, "sides": 6, "modifier": 1}),
    ("START_GAME", {}),
    ("END_TURN", {}),
    ("CHOOSE_TURN_ORDER", {"choice": "SECOND"}),
    ("REQUEST_UNDO", {}),
    ("RESPOND_UNDO_REQUEST", {"accept": False}),
]


@pytest.mark.parametrize(("command_type", "payload"), WEB_COMMANDS)
def test_web_client_commands_validate(command_type: str, payload: dict[str, Any]) -> None:
    data = {"kind": "COMMAND", "type": command_type, "client_msg_id": "u1", "payload": payload}
    assert parse_envelope(data) == Envelope(command_type, payload, "u1", None)


@pytest.mark.parametrize(
    ("payload", "problem"),
    [
        ({"count": 21, "sides": 6}, "payload.count must be at most 20"),
        ({"count": 1.5, "sides": 6}, "payload.count must be an integer"),
        ({"count": 1}, "payload.sides is required"),
        ({"count": 1, "sides": 6, "modifier": False}, "payload.modifier must be an integer"),
    ],
)
def test_payload_problems_are_named(payload: dict[str, Any], problem: str) -> None:
    data = {"kind": "COMMAND", "type": "ROLL_DICE", "payload": payload}
    assert parse_envelope(data) == EnvelopeError(
        f"Invalid ROLL_DICE: {problem}.", None, "invalid_payload"
    )


def test_schema_subset() -> None:
    nullable = {"oneOf": [{"type": "string"}, {"type": "null"}]}
    assert schema_error(None, nullable, "x") is None
    assert schema_error(3, nullable, "x") == "x does not match any allowed shape"
    strings = {"type": "array", "items": {"type": "string"}}
    assert schema_error(["a", 1], strings, "x") == "x[1] must be a string"
    assert schema_error("CHARGE", {"$ref": "#/definitions/ActivationType"}, "x") == (
        "x must be one of: move, charge, shoot, rest"
    )


def test_resync_replays_missed_events_privately_then_snapshots() -> None:
    engine = seated_engine("rs", TallyRules(), TallyState(), InMemoryEventStore())
    module = require_rules_module(DEFAULT_RULES_MODULE_ID)
    room = GameRoom(game_id="rs", rules_module=module, mode="enforced", engine=engine)
    first, second, watcher = (room.connections.add(object())["id"] for _ in range(3))  # type: ignore[arg-type]

    def send(player: str, command_type: str, payload: Any, **envelope: Any) -> list[Emit]:
        message = {"kind": "COMMAND", "type": command_type, "payload": payload, **envelope}
        return dispatch_message(room, player, json.dumps(message))

    send(first, "CLAIM_SEAT", {"seat_id": "seat-1"})
    send(second, "CLAIM_SEAT", {"seat_id": "seat-2"})
    send(first, "ADD", {"amount": 5}, client_msg_id="m1", expected_state_version=2)

    replay = send(first, "RESYNC", {"after_position": 1})
    assert [(e.event_type, e.audience, e.cursor) for e in replay] == [
        ("SEAT_CLAIMED", "sender", (2, 2)),
        ("ADDED", "sender", (3, 3)),
        ("TABLE_SNAPSHOT", "sender", None),
    ]
    snapshot = replay[-1].payload
    assert (snapshot["self_seat_id"], snapshot["state_version"], snapshot["position"]) == (
        "seat-1",
        3,
        3,
    )

    spectator_view = send(watcher, "RESYNC", {})
    assert len(spectator_view) == 4 and spectator_view[-1].payload["self_seat_id"] is None
    assert send(watcher, "RESYNC", {"after_position": 9}) == [
        Emit(
            "ERROR",
            {
                "message": "after_position 9 is beyond the stream head.",
                "code": "resync_out_of_range",
            },
            "sender",
            watcher,
        )
    ]


def test_clients_on_another_protocol_version_are_refused_before_joining(client: TestClient) -> None:
    with client.websocket_connect("/games/hs/ws?protocol_version=1") as ws:
        refused = ws.receive_json()
        assert refused["type"] == "ERROR"
        assert refused["payload"]["code"] == "protocol_version_mismatch"
        with pytest.raises(WebSocketDisconnect) as closed:
            ws.receive_json()
    assert closed.value.code == PROTOCOL_MISMATCH_CLOSE_CODE
    assert "hs" not in ROOMS


@pytest.mark.parametrize("query", [f"?protocol_version={PROTOCOL_VERSION}", ""])
def test_matching_or_unstated_protocol_versions_join(client: TestClient, query: str) -> None:
    with client.websocket_connect(f"/games/hs-ok/ws{query}") as ws:
        hello = ws.receive_json()
    assert (hello["type"], hello["payload"]["protocol_version"]) == ("HELLO", PROTOCOL_VERSION)


@pytest.mark.parametrize("count", [0, 13])
def test_deployment_figure_list_length_is_bounded(count: int) -> None:
    data = {
        "kind": "COMMAND",
        "type": "DEPLOY_UNIT",
        "payload": {
            "loadout_id": "levies-foot",
            "figures": [{"x_q": 1000, "y_q": 1500}] * count,
        },
    }
    result = parse_envelope(data)
    assert isinstance(result, EnvelopeError) and result.code == "invalid_payload"
    assert "items" in result.message


@pytest.mark.parametrize("coordinate", [True, 1.5, -1, 12193, "1000", None])
def test_deployment_coordinates_require_bounded_integers(coordinate: Any) -> None:
    result = parse_envelope(
        {
            "kind": "COMMAND",
            "type": "DEPLOY_UNIT",
            "payload": {
                "loadout_id": "warlord-foot",
                "figures": [{"x_q": coordinate, "y_q": 1500}],
            },
        }
    )
    assert isinstance(result, EnvelopeError) and result.code == "invalid_payload"


def test_deployment_never_accepts_client_supplied_owner_id_or_base_size() -> None:
    for key, value in (("seat_id", "seat-2"), ("radius_q", 1), ("id", "seat-2/warlord/1")):
        result = parse_envelope(
            {
                "kind": "COMMAND",
                "type": "DEPLOY_UNIT",
                "payload": {
                    "loadout_id": "warlord-foot",
                    "figures": [{"x_q": 1000, "y_q": 1500, key: value}],
                },
            }
        )
        assert isinstance(result, EnvelopeError) and result.code == "invalid_payload"
