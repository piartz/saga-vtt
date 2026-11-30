"""Generic game engine: the decide/reduce contract, event store, and command runtime.

Nothing here knows SAGA rules, rooms, or sockets. Enforced rooms run their commands through a
``GameEngine``; sandbox rooms keep the bootstrap handlers in ``app.commands.sandbox`` (ADR 0003).
"""

from app.engine.contract import (
    Command,
    Decision,
    DomainEvent,
    Plan,
    Rejection,
    Rules,
    canonical_event,
)
from app.engine.runtime import Accepted, ExecuteResult, GameEngine, replay
from app.engine.store import (
    Commit,
    EventStore,
    InMemoryEventStore,
    StoredEvent,
    StreamHead,
    VersionConflict,
)

__all__ = [
    "Accepted",
    "Command",
    "Commit",
    "Decision",
    "DomainEvent",
    "EventStore",
    "ExecuteResult",
    "GameEngine",
    "InMemoryEventStore",
    "Plan",
    "Rejection",
    "Rules",
    "StoredEvent",
    "StreamHead",
    "VersionConflict",
    "canonical_event",
    "replay",
]
