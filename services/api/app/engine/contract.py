"""The decide/reduce contract between the generic engine and a rules runtime (ADR 0002).

``decide`` validates an intent against the current state and returns either a typed rejection
or a plan of domain events. ``reduce`` applies one domain event to a state and returns the next
state. Both must be deterministic: no clocks, sockets, randomness, or content lookups that can
change between the original run and a replay. States should be immutable values so ``decide``
cannot change them by accident.

Rules never draw randomness. A plan may carry ``DrawRequest``s: the engine draws them from its
injected RNG, records each as a ``RANDOM_DRAWN`` fact, reduces it, and calls ``resume`` so the
rules can continue from the recorded values. Replay folds those facts and never draws again.

Domain events are facts, stored and replayed as canonical JSON. The engine reduces the
canonical form, so a live game and a replay of its stored events see identical input.
"""

from __future__ import annotations

import hashlib
import json
from collections.abc import Mapping
from dataclasses import dataclass, field
from typing import Any, Protocol, TypeVar

StateT = TypeVar("StateT")

RANDOM_DRAWN = "RANDOM_DRAWN"
"""Engine-owned fact: ``{"purpose": str, "sides": int, "values": [int, ...]}``."""


@dataclass(frozen=True)
class Command:
    """An intent, already parsed from its transport envelope.

    ``actor_player_id`` is the issuing player (a seat ID in seated games), or None for a
    command the server issues itself, such as a presence update. Clients cannot send those.

    A player command with a ``client_msg_id`` is deduplicated: a retry with the same payload
    returns the original receipt. ``expected_state_version``, when given, must match the game's
    current state version, so a command decided against an older state is refused.
    """

    type: str
    actor_player_id: str | None
    payload: Mapping[str, Any] = field(default_factory=dict)
    client_msg_id: str | None = None
    expected_state_version: int | None = None


@dataclass(frozen=True)
class DomainEvent:
    """A committed gameplay fact. The payload must be a JSON object."""

    type: str
    payload: Mapping[str, Any] = field(default_factory=dict)
    actor_player_id: str | None = None


@dataclass(frozen=True)
class Rejection:
    """Why a command was refused. A rejected command changes nothing."""

    code: str
    message: str


MAX_DRAW_COUNT = 100


@dataclass(frozen=True)
class DrawRequest:
    """Ask the engine for ``count`` independent integers from 1 to ``sides``."""

    purpose: str
    sides: int
    count: int = 1

    def __post_init__(self) -> None:
        if not self.purpose:
            raise ValueError("A draw needs a purpose.")
        if isinstance(self.sides, bool) or not isinstance(self.sides, int) or self.sides < 2:
            raise ValueError(f"Draw {self.purpose} needs at least 2 sides.")
        if isinstance(self.count, bool) or not isinstance(self.count, int):
            raise ValueError(f"Draw {self.purpose} count must be an integer.")
        if not 1 <= self.count <= MAX_DRAW_COUNT:
            raise ValueError(f"Draw {self.purpose} count must be 1..{MAX_DRAW_COUNT}.")


@dataclass(frozen=True)
class Plan:
    """The facts an accepted command produces, in order, then any draws to make.

    Draws happen after these events are reduced; the rules continue in ``resume``. Pending
    choices join the plan in P05.1.
    """

    events: tuple[DomainEvent, ...] = ()
    draws: tuple[DrawRequest, ...] = ()


Decision = Plan | Rejection


class Rules(Protocol[StateT]):
    """What a rules runtime provides to the engine."""

    def decide(self, state: StateT, command: Command) -> Decision:
        """Validate ``command`` against ``state`` without changing it."""
        ...

    def reduce(self, state: StateT, event: DomainEvent) -> StateT:
        """Apply one committed fact and return the next state."""
        ...

    def resume(self, state: StateT) -> Decision:
        """Continue after requested draws were recorded and reduced into ``state``.

        Return ``Plan()`` when nothing is pending. A rejection here is a bug: the draws are
        already facts and cannot be taken back.
        """
        ...


def encode_event(event: DomainEvent) -> str:
    """Serialize an event as canonical JSON. Raises ``ValueError`` if it is not representable."""
    if not isinstance(event.type, str) or not event.type:
        raise ValueError("Domain event type must be a non-empty string.")
    if event.actor_player_id is not None and not isinstance(event.actor_player_id, str):
        raise ValueError(f"Domain event {event.type} actor_player_id must be a string or None.")
    if not isinstance(event.payload, Mapping):
        raise ValueError(f"Domain event {event.type} payload must be a JSON object.")
    record = {
        "type": event.type,
        "actor_player_id": event.actor_player_id,
        "payload": dict(event.payload),
    }
    try:
        return json.dumps(record, sort_keys=True, separators=(",", ":"), allow_nan=False)
    except (TypeError, ValueError) as exc:
        raise ValueError(
            f"Domain event {event.type} payload is not JSON-serializable: {exc}"
        ) from exc


def decode_event(text: str) -> DomainEvent:
    record = json.loads(text)
    return DomainEvent(
        type=record["type"],
        payload=record["payload"],
        actor_player_id=record["actor_player_id"],
    )


def canonical_event(event: DomainEvent) -> DomainEvent:
    """Return the event exactly as the store will hand it back."""
    return decode_event(encode_event(event))


def command_digest(command: Command) -> str:
    """Identify a command's intent for dedupe: its type and canonical payload."""
    try:
        body = json.dumps(
            {"type": command.type, "payload": dict(command.payload)},
            sort_keys=True,
            separators=(",", ":"),
            allow_nan=False,
        )
    except (TypeError, ValueError) as exc:
        raise ValueError(f"Command {command.type} payload is not JSON-serializable: {exc}") from exc
    return hashlib.sha256(body.encode("utf-8")).hexdigest()
