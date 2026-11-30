"""The SAGA rules runtime for enforced rooms (decide/reduce, ADR 0002).

The engine's table layer handles seats and pause; this runtime holds the game itself. So far
it covers setup recruitment (P02.2): each seat submits a recruitment for the configured points
once, and when every seat has, the game moves on to deployment. Later packages add
deployment, turns, Orders, activations, and combat on the same state.
"""

from __future__ import annotations

from dataclasses import dataclass, field, replace
from typing import Any, Literal

from app.engine import (
    Command,
    Decision,
    DomainEvent,
    GameEngine,
    InMemoryEventStore,
    Plan,
    Rejection,
    Rng,
    TableState,
    seated_engine,
)
from app.engine.table import SEAT_IDS
from app.protocol_generated import SagaGame
from app.rules.packs import load_pack
from app.rules.packs.models import Pack
from app.rules.saga.recruitment import (
    Exchange,
    figure_ids,
    recruit,
    recruitment_payload,
)

SetupPhase = Literal["recruitment", "deployment"]

SUBMIT_RECRUITMENT = "SUBMIT_RECRUITMENT"
RECRUITMENT_SUBMITTED = "RECRUITMENT_SUBMITTED"
PHASE_CHANGED = "PHASE_CHANGED"


@dataclass(frozen=True)
class GameConfig:
    pack_id: str = "generic"
    pack_version: str = "1"
    points: int = 6


@dataclass(frozen=True)
class SagaState:
    config: GameConfig
    seat_ids: tuple[str, ...]
    phase: SetupPhase = "recruitment"
    # seat id -> profile id -> undeployed figure ids (the recruitment pool)
    pools: dict[str, dict[str, tuple[str, ...]]] = field(default_factory=dict)

    def recruited(self, seat_id: str) -> bool:
        return seat_id in self.pools


class SagaRules:
    def __init__(self, pack: Pack) -> None:
        self.pack = pack

    def initial_state(self, config: GameConfig, seat_ids: tuple[str, ...]) -> SagaState:
        return SagaState(config=config, seat_ids=seat_ids)

    def decide(self, state: SagaState, command: Command) -> Decision:
        if command.type == SUBMIT_RECRUITMENT:
            return self._submit_recruitment(state, command)
        return Rejection("unknown_command", f"Unknown command {command.type}")

    def reduce(self, state: SagaState, event: DomainEvent) -> SagaState:
        if event.type == RECRUITMENT_SUBMITTED:
            seat_id = event.payload["seat_id"]
            counts = {f["profile_id"]: f["count"] for f in event.payload["figures"]}
            pool = {k: tuple(v) for k, v in figure_ids(seat_id, counts).items()}
            return replace(state, pools={**state.pools, seat_id: pool})
        if event.type == PHASE_CHANGED:
            return replace(state, phase=event.payload["phase"])
        raise ValueError(f"SAGA rules cannot apply {event.type}.")

    def resume(self, state: SagaState) -> Decision:
        return Plan()

    def _submit_recruitment(self, state: SagaState, command: Command) -> Decision:
        seat_id = command.actor_player_id
        assert seat_id is not None  # the table layer only passes seated actors
        if state.phase != "recruitment":
            return Rejection("wrong_phase", "Recruitment is over.")
        if state.recruited(seat_id):
            return Rejection("already_recruited", f"{seat_id} has already recruited.")

        payload = command.payload
        bundles: dict[str, Any] = {}
        for entry in payload.get("bundles", []):
            bundles[entry["profile_id"]] = bundles.get(entry["profile_id"], 0) + entry["points"]
        raw_exchange = payload.get("exchange")
        exchange = None if raw_exchange is None else Exchange(**raw_exchange)
        result = recruit(self.pack, state.config.points, bundles, exchange)
        if isinstance(result, str):
            return Rejection("invalid_recruitment", result)

        events = [DomainEvent(RECRUITMENT_SUBMITTED, recruitment_payload(seat_id, result), seat_id)]
        if all(s == seat_id or state.recruited(s) for s in state.seat_ids):
            events.append(DomainEvent(PHASE_CHANGED, {"phase": "deployment"}))
        return Plan(tuple(events))


def project(state: SagaState) -> SagaGame:
    """The public view of the game: config, setup phase, and each seat's undeployed figures."""
    return {
        "pack_id": state.config.pack_id,
        "pack_version": state.config.pack_version,
        "points": state.config.points,
        "phase": state.phase,
        "pools": [
            {
                "seat_id": seat_id,
                "figures": [
                    {"profile_id": profile_id, "count": len(ids)}
                    for profile_id, ids in sorted(pool.items())
                ],
            }
            for seat_id, pool in sorted(state.pools.items())
        ],
    }


def saga_engine(
    game_id: str,
    config: GameConfig | None = None,
    store: InMemoryEventStore | None = None,
    rng: Rng | None = None,
) -> GameEngine[TableState[SagaState]]:
    """A seated engine running the SAGA rules for ``config`` (default: generic pack, 6 points)."""
    config = config or GameConfig()
    rules = SagaRules(load_pack(config.pack_id, config.pack_version))
    initial = rules.initial_state(config, SEAT_IDS)
    return seated_engine(game_id, rules, initial, store or InMemoryEventStore(), rng=rng)
