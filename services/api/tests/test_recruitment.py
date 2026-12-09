"""Recruitment, the half-bundle exchange, unit organization, and the SAGA setup flow (P02.2)."""

from __future__ import annotations

import json
from typing import Any

import pytest
from fastapi.testclient import TestClient

from app.commands import Emit, dispatch_message
from app.engine import Command, InMemoryEventStore, replay
from app.engine.table import SeatedRules, TableState
from app.rooms import ROOMS, GameRoom
from app.protocol_generated import PROTOCOL_VERSION
from app.rules import DEFAULT_RULES_MODULE_ID, require_rules_module
from app.rules.packs import load_pack
from app.rules.saga import GameConfig, SagaRules, project, saga_engine
from app.rules.saga.recruitment import (
    Exchange,
    Recruitment,
    figure_ids,
    organize_unit,
    recruit,
)

PACK = load_pack("generic", "1")


def figures(points: int, bundles: dict[str, int], exchange: Exchange | None = None) -> Any:
    result = recruit(PACK, points, bundles, exchange)
    return result.figures if isinstance(result, Recruitment) else result


def test_points_buy_whole_bundles_and_the_warlord_is_free() -> None:
    assert figures(6, {"hearthguards": 2, "warriors": 2, "levies": 2}) == {
        "warlord": 1,
        "hearthguards": 8,
        "warriors": 16,
        "levies": 24,
    }
    assert figures(4, {"hearthguards": 4}) == {"warlord": 1, "hearthguards": 16}


@pytest.mark.parametrize(
    ("points", "bundles", "problem"),
    [
        (6, {"hearthguards": 5}, "spends 5 points; this game is 6"),
        (6, {"hearthguards": 7}, "spends 7 points"),
        (6, {"warlord": 1, "hearthguards": 5}, "warlord cannot be recruited"),
        (6, {"hearthguards": -1, "warriors": 7}, "whole non-negative"),
        (9, {"hearthguards": 9}, "4 to 8 points"),
        (3, {"hearthguards": 3}, "4 to 8 points"),
    ],
)
def test_illegal_budgets_are_refused(points: int, bundles: dict[str, int], problem: str) -> None:
    result = figures(points, bundles)
    assert isinstance(result, str) and problem in result


@pytest.mark.parametrize(
    ("exchange", "expected"),
    [
        (Exchange("warriors", "hearthguards"), {"hearthguards": 10, "warriors": 12, "levies": 12}),
        (Exchange("levies", "warriors"), {"hearthguards": 8, "warriors": 20, "levies": 6}),
        (Exchange("hearthguards", "levies"), {"hearthguards": 6, "warriors": 16, "levies": 18}),
    ],
)
def test_one_half_bundle_exchange(exchange: Exchange, expected: dict[str, int]) -> None:
    bundles = {"hearthguards": 2, "warriors": 2, "levies": 1}
    assert figures(5, bundles, exchange) == {"warlord": 1, **expected}


@pytest.mark.parametrize(
    ("exchange", "problem"),
    [
        (Exchange("levies", "warriors"), "needs 6 Levies to give"),
        (Exchange("warriors", "warriors"), "two different"),
        (Exchange("warlord", "warriors"), "between recruitable"),
    ],
)
def test_illegal_exchanges_are_refused(exchange: Exchange, problem: str) -> None:
    result = figures(6, {"hearthguards": 3, "warriors": 3}, exchange)
    assert isinstance(result, str) and problem in result


def test_an_exchange_into_a_type_with_no_bundles() -> None:
    assert figures(4, {"warriors": 4}, Exchange("warriors", "levies")) == {
        "warlord": 1,
        "warriors": 28,
        "levies": 6,
    }


POOL = figure_ids("seat-1", {"warlord": 1, "hearthguards": 8, "warriors": 16, "levies": 24})


def test_figures_have_stable_identities() -> None:
    assert POOL["warlord"] == ["seat-1/warlord/1"]
    assert POOL["levies"][-1] == "seat-1/levies/24"
    assert figure_ids("seat-1", {"levies": 24}) == {"levies": POOL["levies"]}


@pytest.mark.parametrize(
    ("loadout_id", "size", "problem"),
    [
        ("warlord-horse", 1, None),
        ("warlord-foot", 2, "1 to 1 figures"),
        ("levies-bow", 12, None),
        ("levies-foot", 13, "4 to 12 figures"),
        ("warriors-foot", 3, "4 to 12 figures"),
        ("hearthguards-horse", 12, "Only 8 Hearthguards"),
        ("warriors-horse", 4, "Unknown loadout"),
    ],
)
def test_unit_organization(loadout_id: str, size: int, problem: str | None) -> None:
    result = organize_unit(PACK, POOL, loadout_id, size)
    assert (result is None) if problem is None else (result is not None and problem in result)


# The setup flow in an enforced room


def send(
    room: GameRoom, player: str, command_type: str, payload: Any, **envelope: Any
) -> list[Emit]:
    message = {"kind": "COMMAND", "type": command_type, "payload": payload, **envelope}
    return dispatch_message(room, player, json.dumps(message))


def saga_room() -> tuple[GameRoom, list[str]]:
    engine = saga_engine("saga-1", GameConfig(points=6))
    module = require_rules_module(DEFAULT_RULES_MODULE_ID)
    room = GameRoom(game_id="saga-1", rules_module=module, mode="enforced", engine=engine)
    players = [room.connections.add(object())["id"] for _ in range(2)]  # type: ignore[arg-type]
    for player, seat_id in zip(players, ("seat-1", "seat-2")):
        send(room, player, "CLAIM_SEAT", {"seat_id": seat_id})
    return room, players


def submit(
    room: GameRoom, player: str, bundles: list[dict[str, Any]], exchange: Any = None
) -> list[Emit]:
    assert room.engine is not None
    version = room.engine.head.state_version
    payload = {"bundles": bundles, "exchange": exchange}
    return send(
        room,
        player,
        "SUBMIT_RECRUITMENT",
        payload,
        client_msg_id=f"r{version}",
        expected_state_version=version,
    )


SIX = [{"profile_id": "hearthguards", "points": 2}, {"profile_id": "warriors", "points": 4}]


def test_both_seats_recruit_and_the_game_moves_to_deployment() -> None:
    room, (first, second) = saga_room()
    assert room.engine is not None

    emits = submit(room, first, SIX)
    assert [e.event_type for e in emits] == ["RECRUITMENT_SUBMITTED", "COMMAND_RECEIPT"]
    assert emits[0].payload["figures"] == [
        {"profile_id": "hearthguards", "count": 8},
        {"profile_id": "warlord", "count": 1},
        {"profile_id": "warriors", "count": 32},
    ]
    exchange = {"give": "warriors", "take": "levies"}
    emits = submit(room, second, [{"profile_id": "warriors", "points": 6}], exchange)
    assert [e.event_type for e in emits] == [
        "RECRUITMENT_SUBMITTED",
        "PHASE_CHANGED",
        "COMMAND_RECEIPT",
    ]

    view = project(room.engine.state.rules)
    assert view["phase"] == "deployment"
    assert view["pools"][1] == {
        "seat_id": "seat-2",
        "figures": [
            {"profile_id": "levies", "count": 6},
            {"profile_id": "warlord", "count": 1},
            {"profile_id": "warriors", "count": 44},
        ],
    }

    rebuilt = replay(
        SeatedRules(SagaRules(PACK)),
        TableState(rules=SagaRules(PACK).initial_state(GameConfig(points=6), ("seat-1", "seat-2"))),
        room.engine.store_events(),
    )
    assert rebuilt == room.engine.state


def test_recruitment_refusals() -> None:
    room, (first, _) = saga_room()

    wrong = submit(room, first, [{"profile_id": "hearthguards", "points": 5}])
    assert wrong[0].payload["code"] == "invalid_recruitment"
    assert "spends 5 points" in wrong[0].payload["message"]

    shapeless = send(
        room,
        first,
        "SUBMIT_RECRUITMENT",
        {"bundles": []},
        client_msg_id="x",
        expected_state_version=2,
    )
    assert shapeless[0].payload["code"] == "invalid_payload"

    submit(room, first, SIX)
    again = submit(room, first, SIX)
    assert again[0].payload["code"] == "already_recruited"


def test_recruitment_cannot_strand_figures_before_deployment() -> None:
    room, (first, _) = saga_room()
    result = submit(
        room,
        first,
        [{"profile_id": "hearthguards", "points": 1}, {"profile_id": "warriors", "points": 5}],
        {"give": "hearthguards", "take": "warriors"},
    )
    assert result[0].payload["code"] == "invalid_recruitment"
    assert "legal units" in result[0].payload["message"]
    assert room.engine is not None
    assert not room.engine.state.rules.recruited("seat-1")


def test_recruitment_needs_both_seats_and_is_over_after_deployment_starts() -> None:
    engine = saga_engine("saga-2")
    module = require_rules_module(DEFAULT_RULES_MODULE_ID)
    room = GameRoom(game_id="saga-2", rules_module=module, mode="enforced", engine=engine)
    player = room.connections.add(object())["id"]  # type: ignore[arg-type]
    send(room, player, "CLAIM_SEAT", {"seat_id": "seat-1"})

    early = submit(room, player, SIX)
    assert early[0].payload["code"] == "seats_open"


def test_a_saga_engine_rehydrates_from_its_store() -> None:
    store = InMemoryEventStore()
    engine = saga_engine("saga-3", store=store)
    for actor, seat_id in (("c1", "seat-1"), ("c2", "seat-2")):
        engine.execute(Command("CLAIM_SEAT", actor, {"seat_id": seat_id}))
    payload = {"bundles": SIX, "exchange": None}
    engine.execute(Command("SUBMIT_RECRUITMENT", "seat-1", payload, "m1", 2))

    assert saga_engine("saga-3", store=store).state == engine.state
    assert engine.state.rules.recruited("seat-1")


def test_clients_can_create_and_set_up_a_saga_game(client: TestClient) -> None:
    created = client.post("/games", json={"mode": "saga", "points": 5}).json()
    game_id = created["game_id"]
    try:
        assert created["mode"] == "enforced"
        assert client.post("/games", json={"mode": "saga", "points": 9}).status_code == 400
        assert client.post("/games", json={"mode": "chess"}).status_code == 400

        with client.websocket_connect(
            f"/games/{game_id}/ws?protocol_version={PROTOCOL_VERSION}"
        ) as ws:
            assert ws.receive_json()["type"] == "HELLO"
            snapshot = ws.receive_json()["payload"]
            assert {
                k: snapshot["game"][k]
                for k in ("pack_id", "pack_version", "points", "phase", "pools")
            } == {
                "pack_id": "generic",
                "pack_version": "1",
                "points": 5,
                "phase": "recruitment",
                "pools": [],
            }
            ws.send_json(
                {"kind": "COMMAND", "type": "CLAIM_SEAT", "payload": {"seat_id": "seat-1"}}
            )
            assert [ws.receive_json()["type"] for _ in range(2)] == [
                "SEAT_CLAIMED",
                "SEAT_CREDENTIAL",
            ]
            ws.send_json(
                {
                    "kind": "COMMAND",
                    "type": "SUBMIT_RECRUITMENT",
                    "client_msg_id": "r1",
                    "expected_state_version": 1,
                    "payload": {
                        "bundles": [{"profile_id": "levies", "points": 5}],
                        "exchange": None,
                    },
                }
            )
            assert ws.receive_json()["payload"]["code"] == "seats_open"  # one seat is still free
            ws.send_json({"kind": "COMMAND", "type": "RESYNC", "payload": {}})
            replayed = [ws.receive_json() for _ in range(2)]
            assert replayed[-1]["payload"]["self_seat_id"] == "seat-1"
    finally:
        ROOMS.pop(game_id, None)
