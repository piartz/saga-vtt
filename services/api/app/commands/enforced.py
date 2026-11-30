"""Route commands in enforced rooms through the room's seated rules engine (ADRs 0001, 0003).

Enforced rooms never reach the sandbox handlers. The bootstrap token, dice, and undo commands
are refused here, whatever the rules runtime would do with them, so they cannot bypass rules
costs, geometry, or known random outcomes.

Each connection starts as a spectator. ``CLAIM_SEAT`` takes a free seat and privately returns
a resume credential; ``RESUME_SEAT`` presents one on a new connection to act for that seat
again. Several connections may hold the same seat; they act as that one seat. Every other
command is a gameplay command: spectators are refused, and a seated connection's command goes
to the engine as its seat.

Gameplay commands must carry a ``client_msg_id`` and the ``expected_state_version`` they were
decided against (ADR 0002). Committed events are broadcast in stream order, each with its
``position`` and ``state_version``, and the sender then gets a private ``COMMAND_RECEIPT``. A
retry with the same ``client_msg_id`` and payload gets that same receipt again and changes
nothing; rejections go privately to the sender.

Typed error codes on the wire and the protocol-version handshake arrive in P01.4.
"""

from __future__ import annotations

from typing import Any

from app.commands.emit import Emit, error
from app.engine import (
    CLAIM_SEAT,
    SYNC_PRESENCE,
    Accepted,
    Command,
    Duplicate,
    ExecuteResult,
    GameEngine,
    Receipt,
    Rejection,
    TableState,
)
from app.protocol_generated import TABLE_SNAPSHOTPayload
from app.rooms import GameRoom

SANDBOX_ONLY_COMMANDS = frozenset(
    {"MOVE_TOKEN", "ACTIVATE_TOKEN", "ROLL_DICE", "REQUEST_UNDO", "RESPOND_UNDO_REQUEST"}
)
RESUME_SEAT = "RESUME_SEAT"


def room_engine(room: GameRoom) -> GameEngine[TableState[Any]]:
    if room.engine is None:
        raise RuntimeError(f"Enforced room {room.game_id} has no rules engine.")
    return room.engine


def table_snapshot(room: GameRoom, self_seat_id: str | None) -> TABLE_SNAPSHOTPayload:
    engine = room_engine(room)
    table = engine.state
    connected = set(room.connections.connected_seat_ids())
    return {
        "state_version": engine.head.state_version,
        "position": engine.head.position,
        "status": table.status,
        "seats": [
            {
                "seat_id": seat_id,
                "claimed": seat_id in table.claimed_seat_ids,
                "connected": seat_id in connected,
            }
            for seat_id in table.seat_ids
        ],
        "self_seat_id": self_seat_id,
    }


def committed_emits(result: ExecuteResult) -> list[Emit]:
    if not isinstance(result, Accepted):
        raise RuntimeError(f"Expected an accepted command, got {result!r}.")
    return [
        Emit(
            stored.event.type,
            dict(stored.event.payload),
            "room",
            stored.event.actor_player_id,
            cursor=(stored.position, stored.state_version),
        )
        for stored in result.events
    ]


def receipt_emit(receipt: Receipt, duplicate: bool) -> Emit:
    payload = {
        "client_msg_id": receipt.client_msg_id,
        "state_version": receipt.state_version,
        "positions": list(receipt.positions),
        "duplicate": duplicate,
    }
    return Emit("COMMAND_RECEIPT", payload, "sender", receipt.actor_player_id)


def _is_version(value: object) -> bool:
    return isinstance(value, int) and not isinstance(value, bool) and value >= 0


def sync_presence(room: GameRoom) -> list[Emit]:
    """Tell the table which seats are connected; it pauses or resumes the game if needed."""
    connected = room.connections.connected_seat_ids()
    result = room_engine(room).execute(
        Command(SYNC_PRESENCE, None, {"connected_seat_ids": connected})
    )
    if isinstance(result, Rejection):
        raise RuntimeError(f"Presence update refused: {result.message}")
    return committed_emits(result)


def dispatch_enforced(
    room: GameRoom, actor: str, command_type: str, data: dict[str, Any]
) -> list[Emit]:
    engine = room_engine(room)
    if command_type in SANDBOX_ONLY_COMMANDS:
        return error(actor, f"{command_type} is only available in sandbox games.")

    payload = data.get("payload", {})
    if not isinstance(payload, dict):
        return error(actor, "Command payload must be an object.")
    client_msg_id = data.get("client_msg_id")
    msg_id = client_msg_id if isinstance(client_msg_id, str) else None
    seat_id = room.connections.seat_of(actor)

    if command_type in (CLAIM_SEAT, RESUME_SEAT) and seat_id is not None:
        return error(actor, f"This connection already holds {seat_id}.")
    if command_type == RESUME_SEAT:
        return _resume_seat(room, actor, payload)
    if command_type == CLAIM_SEAT:
        return _claim_seat(room, actor, Command(CLAIM_SEAT, actor, payload))
    if seat_id is None:
        return error(actor, "Spectators cannot issue gameplay commands.")
    if not msg_id:
        return error(actor, "Gameplay commands in enforced games need a client_msg_id.")
    expected = data.get("expected_state_version")
    if not _is_version(expected):
        return error(
            actor,
            "Gameplay commands in enforced games need an expected_state_version.",
            client_msg_id=msg_id,
        )

    command = Command(command_type, seat_id, payload, msg_id, expected)
    result = engine.execute(command)
    if isinstance(result, Rejection):
        return error(actor, result.message, client_msg_id=msg_id)
    if isinstance(result, Duplicate):
        return [receipt_emit(result.receipt, duplicate=True)]
    emits = committed_emits(result)
    if result.receipt is not None:
        emits.append(receipt_emit(result.receipt, duplicate=False))
    return emits


def _claim_seat(room: GameRoom, actor: str, command: Command) -> list[Emit]:
    result = room_engine(room).execute(command)
    if isinstance(result, Rejection):
        return error(actor, result.message)
    if not isinstance(result, Accepted):
        raise RuntimeError(f"Seat claim returned {result!r}.")
    claimed = result.events[0].event.payload["seat_id"]
    credential = room.seat_credentials.issue(claimed)
    room.connections.bind_seat(actor, claimed)
    private = {"seat_id": claimed, "resume_credential": credential}
    return [
        *committed_emits(result),
        Emit("SEAT_CREDENTIAL", private, "sender", claimed),
        *sync_presence(room),
    ]


def _resume_seat(room: GameRoom, actor: str, payload: dict[str, Any]) -> list[Emit]:
    credential = payload.get("resume_credential")
    seat_id = room.seat_credentials.seat_for(credential) if isinstance(credential, str) else None
    if seat_id is None:
        return error(actor, "Resume credential not recognized.")

    was_connected = seat_id in room.connections.connected_seat_ids()
    room.connections.bind_seat(actor, seat_id)
    emits = [Emit("SEAT_RESUMED", {"seat_id": seat_id}, "sender", seat_id)]
    if not was_connected:
        emits.append(
            Emit("SEAT_PRESENCE", {"seat_id": seat_id, "connected": True}, "room", seat_id)
        )
    return [*emits, *sync_presence(room)]
