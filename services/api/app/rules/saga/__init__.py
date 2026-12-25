"""The SAGA rules runtime for enforced rooms (decide/reduce, ADR 0002).

The engine's table layer handles seats and pause. This runtime covers recruitment, Clash terrain
setup and deployment, pregame dice, and the Orders/Activation turn loop (MVP M1-M4); combat
follows on the same state.
"""

from __future__ import annotations

from copy import deepcopy
from dataclasses import dataclass, field, replace
from typing import Any, Literal, cast

from app.engine import (
    Command,
    Decision,
    DomainEvent,
    DrawRequest,
    GameEngine,
    InMemoryEventStore,
    Plan,
    Rejection,
    Rng,
    TableState,
    seated_engine,
)
from app.engine.table import SEAT_IDS
from app.geometry import INCH, Circle
from app.protocol_generated import (
    FreeGrant,
    PendingActivation,
    SagaCombat,
    SagaDeployment,
    SagaDie,
    SagaGame,
    SagaLoss,
    SagaMelee,
    SagaResult,
    SagaTerrainPiece,
    SagaTurn,
    SagaUnit,
)
from app.rules.packs import load_pack
from app.rules.packs.models import Pack
from app.rules.saga.deployment import (
    BANDS,
    TABLE_DEPTH,
    TABLE_WIDTH,
    base_radius,
    batch_sizes,
    can_form,
    deployment_zone,
    formation_problem,
    placement_problem,
    pool_unit_range,
)
from app.rules.saga.movement import gap_problem, obstacles
from app.rules.saga.recruitment import (
    Exchange,
    figure_ids,
    organize_unit,
    recruit,
    recruitment_payload,
)
from app.rules.saga.melee import MELEE_EVENTS, decide_melee, resume_melee
from app.rules.saga.scoring import game_over, record_loss
from app.rules.saga.shooting import (
    COMBAT_COMMANDS,
    COMBAT_EVENTS,
    decide_combat,
    reduce_combat,
    resume_combat,
)
from app.rules.saga.terrain import (
    CLASH_TERRAIN,
    DIAMETERS,
    MIN_PIECES_BEFORE_MOVE,
    position_problem,
)
from app.rules.saga.terrain import placement_problem as terrain_problem
from app.rules.saga.turns import (
    TURN_COMMANDS,
    TURN_EVENTS,
    decide_turn,
    initial_dice,
    reduce_turn,
    resume_turn,
    second_seat,
    turn_started,
)

SetupPhase = Literal["recruitment", "deployment", "pregame", "battle"]
TurnStep = Literal["roll", "orders", "activation"]
DeploymentStage = Literal[
    "first_player", "terrain", "declaration", "first_batch", "opponent", "remainder", "complete"
]
TERRAIN_COMMANDS = ("PLACE_TERRAIN", "MOVE_TERRAIN", "DECLINE_TERRAIN")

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
    units: tuple[SagaUnit, ...] = ()
    # Only the active deployment batch is editable; finishing it clears this list.
    editable_unit_ids: tuple[str, ...] = ()
    unit_serials: dict[str, int] = field(default_factory=dict)
    first_seat_id: str | None = None
    declared_units: int | None = None
    deployment_stage: DeploymentStage = "first_player"
    first_player_rolls: tuple[int, ...] = ()
    first_player_coin: int | None = None
    foot_radius_q: int = 125
    mounted_radius_q: int = 200
    # Turns (MVP M3). Turn 0 is the second player's pregame dice placement.
    turn_number: int = 0
    turn_seat_id: str | None = None
    turn_step: TurnStep | None = None
    dice_to_roll: int = 0
    pending_activation: tuple[str, str] | None = None  # (unit id, move | manoeuvre)
    dice: tuple[SagaDie, ...] = ()
    pending_draw: tuple[str, tuple[int, ...]] | None = None  # recorded SAGA dice to bind
    # Terrain setup (MVP M4): players alternate from the first player; after a piece is moved, the
    # other seat may place one final piece.
    terrain: tuple[SagaTerrainPiece, ...] = ()
    terrain_seat_id: str | None = None
    terrain_final_offer: bool = False
    terrain_serial: int = 0
    # Combat (MVP M5a): the shooting attack being resolved, then the last result for display.
    combat: SagaCombat | SagaMelee | None = None
    last_combat: Any = None  # SagaCombatResult | SagaMeleeResult
    # A declared charge: (target unit id, suggested placement in move order).
    pending_charge: tuple[str, tuple[Any, ...]] | None = None
    # The opponent's chance to spend the activated unit's fatigue (P08.1), and whether a fatigue
    # already limited the pending move or charge to S.
    pending_response: Any = None
    pending_reduced: bool = False
    # Free activations from special rules used this player turn (P11.1): (source unit, rule).
    grants_used: tuple[tuple[str, str], ...] = ()
    # End of game (MVP M6): losses per seat and profile, then the final result.
    ledger: tuple[SagaLoss, ...] = ()
    result: SagaResult | None = None

    def recruited(self, seat_id: str) -> bool:
        return seat_id in self.pools

    def deployed(self, seat_id: str) -> tuple[SagaUnit, ...]:
        return tuple(u for u in self.units if u["seat_id"] == seat_id)

    def deployment_actor(self) -> str | None:
        if self.deployment_stage in ("first_player", "complete"):
            return None
        if self.deployment_stage == "opponent":
            return next(s for s in self.seat_ids if s != self.first_seat_id)
        if self.deployment_stage == "terrain":
            return self.terrain_seat_id
        return self.first_seat_id


class SagaRules:
    def __init__(self, pack: Pack) -> None:
        self.pack = pack

    def initial_state(self, config: GameConfig, seat_ids: tuple[str, ...]) -> SagaState:
        return SagaState(
            config=config,
            seat_ids=seat_ids,
            foot_radius_q=base_radius(self.pack, False),
            mounted_radius_q=base_radius(self.pack, True),
            dice=initial_dice(seat_ids, self.pack.battle_board.dice_count),
        )

    def decide(self, state: SagaState, command: Command) -> Decision:
        if command.type == "CONCEDE":
            if state.phase == "ended":
                return Rejection("game_over", "The game is already over.")
            seat = command.actor_player_id
            other = next(s for s in state.seat_ids if s != seat)
            return Plan(tuple(game_over(self.pack, state, "concession", other)))
        if state.phase == "ended":
            return Rejection("game_over", "The game is over.")
        if command.type == SUBMIT_RECRUITMENT:
            return self._submit_recruitment(state, command)
        if command.type in (
            "ROLL_FIRST_PLAYER",
            "DECLARE_UNIT_COUNT",
            "DEPLOY_UNIT",
            "REPOSITION_DEPLOYMENT_UNIT",
            "RETURN_DEPLOYMENT_UNIT",
            "FINISH_DEPLOYMENT",
            *TERRAIN_COMMANDS,
        ):
            if state.phase != "deployment":
                return Rejection("wrong_phase", "This command is only available during deployment.")
            if command.type == "ROLL_FIRST_PLAYER":
                if state.first_seat_id is not None:
                    return Rejection("first_player_set", "The first player has already been drawn.")
                return Plan(draws=(DrawRequest("clash.first_player", 6, 2),))
            if command.actor_player_id != state.deployment_actor():
                return Rejection("not_deploying", "It is the other seat's deployment step.")
            if command.type in TERRAIN_COMMANDS:
                if state.deployment_stage != "terrain":
                    return Rejection("terrain_locked", "Terrain setup is over.")
                return self._terrain(state, command)
            if state.deployment_stage == "terrain":
                return Rejection("terrain_setup", "Finish placing terrain first.")
            if command.type == "DECLARE_UNIT_COUNT":
                return self._declare_unit_count(state, command)
            if state.deployment_stage == "declaration":
                return Rejection(
                    "count_required", "Declare your final unit count before deploying."
                )
            if command.type == "DEPLOY_UNIT":
                return self._deploy_unit(state, command)
            if command.type == "FINISH_DEPLOYMENT":
                return self._finish_deployment(state, command)
            return self._edit_deployment_unit(state, command)
        if command.type in TURN_COMMANDS:
            return decide_turn(self.pack, state, command)
        if command.type in COMBAT_COMMANDS:
            if state.phase != "battle":
                return Rejection("wrong_phase", "There is no combat outside the battle.")
            if state.combat is not None and state.combat["kind"] == "melee":
                return decide_melee(self.pack, state, command)
            return decide_combat(self.pack, state, command)
        return Rejection("unknown_command", f"Unknown command {command.type}")

    def reduce(self, state: SagaState, event: DomainEvent) -> SagaState:
        if event.type == RECRUITMENT_SUBMITTED:
            seat_id = event.payload["seat_id"]
            counts = {f["profile_id"]: f["count"] for f in event.payload["figures"]}
            pool = {k: tuple(v) for k, v in figure_ids(seat_id, counts).items()}
            return replace(state, pools={**state.pools, seat_id: pool})
        if event.type == PHASE_CHANGED:
            return replace(state, phase=event.payload["phase"])
        if event.type == "RANDOM_DRAWN":
            if event.payload["purpose"].startswith(("saga.", "combat.", "melee.")):
                values = tuple(event.payload["values"])
                return replace(state, pending_draw=(event.payload["purpose"], values))
            if event.payload["purpose"] == "clash.first_player":
                return replace(state, first_player_rolls=tuple(event.payload["values"]))
            if event.payload["purpose"] == "clash.first_player_tie":
                return replace(state, first_player_coin=event.payload["values"][0])
        if event.type == "FIRST_PLAYER_DETERMINED":
            first = event.payload["first_seat_id"]
            return replace(
                state, first_seat_id=first, deployment_stage="terrain", terrain_seat_id=first
            )
        if event.type == "TERRAIN_PLACED":
            return replace(
                state,
                terrain=(*state.terrain, event.payload["piece"]),
                terrain_serial=state.terrain_serial + 1,
                terrain_seat_id=self._other(state, event.payload["seat_id"]),
            )
        if event.type == "TERRAIN_MOVED":
            p = event.payload
            terrain = tuple(
                {**piece, "x_q": p["x_q"], "y_q": p["y_q"]} if piece["id"] == p["piece_id"] else piece
                for piece in state.terrain
            )
            return replace(
                state,
                terrain=terrain,  # type: ignore[arg-type]
                terrain_final_offer=True,
                terrain_seat_id=self._other(state, p["seat_id"]),
            )
        if event.type == "TERRAIN_DECLINED":
            return state
        if event.type == "UNIT_COUNT_DECLARED":
            return replace(
                state, declared_units=event.payload["units"], deployment_stage="first_batch"
            )
        if event.type == "UNIT_PLACED":
            unit = event.payload["unit"]
            seat, profile = unit["seat_id"], unit["profile_id"]
            ids = {f["id"] for f in unit["figures"]}
            pool = {
                **state.pools[seat],
                profile: tuple(f for f in state.pools[seat][profile] if f not in ids),
            }
            return replace(
                state,
                units=(*state.units, unit),
                pools={**state.pools, seat: pool},
                editable_unit_ids=(*state.editable_unit_ids, unit["id"]),
                unit_serials={**state.unit_serials, seat: state.unit_serials.get(seat, 0) + 1},
            )
        if event.type == "UNIT_REPOSITIONED":
            unit = event.payload["unit"]
            return replace(
                state, units=tuple(unit if u["id"] == unit["id"] else u for u in state.units)
            )
        if event.type == "UNIT_RETURNED":
            unit = next(u for u in state.units if u["id"] == event.payload["unit_id"])
            seat, profile = unit["seat_id"], unit["profile_id"]
            restored = [*state.pools[seat][profile], *(f["id"] for f in unit["figures"])]
            pool = {
                **state.pools[seat],
                profile: tuple(sorted(restored, key=lambda fid: int(fid.rsplit("/", 1)[-1]))),
            }
            return replace(
                state,
                units=tuple(u for u in state.units if u["id"] != unit["id"]),
                editable_unit_ids=tuple(
                    uid for uid in state.editable_unit_ids if uid != unit["id"]
                ),
                pools={**state.pools, seat: pool},
            )
        if event.type == "DEPLOYMENT_FINISHED":
            return replace(state, editable_unit_ids=())
        if event.type == "DEPLOYMENT_STAGE_CHANGED":
            return replace(state, deployment_stage=event.payload["stage"])
        if event.type in TURN_EVENTS:
            return reduce_turn(state, event)
        if event.type == "GAME_ENDED":
            return replace(state, result=event.payload["result"], combat=None, pending_activation=None)
        if event.type in ("CASUALTIES_REMOVED", "UNIT_DESTROYED"):
            unit = next(u for u in state.units if u["id"] == event.payload["unit_id"])
            lost = len(event.payload["figure_ids"]) if event.type == "CASUALTIES_REMOVED" else 0
            destroyed = 1 if event.type == "UNIT_DESTROYED" else 0
            ledger = record_loss(state.ledger, unit["seat_id"], unit["profile_id"], lost, destroyed)
            state = replace(state, ledger=ledger)
        if event.type in COMBAT_EVENTS or event.type in MELEE_EVENTS:
            return reduce_combat(state, event)
        raise ValueError(f"SAGA rules cannot apply {event.type}.")

    def resume(self, state: SagaState) -> Decision:
        turn = resume_turn(state)
        if turn is not None:
            return turn
        combat = resume_combat(self.pack, state)
        if combat is not None:
            return combat
        melee = resume_melee(self.pack, state)
        if melee is not None:
            return melee
        if state.first_player_rolls and state.first_seat_id is None:
            a, b = state.first_player_rolls
            if a == b and state.first_player_coin is None:
                # Seat order binds the coin in advance: 1 = seat-1, 2 = seat-2 (Q10).
                return Plan(draws=(DrawRequest("clash.first_player_tie", 2),))
            if a == b:
                assert state.first_player_coin is not None
                index = state.first_player_coin - 1
            else:
                index = 0 if a > b else 1
            return Plan(
                (
                    DomainEvent(
                        "FIRST_PLAYER_DETERMINED",
                        {
                            "first_seat_id": state.seat_ids[index],
                            "rolls": list(state.first_player_rolls),
                            "coin": state.first_player_coin,
                        },
                    ),
                )
            )
        return Plan()

    @staticmethod
    def _other(state: SagaState, seat: str) -> str:
        return next(s for s in state.seat_ids if s != seat)

    def _terrain(self, state: SagaState, command: Command) -> Decision:
        """Clash terrain setup (p.48): alternate placements; after three pieces a player may move
        one up to M instead, and the opponent may then place one final piece."""
        seat = command.actor_player_id
        assert seat is not None
        p = command.payload
        done = DomainEvent("DEPLOYMENT_STAGE_CHANGED", {"stage": "declaration"})
        if command.type == "DECLINE_TERRAIN":
            if not state.terrain_final_offer:
                return Rejection(
                    "no_final_offer", "Place a piece, or move one once three are on the table."
                )
            return Plan((DomainEvent("TERRAIN_DECLINED", {"seat_id": seat}, seat), done))
        if command.type == "PLACE_TERRAIN":
            problem = terrain_problem(
                p["type_id"], p["size"], p["diameter_q"], (p["x_q"], p["y_q"]), state.terrain
            )
            if problem:
                return Rejection("invalid_terrain", problem)
            piece: SagaTerrainPiece = {
                "id": f"terrain/{state.terrain_serial + 1}",
                "type_id": p["type_id"],
                "size": p["size"],
                "x_q": p["x_q"],
                "y_q": p["y_q"],
                "radius_q": p["diameter_q"] // 2,
            }
            placed = DomainEvent("TERRAIN_PLACED", {"seat_id": seat, "piece": piece}, seat)
            return Plan((placed, done) if state.terrain_final_offer else (placed,))
        if state.terrain_final_offer:
            return Rejection("final_offer", "Place one final piece, or decline.")
        if len(state.terrain) < MIN_PIECES_BEFORE_MOVE:
            return Rejection(
                "too_little_terrain", "A piece can be moved once three are on the table."
            )
        moving = next((t for t in state.terrain if t["id"] == p["piece_id"]), None)
        if moving is None:
            return Rejection("unknown_terrain", "That terrain piece is not on the table.")
        reach = BANDS["M"]
        if (p["x_q"] - moving["x_q"]) ** 2 + (p["y_q"] - moving["y_q"]) ** 2 > reach * reach:
            return Rejection("invalid_terrain", "A terrain piece can move at most M.")
        circle = Circle(p["x_q"], p["y_q"], moving["radius_q"])
        problem = position_problem(circle, state.terrain, moving["id"])
        if problem:
            return Rejection("invalid_terrain", problem)
        payload = {"seat_id": seat, "piece_id": moving["id"], "x_q": p["x_q"], "y_q": p["y_q"]}
        return Plan((DomainEvent("TERRAIN_MOVED", payload, seat),))

    def _declare_unit_count(self, state: SagaState, command: Command) -> Decision:
        if state.deployment_stage != "declaration":
            return Rejection("count_declared", "The final unit count has already been declared.")
        seat = command.actor_player_id
        assert seat is not None
        count = command.payload["units"]
        if not can_form(self.pack, {p: len(ids) for p, ids in state.pools[seat].items()}, count):
            return Rejection("invalid_unit_count", "Your pool cannot form that many legal units.")
        return Plan((DomainEvent("UNIT_COUNT_DECLARED", {"seat_id": seat, "units": count}, seat),))

    def _deploy_unit(self, state: SagaState, command: Command) -> Decision:
        seat = command.actor_player_id
        assert seat is not None
        pool = state.pools[seat]
        loadout_id = command.payload["loadout_id"]
        positions = command.payload["figures"]
        problem = organize_unit(
            self.pack, {p: list(ids) for p, ids in pool.items()}, loadout_id, len(positions)
        )
        if problem:
            return Rejection("invalid_unit", problem)
        loadout = next(x for x in self.pack.loadouts if x.id == loadout_id)
        radius = state.mounted_radius_q if "horse" in loadout.equipment_ids else state.foot_radius_q
        ids = pool[loadout.profile_id][: len(positions)]
        unit: SagaUnit = {
            "id": f"{seat}/unit/{state.unit_serials.get(seat, 0) + 1}",
            "seat_id": seat,
            "profile_id": loadout.profile_id,
            "loadout_id": loadout_id,
            "original_count": len(positions),
            "fatigue": 0,
            "activations_this_turn": 0,
            "move_charge_shoot_this_turn": 0,
            "figures": [
                {"id": fid, "x_q": pos["x_q"], "y_q": pos["y_q"], "radius_q": radius}
                for fid, pos in zip(ids, positions)
            ],
        }
        # Draft positions can be temporarily illegal while the player arranges the batch.
        # Pool ownership and legal unit sizes are always enforced; finish checks the layout.
        return Plan((DomainEvent("UNIT_PLACED", {"unit": unit}, seat),))

    def _edit_deployment_unit(self, state: SagaState, command: Command) -> Decision:
        uid = command.payload["unit_id"]
        unit = next((u for u in state.units if u["id"] == uid), None)
        if (
            unit is None
            or uid not in state.editable_unit_ids
            or unit["seat_id"] != command.actor_player_id
        ):
            return Rejection(
                "unit_locked", "Only units in your current deployment step can be changed."
            )
        if command.type == "RETURN_DEPLOYMENT_UNIT":
            return Plan((DomainEvent("UNIT_RETURNED", {"unit_id": uid}, command.actor_player_id),))
        positions = command.payload["figures"]
        if len(positions) != len(unit["figures"]):
            return Rejection(
                "invalid_unit", "Reposition every figure without changing the unit's size."
            )
        updated: SagaUnit = {
            **unit,
            "figures": [
                {**figure, "x_q": pos["x_q"], "y_q": pos["y_q"]}
                for figure, pos in zip(unit["figures"], positions)
            ],
        }
        return Plan((DomainEvent("UNIT_REPOSITIONED", {"unit": updated}, command.actor_player_id),))

    def _finish_deployment(self, state: SagaState, command: Command) -> Decision:
        seat = command.actor_player_id
        assert seat is not None
        deployed = state.deployed(seat)
        remaining = {p: len(ids) for p, ids in state.pools[seat].items()}
        if state.deployment_stage == "first_batch":
            assert state.declared_units is not None
            quota, _ = batch_sizes(state.declared_units)
            if len(deployed) != quota:
                return Rejection(
                    "incomplete_deployment",
                    f"Place exactly {quota} units in this step before finishing.",
                )
            if not any(u["profile_id"] == "warlord" for u in deployed):
                return Rejection("warlord_required", "Your first batch must include your Warlord.")
        elif any(remaining.values()):
            return Rejection(
                "incomplete_deployment", "Place every remaining figure before finishing deployment."
            )
        remaining_units = None
        if seat == state.first_seat_id:
            assert state.declared_units is not None
            remaining_units = state.declared_units - len(deployed)
        if not can_form(self.pack, remaining, remaining_units):
            return Rejection("unusable_remainder", self._remainder_problem(remaining, remaining_units))
        for unit in deployed:
            if unit["id"] not in state.editable_unit_ids:
                continue
            circles = [Circle(f["x_q"], f["y_q"], f["radius_q"]) for f in unit["figures"]]
            others = [
                Circle(f["x_q"], f["y_q"], f["radius_q"])
                for u in state.units
                if u["id"] != unit["id"]
                for f in u["figures"]
            ]
            problem = placement_problem(
                circles, deployment_zone(state.seat_ids.index(seat)), others
            )
            loadout = next(item for item in self.pack.loadouts if item.id == unit["loadout_id"])
            if problem is None:
                problem = formation_problem(
                    circles, "horse" in loadout.equipment_ids, ordered=False
                )
            if problem is None:
                problem = gap_problem(circles, obstacles(self.pack, state.units, unit))
            if problem:
                return Rejection(
                    "invalid_placement", f"Unit {unit['id'].rsplit('/', 1)[-1]}: {problem}"
                )
        events = [
            DomainEvent(
                "DEPLOYMENT_FINISHED",
                {
                    "seat_id": seat,
                    "unit_ids": list(state.editable_unit_ids),
                },
                seat,
            )
        ]
        next_stage = {"first_batch": "opponent", "opponent": "remainder", "remainder": "complete"}[
            state.deployment_stage
        ]
        events.append(DomainEvent("DEPLOYMENT_STAGE_CHANGED", {"stage": next_stage}))
        if next_stage == "complete":
            # Clash: the second player rolls three SAGA dice and places them before turn one.
            events.append(DomainEvent(PHASE_CHANGED, {"phase": "pregame"}))
            events.append(turn_started(self.pack, state, 0, second_seat(state)))
        return Plan(tuple(events))

    def _remainder_problem(self, remaining: dict[str, int], units: int | None) -> str:
        names = {p.id: p.name for p in self.pack.profiles}
        left = ", ".join(f"{n} {names[p]}" for p, n in sorted(remaining.items()) if n)
        span = pool_unit_range(self.pack, remaining)
        if units is None or span is None:
            return f"Your remaining figures ({left}) cannot be split into units of 4 to 12."
        if not left:
            return f"You declared {units} more units than you have deployed."
        low, high = span
        need = f"exactly {units} more unit{'s' if units != 1 else ''}"
        able = f"{low} unit{'s' if low != 1 else ''}" if low == high else f"{low} to {high} units"
        return (
            f"Your remaining figures ({left}) must form {need} to match your declared count, "
            f"but they can only form {able}. Return a unit to the pool and change its size."
        )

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
        if not can_form(self.pack, result.figures, None):
            return Rejection(
                "invalid_recruitment", "The recruited pool cannot be organized into legal units."
            )

        events = [DomainEvent(RECRUITMENT_SUBMITTED, recruitment_payload(seat_id, result), seat_id)]
        if all(s == seat_id or state.recruited(s) for s in state.seat_ids):
            events.append(DomainEvent(PHASE_CHANGED, {"phase": "deployment"}))
        return Plan(tuple(events))


def project(state: SagaState) -> SagaGame:
    """Public game state; coordinates are exact q, distinct from sandbox token mm.

    Everything here is public: SAGA dice on battle boards are visible to both players.
    """
    board = load_pack(state.config.pack_id, state.config.pack_version).battle_board
    turn: SagaTurn | None = None
    if state.turn_seat_id is not None and state.turn_step is not None:
        pending: PendingActivation | None = None
        if state.pending_activation is not None:
            unit_id, action = state.pending_activation
            charge = state.pending_charge if action == "charge" else None
            pending = {
                "unit_id": unit_id,
                "action": "charge" if charge else "manoeuvre" if action == "manoeuvre" else "move",
                "target_unit_id": charge[0] if charge else None,
                "suggested_figures": deepcopy(list(charge[1])) if charge else [],
                "reduced": state.pending_reduced,
            }
        turn = {
            "number": state.turn_number,
            "active_seat_id": state.turn_seat_id,
            "step": state.turn_step,
            "dice_to_roll": state.dice_to_roll,
            "pending_activation": pending,
            "pending_response": deepcopy(state.pending_response),
            "grants_used": [
                cast(FreeGrant, {"rule_id": rule, "source_unit_id": source})
                for source, rule in state.grants_used
            ],
        }
    deployment: SagaDeployment = {
        "method": "A",
        "stage": state.deployment_stage,
        "first_seat_id": state.first_seat_id,
        "active_seat_id": state.deployment_actor(),
        "declared_units": state.declared_units,
        "first_player_rolls": list(state.first_player_rolls),
        "first_player_coin": state.first_player_coin,
        "editable_unit_ids": list(state.editable_unit_ids),
        "zones": [],
        "terrain_final_offer": state.terrain_final_offer,
    }
    for index, seat in enumerate(state.seat_ids):
        x0, y0, x1, y1 = deployment_zone(index)
        deployment["zones"].append(
            {"seat_id": seat, "x_min_q": x0, "y_min_q": y0, "x_max_q": x1, "y_max_q": y1}
        )
    return {
        "pack_id": state.config.pack_id,
        "pack_version": state.config.pack_version,
        "points": state.config.points,
        "phase": state.phase,
        "board": {
            "coordinate_system": "q",
            "width_q": TABLE_WIDTH,
            "height_q": TABLE_DEPTH,
            "q_per_inch": INCH,
            "foot_radius_q": state.foot_radius_q,
            "mounted_radius_q": state.mounted_radius_q,
        },
        "deployment": deployment,
        "turn": turn,
        "battle_board": {
            "faces": [board.face(value) for value in range(1, 7)],
            "abilities": [
                {
                    "id": a.id,
                    "name": a.name,
                    "timings": list(a.timings),
                    "costs": [list(cost) for cost in a.costs],
                    "troop_classes": list(a.troop_classes),
                }
                for a in board.abilities
            ],
        },
        "dice": deepcopy(list(state.dice)),
        "terrain": deepcopy(list(state.terrain)),
        "terrain_catalog": [
            {
                "id": t.id,
                "name": t.name,
                "height": t.height,
                "difficulty": t.difficulty,
                "cover": t.cover,
                "max_count": t.max_count,
                "sizes": list(t.sizes),
            }
            for t in CLASH_TERRAIN
        ],
        "combat": deepcopy(state.combat),
        "losses": deepcopy(list(state.ledger)),
        "result": deepcopy(state.result),
        "last_combat": deepcopy(state.last_combat),
        "terrain_diameters": [
            {"size": size, "min_q": low, "max_q": high} for size, (low, high) in DIAMETERS.items()
        ],
        "units": deepcopy(list(state.units)),
        "pools": [
            {
                "seat_id": seat_id,
                "figures": [
                    {"profile_id": profile_id, "count": len(ids)}
                    for profile_id, ids in sorted(pool.items())
                    if ids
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
