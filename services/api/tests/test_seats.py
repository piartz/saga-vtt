"""Stable seats, resume credentials, presence, and pause on disconnect (ADR 0001)."""

from __future__ import annotations

import json
import time
from collections.abc import Iterator
from contextlib import ExitStack
from typing import Any

import pytest
from fastapi.testclient import TestClient
from tally_rules import TallyRules, TallyState

from app.connections import RoomConnectionManager
from app.engine import (
    CLAIM_SEAT,
    SEAT_CLAIMED,
    SYNC_PRESENCE,
    Accepted,
    Command,
    Decision,
    DomainEvent,
    GameEngine,
    InMemoryEventStore,
    Plan,
    Rejection,
    SeatCredentials,
    SeatedRules,
    StreamHead,
    TableState,
    replay,
    seated_engine,
)
from app.rooms import ROOMS, create_room

GAME = "seats"


def tally_table(store: InMemoryEventStore | None = None) -> GameEngine[TableState[TallyState]]:
    return seated_engine(GAME, TallyRules(), TallyState(), store or InMemoryEventStore())


def claim(seat_id: object, actor: str = "conn-a") -> Command:
    return Command(CLAIM_SEAT, actor, {"seat_id": seat_id})


def presence(*seat_ids: str) -> Command:
    return Command(SYNC_PRESENCE, None, {"connected_seat_ids": list(seat_ids)})


def add(amount: int, seat_id: str = "seat-1") -> Command:
    return Command("ADD", seat_id, {"amount": amount})


def event_types(result: object) -> list[str]:
    assert isinstance(result, Accepted), result
    return [stored.event.type for stored in result.events]


def full_table() -> GameEngine[TableState[TallyState]]:
    engine = tally_table()
    engine.execute(claim("seat-1"))
    engine.execute(claim("seat-2", actor="conn-b"))
    return engine


# Table rules


def test_claiming_every_seat_activates_the_table_in_fixed_seat_order() -> None:
    engine = tally_table()

    second = engine.execute(claim("seat-2", actor="conn-b"))
    assert isinstance(second, Accepted)
    assert second.events[0].event == DomainEvent(SEAT_CLAIMED, {"seat_id": "seat-2"}, "seat-2")
    assert (engine.state.status, engine.state.claimed_seat_ids) == ("seating", ("seat-2",))

    engine.execute(claim("seat-1"))
    assert engine.state.status == "active"
    assert engine.state.claimed_seat_ids == ("seat-1", "seat-2")


@pytest.mark.parametrize(
    ("seat_id", "code"),
    [
        ("seat-3", "unknown_seat"),
        (None, "unknown_seat"),
        (1, "unknown_seat"),
        ("seat-1", "seat_taken"),
    ],
)
def test_bad_seat_claims_are_rejected(seat_id: object, code: str) -> None:
    engine = tally_table()
    engine.execute(claim("seat-1"))

    result = engine.execute(claim(seat_id, actor="conn-b"))

    assert isinstance(result, Rejection) and result.code == code
    assert engine.head == StreamHead(state_version=1, position=1)


def test_gameplay_needs_a_claimed_seat_and_an_active_table() -> None:
    engine = tally_table()
    engine.execute(claim("seat-1"))

    seating = engine.execute(add(1))
    assert isinstance(seating, Rejection) and seating.code == "seats_open"

    engine.execute(claim("seat-2", actor="conn-b"))
    for stranger in ("conn-a", "seat-3"):
        refused = engine.execute(add(1, seat_id=stranger))
        assert isinstance(refused, Rejection) and refused.code == "not_seated"

    assert event_types(engine.execute(add(2))) == ["ADDED"]
    assert engine.state.rules.contributors == ("seat-1",)

    engine.execute(presence("seat-1"))
    paused = engine.execute(add(1, seat_id="seat-1"))
    assert isinstance(paused, Rejection) and paused.code == "game_paused"
    assert engine.state.rules.total == 2


def test_presence_pauses_and_resumes_only_on_a_real_change() -> None:
    engine = tally_table()
    engine.execute(claim("seat-1"))
    assert event_types(engine.execute(presence())) == []  # still seating: no pause

    engine.execute(claim("seat-2", actor="conn-b"))
    before = engine.head
    assert event_types(engine.execute(presence("seat-1", "seat-2"))) == []
    assert engine.head == before

    paused = engine.execute(presence("seat-1"))
    assert isinstance(paused, Accepted)
    assert paused.events[0].event.payload == {"absent_seat_ids": ["seat-2"]}
    assert engine.state.status == "paused"
    assert event_types(engine.execute(presence())) == []  # already paused
    assert event_types(engine.execute(presence("seat-2"))) == []  # seat-1 is now away

    assert event_types(engine.execute(presence("seat-1", "seat-2"))) == ["GAME_RESUMED"]
    assert engine.state.status == "active"
    assert engine.head.state_version == before.state_version + 2  # one pause, one resume


def test_players_cannot_send_server_commands_and_the_server_has_no_others() -> None:
    engine = full_table()

    forged = engine.execute(Command(SYNC_PRESENCE, "seat-1", {"connected_seat_ids": []}))
    unknown = engine.execute(Command("ADD", None, {"amount": 1}))

    assert isinstance(forged, Rejection) and forged.code == "unknown_command"
    assert isinstance(unknown, Rejection) and unknown.code == "unknown_command"
    assert engine.state.status == "active"


def test_pause_keeps_the_rules_state_and_the_stream_replays() -> None:
    store = InMemoryEventStore()
    engine = tally_table(store)
    engine.execute(claim("seat-1"))
    engine.execute(claim("seat-2", actor="conn-b"))
    engine.execute(add(2))
    engine.execute(presence("seat-2"))
    engine.execute(presence("seat-1", "seat-2"))
    engine.execute(add(3, seat_id="seat-2"))

    assert engine.state.rules == TallyState(total=5, contributors=("seat-1", "seat-2"))
    rebuilt = replay(SeatedRules(TallyRules()), TableState(rules=TallyState()), store.read(GAME))
    assert rebuilt == engine.state
    assert tally_table(store).state == engine.state


class ImpostorRules:
    def decide(self, state: TallyState, command: Command) -> Decision:
        return Plan((DomainEvent(SEAT_CLAIMED, {"seat_id": "seat-1"}),))

    def reduce(self, state: TallyState, event: DomainEvent) -> TallyState:
        return state

    def resume(self, state: TallyState) -> Decision:
        return Plan()


def test_rules_runtimes_cannot_plan_table_events() -> None:
    store = InMemoryEventStore()
    engine = seated_engine(GAME, ImpostorRules(), TallyState(), store)
    engine.execute(claim("seat-1"))
    engine.execute(claim("seat-2", actor="conn-b"))

    with pytest.raises(ValueError, match="reserved table events"):
        engine.execute(Command("ANYTHING", "seat-1"))

    assert engine.head == StreamHead(state_version=2, position=2)


# Credentials and presence bindings


def test_resume_credentials_are_random_and_only_digests_are_kept() -> None:
    credentials = SeatCredentials()
    first = credentials.issue("seat-1")
    second = credentials.issue("seat-2")

    assert first != second and len(first) >= 43  # 32 random bytes, URL-safe base64
    assert credentials.seat_for(first) == "seat-1"
    assert credentials.seat_for(second) == "seat-2"
    assert credentials.seat_for(first + "x") is None
    assert credentials.seat_for("") is None
    stored = repr(credentials) + repr(vars(credentials))
    assert first not in stored and second not in stored
    with pytest.raises(ValueError, match="already has"):
        credentials.issue("seat-1")


def test_seat_bindings_follow_connections() -> None:
    manager = RoomConnectionManager()
    sockets: list[Any] = [object(), object(), object()]
    first, second, spectator = (manager.add(ws)["id"] for ws in sockets)
    manager.bind_seat(first, "seat-1")
    manager.bind_seat(second, "seat-1")

    assert manager.connected_seat_ids() == ["seat-1"]
    assert (manager.seat_of(first), manager.seat_of(spectator)) == ("seat-1", None)
    with pytest.raises(ValueError, match="already holds"):
        manager.bind_seat(first, "seat-2")
    with pytest.raises(ValueError, match="not connected"):
        manager.bind_seat("nobody", "seat-2")

    manager.remove(sockets[0])
    assert manager.connected_seat_ids() == ["seat-1"]
    manager.remove(sockets[1])
    assert manager.connected_seat_ids() == []
    assert manager.seat_ids_by_player_id == {}


# Over websockets


class Client:
    """One test connection that records what it receives."""

    def __init__(self, stack: ExitStack, ws: Any) -> None:
        self.stack = stack
        self.ws = ws
        self.received: list[dict[str, Any]] = []

    def send(self, command_type: str, payload: Any = None, **envelope: Any) -> None:
        message: dict[str, Any] = {"kind": "COMMAND", "type": command_type, **envelope}
        if payload is not None:
            message["payload"] = payload
        self.ws.send_text(json.dumps(message))

    def expect(self, *event_types: str) -> list[dict[str, Any]]:
        events = [self.ws.receive_json() for _ in event_types]
        self.received.extend(events)
        assert [e["type"] for e in events] == list(event_types)
        return events

    def error(self, message: str, code: str, **details: Any) -> None:
        payload = self.expect("ERROR")[0]["payload"]
        assert payload == {"message": message, "code": code, **details}

    def close(self) -> None:
        # Close before leaving the context: on exit the test client cancels the server task,
        # which would cut its disconnect handling short.
        self.ws.close(1000)
        self.stack.close()


class Table:
    def __init__(self, client: TestClient, game_id: str) -> None:
        self.client = client
        self.game_id = game_id
        self.store = InMemoryEventStore()
        self.engine = seated_engine(game_id, TallyRules(), TallyState(), self.store)
        self.room = create_room(game_id, mode="enforced", engine=self.engine)
        self.clients: list[Client] = []
        self.sent = 0

    def play(self, client: Client, command_type: str, payload: Any = None) -> str:
        """Send a gameplay command decided against the current state; returns its msg id."""
        self.sent += 1
        msg_id = f"m{self.sent}"
        version = self.engine.head.state_version
        client.send(command_type, payload, client_msg_id=msg_id, expected_state_version=version)
        return msg_id

    def connect(self, *others: Client) -> Client:
        stack = ExitStack()
        ws = stack.enter_context(self.client.websocket_connect(f"/games/{self.game_id}/ws"))
        joined = Client(stack, ws)
        joined.expect("HELLO", "TABLE_SNAPSHOT")
        for other in others:
            other.expect("PLAYER_JOINED")
        self.clients.append(joined)
        return joined

    def snapshot(self, client: Client) -> dict[str, Any]:
        return next(e for e in client.received if e["type"] == "TABLE_SNAPSHOT")["payload"]

    def claim(self, client: Client, seat_id: str, *others: Client) -> str:
        client.send("CLAIM_SEAT", {"seat_id": seat_id})
        _, credential = client.expect("SEAT_CLAIMED", "SEAT_CREDENTIAL")
        for other in others:
            assert other.expect("SEAT_CLAIMED")[0]["payload"] == {"seat_id": seat_id}
        assert credential["payload"]["seat_id"] == seat_id
        return str(credential["payload"]["resume_credential"])

    def sync(self, sender: Client, *others: Client) -> None:
        """Prove nothing else is queued: everyone's next event is the sender's PONG."""
        sender.send("PING")
        for each in (sender, *others):
            each.expect("PONG")

    def wait_until_empty(self) -> None:
        deadline = time.monotonic() + 5
        while self.room.connections.has_any():
            assert time.monotonic() < deadline, "server did not finish the disconnect"
            time.sleep(0.01)


@pytest.fixture
def table(client: TestClient) -> Iterator[Table]:
    table = Table(client, "seats-ws")
    yield table
    for each in table.clients:
        each.stack.close()
    ROOMS.pop("seats-ws", None)


def test_a_seat_survives_reconnecting_and_pauses_the_game_meanwhile(table: Table) -> None:
    a = table.connect()
    assert table.snapshot(a) == {
        "state_version": 0,
        "position": 0,
        "status": "seating",
        "seats": [
            {"seat_id": "seat-1", "claimed": False, "connected": False},
            {"seat_id": "seat-2", "claimed": False, "connected": False},
        ],
        "self_seat_id": None,
        "game": None,  # the tally runtime has no SAGA game state
    }
    a.send("ADD", {"amount": 1})
    a.error("Spectators cannot issue gameplay commands.", "spectator")
    credential_a = table.claim(a, "seat-1")
    a.send("CLAIM_SEAT", {"seat_id": "seat-2"})
    a.error("This connection already holds seat-1.", "seat_held")

    b = table.connect(a)
    assert table.snapshot(b)["seats"][0] == {
        "seat_id": "seat-1",
        "claimed": True,
        "connected": True,
    }
    b.send("CLAIM_SEAT", {"seat_id": "seat-1"})
    b.error("seat-1 is already claimed.", "seat_taken")
    credential_b = table.claim(b, "seat-2", a)

    table.play(a, "ADD", {"amount": 2})
    for each in (a, b):
        assert each.expect("ADDED")[0]["actor_player_id"] == "seat-1"
    a.expect("COMMAND_RECEIPT")

    a.close()
    absent = b.expect("SEAT_PRESENCE", "GAME_PAUSED", "PLAYER_LEFT")
    assert absent[0]["payload"] == {"seat_id": "seat-1", "connected": False}
    assert absent[1]["payload"] == {"absent_seat_ids": ["seat-1"]}
    msg_id = table.play(b, "ADD", {"amount": 1})
    b.error("The game is paused until every seat reconnects.", "game_paused", client_msg_id=msg_id)

    c = table.connect(b)
    snapshot = table.snapshot(c)
    assert (snapshot["status"], snapshot["state_version"], snapshot["position"]) == ("paused", 4, 4)
    c.send("RESUME_SEAT", {"resume_credential": "not-a-credential"})
    c.error("Resume credential not recognized.", "unknown_credential")
    c.send("RESUME_SEAT", {"resume_credential": credential_a})
    resumed = c.expect("SEAT_RESUMED", "SEAT_PRESENCE", "GAME_RESUMED")
    assert resumed[0]["payload"] == {"seat_id": "seat-1"}
    b.expect("SEAT_PRESENCE", "GAME_RESUMED")

    table.play(c, "ADD", {"amount": 3})
    for each in (b, c):
        assert each.expect("ADDED")[0]["actor_player_id"] == "seat-1"
    c.expect("COMMAND_RECEIPT")
    table.sync(c, b)

    assert table.engine.state.rules == TallyState(total=5, contributors=("seat-1", "seat-1"))
    assert table.engine.head.state_version == 6  # two claims, add, pause, resume, add
    for credential, holder in ((credential_a, a), (credential_b, b)):
        for each in table.clients:
            if each is not holder:
                assert credential not in json.dumps(each.received)
        stored = [(e.event.type, e.event.payload) for e in table.store.read(table.game_id)]
        assert credential not in json.dumps(stored)


def test_extra_connections_share_their_seat(table: Table) -> None:
    a = table.connect()
    credential_a = table.claim(a, "seat-1")
    b = table.connect(a)
    table.claim(b, "seat-2", a)

    a2 = table.connect(a, b)
    a2.send("RESUME_SEAT", {"resume_credential": credential_a})
    a2.expect("SEAT_RESUMED")  # seat-1 was already connected: no presence change, no resume
    table.play(a2, "ADD", {"amount": 4})
    for each in (a, b, a2):
        assert each.expect("ADDED")[0]["actor_player_id"] == "seat-1"
    a2.expect("COMMAND_RECEIPT")
    a2.send("RESUME_SEAT", {"resume_credential": credential_a})
    a2.error("This connection already holds seat-1.", "seat_held")

    a2.close()
    a.expect("PLAYER_LEFT")
    b.expect("PLAYER_LEFT")
    table.sync(b, a)
    assert table.engine.state.status == "active"


def test_an_enforced_game_outlives_its_connections(table: Table) -> None:
    a = table.connect()
    credential_a = table.claim(a, "seat-1")
    b = table.connect(a)
    credential_b = table.claim(b, "seat-2", a)

    a.close()
    b.expect("SEAT_PRESENCE", "GAME_PAUSED", "PLAYER_LEFT")
    b.close()
    table.wait_until_empty()

    assert ROOMS["seats-ws"] is table.room
    assert table.engine.state.status == "paused"

    a = table.connect()
    a.send("RESUME_SEAT", {"resume_credential": credential_a})
    a.expect("SEAT_RESUMED", "SEAT_PRESENCE")  # seat-2 is still away: no resume yet
    b = table.connect(a)
    b.send("RESUME_SEAT", {"resume_credential": credential_b})
    b.expect("SEAT_RESUMED", "SEAT_PRESENCE", "GAME_RESUMED")
    a.expect("SEAT_PRESENCE", "GAME_RESUMED")
    assert table.engine.state.status == "active"


def test_filling_the_table_pauses_at_once_if_a_seat_is_already_away(table: Table) -> None:
    a = table.connect()
    credential_a = table.claim(a, "seat-1")
    b = table.connect(a)

    a.close()
    b.expect("SEAT_PRESENCE", "PLAYER_LEFT")  # still seating: nothing to pause
    assert table.engine.state.status == "seating"

    table.claim(b, "seat-2")
    assert b.expect("GAME_PAUSED")[0]["payload"] == {"absent_seat_ids": ["seat-1"]}
    assert table.engine.state.status == "paused"

    a = table.connect(b)
    a.send("RESUME_SEAT", {"resume_credential": credential_a})
    a.expect("SEAT_RESUMED", "SEAT_PRESENCE", "GAME_RESUMED")
    b.expect("SEAT_PRESENCE", "GAME_RESUMED")
