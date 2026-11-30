"""Route commands in enforced rooms through the room's rules engine (ADR 0003).

Enforced rooms never reach the sandbox handlers. The bootstrap token, dice, and undo commands
are refused here, whatever the rules runtime would do with them, so they cannot bypass rules
costs, geometry, or known random outcomes. Every other command goes to ``GameEngine.execute``;
its committed events are broadcast to the room in stream order, and a rejection goes privately
to the sender.

Typed error codes on the wire and the protocol-version handshake arrive in P01.4.
"""

from __future__ import annotations

from typing import Any

from app.commands.emit import Emit, error
from app.engine import Command, Rejection
from app.rooms import GameRoom

SANDBOX_ONLY_COMMANDS = frozenset(
    {"MOVE_TOKEN", "ACTIVATE_TOKEN", "ROLL_DICE", "REQUEST_UNDO", "RESPOND_UNDO_REQUEST"}
)


def dispatch_enforced(
    room: GameRoom, actor: str, command_type: str, data: dict[str, Any]
) -> list[Emit]:
    if room.engine is None:
        raise RuntimeError(f"Enforced room {room.game_id} has no rules engine.")
    if command_type in SANDBOX_ONLY_COMMANDS:
        return error(actor, f"{command_type} is only available in sandbox games.")

    payload = data.get("payload", {})
    if not isinstance(payload, dict):
        return error(actor, "Command payload must be an object.")
    client_msg_id = data.get("client_msg_id")
    command = Command(
        type=command_type,
        actor_player_id=actor,
        payload=payload,
        client_msg_id=client_msg_id if isinstance(client_msg_id, str) else None,
    )

    result = room.engine.execute(command)
    if isinstance(result, Rejection):
        return error(actor, result.message)
    return [
        Emit(stored.event.type, dict(stored.event.payload), "room", stored.event.actor_player_id)
        for stored in result.events
    ]
