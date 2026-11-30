"""Generic game engine: the decide/reduce contract, event store, and command runtime.

Nothing here knows SAGA rules, rooms, or sockets. Enforced rooms run their commands through a
seated ``GameEngine`` (``seated_engine``); sandbox rooms keep the bootstrap handlers in
``app.commands.sandbox`` (ADR 0003).
"""

from app.engine.contract import (
    RANDOM_DRAWN,
    Command,
    Decision,
    DomainEvent,
    DrawRequest,
    Plan,
    Rejection,
    Rules,
    canonical_event,
    command_digest,
)
from app.engine.credentials import SeatCredentials
from app.engine.rng import Rng, ScriptedRng, SystemRng
from app.engine.runtime import Accepted, Duplicate, ExecuteResult, GameEngine, replay
from app.engine.store import (
    Commit,
    DuplicateReceipt,
    EventStore,
    InMemoryEventStore,
    Receipt,
    ReceiptKey,
    StoredEvent,
    StreamHead,
    VersionConflict,
)
from app.engine.table import (
    CLAIM_SEAT,
    GAME_PAUSED,
    GAME_RESUMED,
    SEAT_CLAIMED,
    SEAT_IDS,
    SYNC_PRESENCE,
    TABLE_EVENT_TYPES,
    SeatedRules,
    TableState,
    TableStatus,
    seated_engine,
)

__all__ = [
    "CLAIM_SEAT",
    "GAME_PAUSED",
    "GAME_RESUMED",
    "RANDOM_DRAWN",
    "SEAT_CLAIMED",
    "SEAT_IDS",
    "SYNC_PRESENCE",
    "TABLE_EVENT_TYPES",
    "Accepted",
    "Command",
    "Commit",
    "Decision",
    "DomainEvent",
    "DrawRequest",
    "Duplicate",
    "DuplicateReceipt",
    "EventStore",
    "ExecuteResult",
    "GameEngine",
    "InMemoryEventStore",
    "Plan",
    "Receipt",
    "ReceiptKey",
    "Rejection",
    "Rng",
    "Rules",
    "ScriptedRng",
    "SeatCredentials",
    "SeatedRules",
    "StoredEvent",
    "StreamHead",
    "SystemRng",
    "TableState",
    "TableStatus",
    "VersionConflict",
    "canonical_event",
    "command_digest",
    "replay",
    "seated_engine",
]
