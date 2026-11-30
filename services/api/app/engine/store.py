"""Event-store interface and the in-memory adapter (ADR 0002).

Each game has one append-only stream. Two counters describe it:

- ``position`` is the domain event cursor: the 1-based index of an event in its stream.
- ``state_version`` counts committed transactions. One commit may hold several events, and
  ``state_version`` advances by one per commit, never on rejections or empty plans.

``append`` is optimistic: it commits only if the caller's ``expected_state_version`` matches
the stream head, and it commits all of a transaction's events or none of them, together with
the command's dedupe receipt when there is one. Receipt keys are unique per game, actor, and
``client_msg_id``. Snapshot checkpoints arrive with durable storage in P14.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from typing import Protocol

from app.engine.contract import DomainEvent, decode_event, encode_event


@dataclass(frozen=True)
class StreamHead:
    state_version: int = 0
    position: int = 0


@dataclass(frozen=True)
class StoredEvent:
    position: int
    state_version: int
    event: DomainEvent


@dataclass(frozen=True)
class ReceiptKey:
    actor_player_id: str
    client_msg_id: str
    command_digest: str


@dataclass(frozen=True)
class Receipt:
    """What an accepted command committed, kept so a retry gets the same answer."""

    actor_player_id: str
    client_msg_id: str
    command_digest: str
    state_version: int
    positions: tuple[int, ...]


@dataclass(frozen=True)
class Commit:
    game_id: str
    state_version: int
    events: tuple[StoredEvent, ...]
    receipt: Receipt | None = None


class VersionConflict(Exception):
    def __init__(self, game_id: str, expected: int, actual: int) -> None:
        super().__init__(
            f"Game {game_id} is at state version {actual}, not the expected {expected}."
        )
        self.game_id = game_id
        self.expected = expected
        self.actual = actual


class DuplicateReceipt(Exception):
    pass


class EventStore(Protocol):
    def head(self, game_id: str) -> StreamHead: ...

    def append(
        self,
        game_id: str,
        expected_state_version: int,
        events: Sequence[DomainEvent],
        receipt_key: ReceiptKey | None = None,
    ) -> Commit: ...

    def read(self, game_id: str, after_position: int = 0) -> tuple[StoredEvent, ...]: ...

    def receipt(self, game_id: str, actor_player_id: str, client_msg_id: str) -> Receipt | None: ...


@dataclass(frozen=True)
class _Record:
    state_version: int
    encoded_event: str


class InMemoryEventStore:
    """Keeps encoded events per game, so stored history is detached from caller objects."""

    def __init__(self) -> None:
        self._streams: dict[str, list[_Record]] = {}
        self._receipts: dict[tuple[str, str, str], Receipt] = {}

    def head(self, game_id: str) -> StreamHead:
        stream = self._streams.get(game_id)
        if not stream:
            return StreamHead()
        return StreamHead(state_version=stream[-1].state_version, position=len(stream))

    def append(
        self,
        game_id: str,
        expected_state_version: int,
        events: Sequence[DomainEvent],
        receipt_key: ReceiptKey | None = None,
    ) -> Commit:
        if not events:
            raise ValueError("A commit needs at least one event.")
        head = self.head(game_id)
        if expected_state_version != head.state_version:
            raise VersionConflict(game_id, expected_state_version, head.state_version)
        if receipt_key is not None:
            index = (game_id, receipt_key.actor_player_id, receipt_key.client_msg_id)
            if index in self._receipts:
                raise DuplicateReceipt(f"{index} already has a receipt.")

        state_version = head.state_version + 1
        # Encode everything before touching the stream, so a bad event commits nothing.
        records = [_Record(state_version, encode_event(event)) for event in events]
        stream = self._streams.setdefault(game_id, [])
        stream.extend(records)
        stored = tuple(
            StoredEvent(head.position + offset, state_version, decode_event(record.encoded_event))
            for offset, record in enumerate(records, start=1)
        )
        receipt = None
        if receipt_key is not None:
            receipt = Receipt(
                actor_player_id=receipt_key.actor_player_id,
                client_msg_id=receipt_key.client_msg_id,
                command_digest=receipt_key.command_digest,
                state_version=state_version,
                positions=tuple(e.position for e in stored),
            )
            self._receipts[(game_id, receipt.actor_player_id, receipt.client_msg_id)] = receipt
        return Commit(game_id, state_version, stored, receipt)

    def receipt(self, game_id: str, actor_player_id: str, client_msg_id: str) -> Receipt | None:
        return self._receipts.get((game_id, actor_player_id, client_msg_id))

    def read(self, game_id: str, after_position: int = 0) -> tuple[StoredEvent, ...]:
        if after_position < 0:
            raise ValueError("after_position cannot be negative.")
        stream = self._streams.get(game_id, [])
        return tuple(
            StoredEvent(position, record.state_version, decode_event(record.encoded_event))
            for position, record in enumerate(stream[after_position:], start=after_position + 1)
        )
