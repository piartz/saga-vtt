"""Events a handler asks the transport to send."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Literal

# "sender": only the connection that sent the message; "room": every connection in the room;
# "others": every connection except the sender.
Audience = Literal["sender", "room", "others"]


@dataclass(frozen=True)
class Emit:
    """One event to send.

    Handlers return emits in order and the transport builds and sends each event in that order,
    so ``seq`` numbers are assigned exactly as they are sent.
    """

    event_type: str
    payload: dict[str, Any]
    audience: Audience
    actor_player_id: str | None = None
    # Domain events only: (position, state_version) in the game's event stream.
    cursor: tuple[int, int] | None = None


def error(
    actor_player_id: str, message: str, code: str = "rejected", **details: Any
) -> list[Emit]:
    """A private ERROR event for the sender.

    ``code`` is a stable machine-readable reason (see ``docs/protocol.md``); ``rejected`` is
    the generic code for a sandbox command its rules refused.
    """
    payload = {"message": message, "code": code, **details}
    return [Emit("ERROR", payload, "sender", actor_player_id)]
