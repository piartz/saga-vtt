"""
AUTO-GENERATED FILE - DO NOT EDIT

This file is generated from schemas/protocol.json
Run 'poetry run python tools/generate_types.py' to regenerate
"""

from typing import Any, Dict, List, Literal, NotRequired, TypedDict

PROTOCOL_VERSION = 15

ActivationType = Literal["move", "charge", "shoot", "rest"]
Phase = Literal["lobby", "running"]
TurnChoice = Literal["FIRST", "SECOND"]
UndoActionType = Literal["MOVE_TOKEN", "ACTIVATE_TOKEN"]
class Player(TypedDict):
    id: str
    label: str

class Token(TypedDict):
    id: str
    label: str
    x_mm: int
    y_mm: int
    r_mm: int
    activation_count_this_turn: int
    last_activation_type: ActivationType | None

class Unit(TypedDict):
    id: str
    label: str
    owner_player_id: str | None
    unit_type_id: str
    figure_count: int
    fatigue: int
    activation_count_this_turn: int
    token_id: str | None

class Board(TypedDict):
    width_mm: int
    height_mm: int

class RulesModule(TypedDict):
    id: str
    name: str
    version: str

class TurnState(TypedDict):
    phase: Phase
    round: int
    active_player_id: str | None

class InitiativeState(TypedDict):
    winner_player_id: str
    loser_player_id: str
    winner_roll: int
    loser_roll: int
    chooser_choice: TurnChoice | None
    first_player_id: str | None
    second_player_id: str | None

class UndoRequest(TypedDict):
    requester_player_id: str
    responder_player_id: str
    action_type: UndoActionType
    token_id: str

class UndoState(TypedDict):
    pending_request: UndoRequest | None
    undo_used_this_turn_player_ids: List[str]

class PingPayload(TypedDict):
    client_time: NotRequired[str]

TableStatus = Literal["seating", "active", "paused"]
class BundlePurchase(TypedDict):
    profile_id: str
    points: int

class BundleExchange(TypedDict):
    give: str
    take: str

class FigureCount(TypedDict):
    profile_id: str
    count: int

class SeatPool(TypedDict):
    seat_id: str
    figures: List[FigureCount]

class SagaBoard(TypedDict):
    coordinate_system: Literal["q"]
    width_q: int
    height_q: int
    q_per_inch: int
    foot_radius_q: int
    mounted_radius_q: int

class FigurePosition(TypedDict):
    x_q: int
    y_q: int

class SagaFigure(TypedDict):
    id: str
    x_q: int
    y_q: int
    radius_q: int

class SagaUnit(TypedDict):
    id: str
    seat_id: str
    profile_id: str
    loadout_id: str
    original_count: int
    fatigue: int
    activations_this_turn: int
    move_charge_shoot_this_turn: int
    figures: List[SagaFigure]

class DeploymentZone(TypedDict):
    seat_id: str
    x_min_q: int
    y_min_q: int
    x_max_q: int
    y_max_q: int

class SagaDeployment(TypedDict):
    method: Literal["A"]
    stage: Literal["first_player", "terrain", "declaration", "first_batch", "opponent", "remainder", "complete"]
    first_seat_id: str | None
    active_seat_id: str | None
    declared_units: int | None
    first_player_rolls: List[int]
    first_player_coin: int | None
    editable_unit_ids: List[str]
    zones: List[DeploymentZone]
    terrain_final_offer: bool

SagaPhase = Literal["recruitment", "deployment", "pregame", "battle", "ended"]
SagaFace = Literal["normal", "uncommon", "rare"]
class SagaBoardAbility(TypedDict):
    id: str
    name: str
    timings: List[Literal["orders", "activation", "melee", "shooting", "shooting_reaction"]]
    costs: List[List[SagaFace]]
    troop_classes: List[str]

class SagaBattleBoard(TypedDict):
    faces: List[SagaFace]
    abilities: List[SagaBoardAbility]

class SagaDie(TypedDict):
    id: str
    seat_id: str
    state: Literal["available", "inactive", "placed"]
    value: int | None
    ability_id: str | None

SagaActivationAction = Literal["move", "rest", "manoeuvre", "shoot", "charge"]
class FreeGrant(TypedDict):
    rule_id: Literal["determination", "we_obey"]
    source_unit_id: str

SagaCover = Literal["none", "light", "solid"]
class CasualtyPrevention(TypedDict):
    resilience_x: int
    resilience_max: int
    bodyguard_ids: List[str]

class SagaCombat(TypedDict):
    kind: Literal["shooting"]
    attacker_unit_id: str
    target_unit_id: str
    attacker_seat_id: str
    defender_seat_id: str
    shooter_ids: List[str]
    step: Literal["abilities", "casualties"]
    next_seat_id: str | None
    passes: int
    starting_pool: int
    attack_dice: int
    defence_bonus: int
    base_armour: int
    armour: int
    cover: SagaCover
    save_on: int
    attack_rolls: List[int]
    hits: int | None
    defence_rolls: List[int]
    cancelled: int | None
    casualties: int | None
    suggested_casualty_ids: List[str]
    prevention: CasualtyPrevention | None
    resilience_cancelled: int
    bodyguard_ids: List[str]

class SagaMeleeSide(TypedDict):
    unit_id: str
    seat_id: str
    starting_pool: int
    attack_dice: int
    defence_bonus: int
    base_armour: int
    armour: int
    exhausted: bool
    save_on: int
    attack_rolls: List[int]
    hits: int | None
    defence_rolls: List[int]
    cancelled: int | None
    casualties: int | None
    removed_ids: List[str]
    suggested_casualty_ids: List[str]
    prevention: CasualtyPrevention | None
    resilience_cancelled: int
    bodyguard_ids: List[str]

class SagaMelee(TypedDict):
    kind: Literal["melee"]
    attacker_unit_id: str
    target_unit_id: str
    attacker_seat_id: str
    defender_seat_id: str
    step: Literal["close_ranks", "abilities", "casualties"]
    next_seat_id: str | None
    passes: int
    defender_cover: Literal["none", "solid"]
    closed_ranks: bool
    attacker: SagaMeleeSide
    defender: SagaMeleeSide

class SagaMeleeSideResult(TypedDict):
    attack_rolls: List[int]
    hits: int
    defence_rolls: List[int]
    cancelled: int
    casualty_ids: List[str]
    resilience_cancelled: int
    bodyguard_ids: List[str]

class SagaMeleeResult(TypedDict):
    kind: Literal["melee"]
    attacker_unit_id: str
    target_unit_id: str
    attacker: SagaMeleeSideResult
    defender: SagaMeleeSideResult
    outcome: Literal["attacker", "defender", "draw"]
    destroyed_unit_ids: List[str]
    withdrawn_unit_id: str | None

SagaAnyCombat = SagaCombat | SagaMelee
class SagaCombatResult(TypedDict):
    kind: Literal["shooting"]
    attacker_unit_id: str
    target_unit_id: str
    attack_rolls: List[int]
    armour: int
    hits: int
    defence_rolls: List[int]
    save_on: int
    cancelled: int
    casualty_ids: List[str]
    destroyed: bool
    resilience_cancelled: int
    bodyguard_ids: List[str]

class FigureMove(TypedDict):
    id: str
    x_q: int
    y_q: int

class PendingActivation(TypedDict):
    unit_id: str
    action: Literal["move", "manoeuvre", "charge"]
    target_unit_id: str | None
    suggested_figures: List[FigureMove]
    reduced: bool

class PendingResponse(TypedDict):
    unit_id: str
    action: SagaActivationAction
    target_unit_id: str | None
    can_cancel: bool
    can_reduce: bool

class SagaTurn(TypedDict):
    number: int
    active_seat_id: str
    step: Literal["roll", "orders", "activation"]
    dice_to_roll: int
    pending_activation: PendingActivation | None
    pending_response: PendingResponse | None
    grants_used: List[FreeGrant]

SagaTerrainSize = Literal["small", "large"]
class SagaTerrainType(TypedDict):
    id: str
    name: str
    height: Literal["low", "high"]
    difficulty: Literal["open", "uneven", "dangerous"]
    cover: Literal["none", "light", "solid"]
    max_count: int
    sizes: List[SagaTerrainSize]

class SagaTerrainDiameter(TypedDict):
    size: SagaTerrainSize
    min_q: int
    max_q: int

class SagaTerrainPiece(TypedDict):
    id: str
    type_id: str
    size: SagaTerrainSize
    x_q: int
    y_q: int
    radius_q: int

class SagaLoss(TypedDict):
    seat_id: str
    profile_id: str
    figures: int
    units_destroyed: int

class SagaScore(TypedDict):
    seat_id: str
    points: int
    heroes: int
    hearthguards: int
    warriors: int
    levies: int
    destroyed_units: int

class SagaResult(TypedDict):
    reason: Literal["turn_limit", "no_saga_dice", "concession"]
    winner_seat_id: str | None
    turns_played: int
    scores: List[SagaScore]

class SagaGame(TypedDict):
    pack_id: str
    pack_version: str
    points: int
    phase: SagaPhase
    board: SagaBoard
    deployment: SagaDeployment
    turn: SagaTurn | None
    battle_board: SagaBattleBoard
    dice: List[SagaDie]
    terrain: List[SagaTerrainPiece]
    terrain_catalog: List[SagaTerrainType]
    terrain_diameters: List[SagaTerrainDiameter]
    combat: SagaCombat | SagaMelee | None
    losses: List[SagaLoss]
    result: SagaResult | None
    last_combat: SagaCombatResult | SagaMeleeResult | None
    units: List[SagaUnit]
    pools: List[SeatPool]

class SeatState(TypedDict):
    seat_id: str
    claimed: bool
    connected: bool


# Command Payloads

class PINGPayload(TypedDict):
    client_time: NotRequired[str]

class MOVE_TOKENPayload(TypedDict):
    token_id: str
    x_mm: int
    y_mm: int

class ACTIVATE_TOKENPayload(TypedDict):
    token_id: str
    activation_type: ActivationType

class START_GAMEPayload(TypedDict):
    pass

class CHOOSE_TURN_ORDERPayload(TypedDict):
    choice: TurnChoice

class END_TURNPayload(TypedDict):
    pass

class REQUEST_UNDOPayload(TypedDict):
    pass

class RESPOND_UNDO_REQUESTPayload(TypedDict):
    accept: bool

class ROLL_DICEPayload(TypedDict):
    count: int
    sides: int
    modifier: NotRequired[int]

class CLAIM_SEATPayload(TypedDict):
    seat_id: str

class RESUME_SEATPayload(TypedDict):
    resume_credential: str

class ROLL_FIRST_PLAYERPayload(TypedDict):
    pass

class DECLARE_UNIT_COUNTPayload(TypedDict):
    units: int

class REPOSITION_DEPLOYMENT_UNITPayload(TypedDict):
    unit_id: str
    figures: List[FigurePosition]

class RETURN_DEPLOYMENT_UNITPayload(TypedDict):
    unit_id: str

class FINISH_DEPLOYMENTPayload(TypedDict):
    pass

class DEPLOY_UNITPayload(TypedDict):
    loadout_id: str
    figures: List[FigurePosition]

class SUBMIT_RECRUITMENTPayload(TypedDict):
    bundles: List[BundlePurchase]
    exchange: BundleExchange | None

class PLACE_TERRAINPayload(TypedDict):
    type_id: str
    size: SagaTerrainSize
    diameter_q: int
    x_q: int
    y_q: int

class MOVE_TERRAINPayload(TypedDict):
    piece_id: str
    x_q: int
    y_q: int

class DECLINE_TERRAINPayload(TypedDict):
    pass

class CONCEDEPayload(TypedDict):
    pass

class ROLL_SAGA_DICEPayload(TypedDict):
    reclaim_die_ids: List[str]

class PLACE_SAGA_DIEPayload(TypedDict):
    die_id: str
    ability_id: str

class PLACE_SAGA_DICEPayload(TypedDict):
    placements: List[Dict[str, Any]]

class TRIGGER_ORDERS_ABILITYPayload(TypedDict):
    die_id: str

class END_ORDERSPayload(TypedDict):
    pass

class ACTIVATE_UNITPayload(TypedDict):
    unit_id: str
    action: SagaActivationAction
    die_id: str | None
    target_unit_id: NotRequired[str | None]
    grant: NotRequired[FreeGrant | None]

class TRIGGER_COMBAT_ABILITYPayload(TypedDict):
    die_id: str
    bonus: NotRequired[Literal["attack", "defence"]]

class USE_ENEMY_FATIGUEPayload(TypedDict):
    effect: NotRequired[Literal["raise_armour", "lower_armour"]]

class CLOSE_RANKSPayload(TypedDict):
    close: bool

class RESPOND_TO_ACTIVATIONPayload(TypedDict):
    response: Literal["accept", "cancel", "reduce"]

class CHARGE_UNITPayload(TypedDict):
    figures: List[FigureMove]

class PASS_COMBATPayload(TypedDict):
    pass

class REMOVE_CASUALTIESPayload(TypedDict):
    figure_ids: List[str]
    resilience: NotRequired[int]
    bodyguard_ids: NotRequired[List[str]]

class MOVE_UNITPayload(TypedDict):
    figures: List[FigureMove]
    vias: NotRequired[List[FigureMove]]

class RESYNCPayload(TypedDict):
    after_position: NotRequired[int]

CommandType = Literal["PING", "MOVE_TOKEN", "ACTIVATE_TOKEN", "START_GAME", "CHOOSE_TURN_ORDER", "END_TURN", "REQUEST_UNDO", "RESPOND_UNDO_REQUEST", "ROLL_DICE", "CLAIM_SEAT", "RESUME_SEAT", "ROLL_FIRST_PLAYER", "DECLARE_UNIT_COUNT", "REPOSITION_DEPLOYMENT_UNIT", "RETURN_DEPLOYMENT_UNIT", "FINISH_DEPLOYMENT", "DEPLOY_UNIT", "SUBMIT_RECRUITMENT", "PLACE_TERRAIN", "MOVE_TERRAIN", "DECLINE_TERRAIN", "CONCEDE", "ROLL_SAGA_DICE", "PLACE_SAGA_DIE", "PLACE_SAGA_DICE", "TRIGGER_ORDERS_ABILITY", "END_ORDERS", "ACTIVATE_UNIT", "TRIGGER_COMBAT_ABILITY", "USE_ENEMY_FATIGUE", "CLOSE_RANKS", "RESPOND_TO_ACTIVATION", "CHARGE_UNIT", "PASS_COMBAT", "REMOVE_CASUALTIES", "MOVE_UNIT", "RESYNC"]


# Event Payloads

class PONGPayload(TypedDict):
    echo: PingPayload

class HELLOPayload(TypedDict):
    game_id: str
    protocol_version: int
    board: Board
    tokens: List[Token]
    units: List[Unit]
    players: List[Player]
    rules_module: RulesModule
    self_player_id: str
    turn: TurnState
    initiative: InitiativeState | None
    undo: UndoState

class PLAYER_JOINEDPayload(TypedDict):
    player: Player

class PLAYER_LEFTPayload(TypedDict):
    player_id: str

class INITIATIVE_ROLLEDPayload(TypedDict):
    initiative: InitiativeState

class TURN_ORDER_CHOSENPayload(TypedDict):
    initiative: InitiativeState

class GAME_STARTEDPayload(TypedDict):
    turn: TurnState
    undo: UndoState

class INITIATIVE_RESETPayload(TypedDict):
    reason: Literal["player_joined", "player_left"]

class TURN_CHANGEDPayload(TypedDict):
    turn: TurnState
    tokens: List[Token]
    undo: UndoState

class TOKEN_MOVEDPayload(TypedDict):
    token: Token
    client_msg_id: str

class TOKEN_ACTIVATEDPayload(TypedDict):
    token: Token
    client_msg_id: str

class UNDO_REQUESTEDPayload(TypedDict):
    request: UndoRequest
    undo: UndoState

class UNDO_APPLIEDPayload(TypedDict):
    request: UndoRequest
    token: Token
    undo: UndoState

class UNDO_REJECTEDPayload(TypedDict):
    request: UndoRequest
    undo: UndoState

class UNDO_CANCELLEDPayload(TypedDict):
    reason: Literal["player_left"]
    undo: UndoState

class DICE_ROLLEDPayload(TypedDict):
    count: int
    sides: int
    modifier: int
    rolls: List[int]
    total: int
    notation: str
    client_msg_id: str

class ERRORPayload(TypedDict):
    message: str
    code: str
    client_msg_id: NotRequired[str]

class TABLE_SNAPSHOTPayload(TypedDict):
    state_version: int
    position: int
    status: TableStatus
    seats: List[SeatState]
    self_seat_id: str | None
    game: SagaGame | None

class SEAT_CLAIMEDPayload(TypedDict):
    seat_id: str

class SEAT_CREDENTIALPayload(TypedDict):
    seat_id: str
    resume_credential: str

class SEAT_RESUMEDPayload(TypedDict):
    seat_id: str

class SEAT_PRESENCEPayload(TypedDict):
    seat_id: str
    connected: bool

class GAME_PAUSEDPayload(TypedDict):
    absent_seat_ids: List[str]

class GAME_RESUMEDPayload(TypedDict):
    pass

class COMMAND_RECEIPTPayload(TypedDict):
    client_msg_id: str
    state_version: int
    positions: List[int]
    duplicate: bool

class RECRUITMENT_SUBMITTEDPayload(TypedDict):
    seat_id: str
    bundles: List[BundlePurchase]
    exchange: BundleExchange | None
    figures: List[FigureCount]

class RANDOM_DRAWNPayload(TypedDict):
    purpose: str
    sides: int
    values: List[int]

class FIRST_PLAYER_DETERMINEDPayload(TypedDict):
    first_seat_id: str
    rolls: List[int]
    coin: int | None

class UNIT_COUNT_DECLAREDPayload(TypedDict):
    seat_id: str
    units: int

class UNIT_REPOSITIONEDPayload(TypedDict):
    unit: SagaUnit

class UNIT_RETURNEDPayload(TypedDict):
    unit_id: str

class DEPLOYMENT_FINISHEDPayload(TypedDict):
    seat_id: str
    unit_ids: List[str]

class UNIT_PLACEDPayload(TypedDict):
    unit: SagaUnit

class DEPLOYMENT_STAGE_CHANGEDPayload(TypedDict):
    stage: Literal["first_player", "terrain", "declaration", "first_batch", "opponent", "remainder", "complete"]

class PHASE_CHANGEDPayload(TypedDict):
    phase: SagaPhase

class TERRAIN_PLACEDPayload(TypedDict):
    seat_id: str
    piece: SagaTerrainPiece

class TERRAIN_MOVEDPayload(TypedDict):
    seat_id: str
    piece_id: str
    x_q: int
    y_q: int

class TERRAIN_DECLINEDPayload(TypedDict):
    seat_id: str

class SHOOTING_STARTEDPayload(TypedDict):
    combat: SagaAnyCombat

class COMBAT_ABILITY_TRIGGEREDPayload(TypedDict):
    seat_id: str
    die_id: str
    ability_id: str
    dice: int
    combat: SagaAnyCombat

class COMBAT_FATIGUE_USEDPayload(TypedDict):
    seat_id: str
    unit_id: str
    combat: SagaAnyCombat

class COMBAT_PASSEDPayload(TypedDict):
    seat_id: str
    combat: SagaAnyCombat

class ATTACK_ROLLEDPayload(TypedDict):
    values: List[int]
    hits: int
    combat: SagaAnyCombat

class DEFENCE_ROLLEDPayload(TypedDict):
    values: List[int]
    cancelled: int
    combat: SagaAnyCombat

class CASUALTIES_REMOVEDPayload(TypedDict):
    unit_id: str
    figure_ids: List[str]
    cause: Literal["shooting", "melee", "bodyguards"]

class UNIT_DESTROYEDPayload(TypedDict):
    unit_id: str
    seat_id: str

class COMBAT_ENDEDPayload(TypedDict):
    result: SagaCombatResult | SagaMeleeResult

class CHARGE_DECLAREDPayload(TypedDict):
    unit_id: str
    target_unit_id: str
    suggested_figures: List[FigureMove]
    allowance_q: int

class UNIT_CHARGEDPayload(TypedDict):
    unit_id: str
    target_unit_id: str
    figures: List[FigureMove]

class MELEE_STARTEDPayload(TypedDict):
    combat: SagaAnyCombat

class RANKS_DECIDEDPayload(TypedDict):
    seat_id: str
    close: bool
    combat: SagaAnyCombat

class MELEE_ROLLEDPayload(TypedDict):
    side: Literal["attacker", "defender"]
    kind: Literal["attack", "defence"]
    values: List[int]
    combat: SagaAnyCombat

class CASUALTIES_REQUIREDPayload(TypedDict):
    seat_id: str
    unit_id: str
    count: int
    combat: SagaAnyCombat

class UNIT_WITHDREWPayload(TypedDict):
    unit_id: str
    figures: List[FigureMove]

class GAME_ENDEDPayload(TypedDict):
    result: SagaResult

class ACTIVATION_RESPONSE_OFFEREDPayload(TypedDict):
    response: PendingResponse

class ACTIVATION_ACCEPTEDPayload(TypedDict):
    unit_id: str

class ACTIVATION_REDUCEDPayload(TypedDict):
    unit_id: str

class ACTIVATION_CANCELLEDPayload(TypedDict):
    unit_id: str
    action: SagaActivationAction
    reason: Literal["fatigue", "out_of_reach"]

class TURN_STARTEDPayload(TypedDict):
    turn: int
    seat_id: str
    dice_to_roll: int

class TURN_STEP_CHANGEDPayload(TypedDict):
    step: Literal["roll", "orders", "activation"]

class SAGA_DICE_RECLAIMEDPayload(TypedDict):
    seat_id: str
    die_ids: List[str]

class SAGA_DICE_ROLLEDPayload(TypedDict):
    seat_id: str
    source: Literal["pregame", "orders", "activation_pool"]
    dice: List[Dict[str, Any]]

class SAGA_DIE_PLACEDPayload(TypedDict):
    seat_id: str
    die_id: str
    ability_id: str

class ORDERS_ABILITY_TRIGGEREDPayload(TypedDict):
    seat_id: str
    die_id: str
    ability_id: str

class ORDERS_ENDEDPayload(TypedDict):
    seat_id: str
    returned_die_ids: List[str]

class UNIT_ACTIVATEDPayload(TypedDict):
    seat_id: str
    unit_id: str
    action: SagaActivationAction
    die_id: str | None
    ability_id: str | None
    grant: FreeGrant | None

class UNIT_MOVEDPayload(TypedDict):
    unit_id: str
    figures: List[FigureMove]
    vias: List[FigureMove]

class FATIGUE_CHANGEDPayload(TypedDict):
    unit_id: str
    fatigue: int
    reason: Literal["rest", "repeated_activation", "dangerous_terrain", "horse_terrain", "used_by_enemy", "unit_destroyed", "melee", "resilience"]

class ACTIVATION_RESOLVEDPayload(TypedDict):
    unit_id: str
    action: SagaActivationAction

EventType = Literal["PONG", "HELLO", "PLAYER_JOINED", "PLAYER_LEFT", "INITIATIVE_ROLLED", "TURN_ORDER_CHOSEN", "GAME_STARTED", "INITIATIVE_RESET", "TURN_CHANGED", "TOKEN_MOVED", "TOKEN_ACTIVATED", "UNDO_REQUESTED", "UNDO_APPLIED", "UNDO_REJECTED", "UNDO_CANCELLED", "DICE_ROLLED", "ERROR", "TABLE_SNAPSHOT", "SEAT_CLAIMED", "SEAT_CREDENTIAL", "SEAT_RESUMED", "SEAT_PRESENCE", "GAME_PAUSED", "GAME_RESUMED", "COMMAND_RECEIPT", "RECRUITMENT_SUBMITTED", "RANDOM_DRAWN", "FIRST_PLAYER_DETERMINED", "UNIT_COUNT_DECLARED", "UNIT_REPOSITIONED", "UNIT_RETURNED", "DEPLOYMENT_FINISHED", "UNIT_PLACED", "DEPLOYMENT_STAGE_CHANGED", "PHASE_CHANGED", "TERRAIN_PLACED", "TERRAIN_MOVED", "TERRAIN_DECLINED", "SHOOTING_STARTED", "COMBAT_ABILITY_TRIGGERED", "COMBAT_FATIGUE_USED", "COMBAT_PASSED", "ATTACK_ROLLED", "DEFENCE_ROLLED", "CASUALTIES_REMOVED", "UNIT_DESTROYED", "COMBAT_ENDED", "CHARGE_DECLARED", "UNIT_CHARGED", "MELEE_STARTED", "RANKS_DECIDED", "MELEE_ROLLED", "CASUALTIES_REQUIRED", "UNIT_WITHDREW", "GAME_ENDED", "ACTIVATION_RESPONSE_OFFERED", "ACTIVATION_ACCEPTED", "ACTIVATION_REDUCED", "ACTIVATION_CANCELLED", "TURN_STARTED", "TURN_STEP_CHANGED", "SAGA_DICE_RECLAIMED", "SAGA_DICE_ROLLED", "SAGA_DIE_PLACED", "ORDERS_ABILITY_TRIGGERED", "ORDERS_ENDED", "UNIT_ACTIVATED", "UNIT_MOVED", "FATIGUE_CHANGED", "ACTIVATION_RESOLVED"]


# The protocol schema itself, for runtime validation.
PROTOCOL_SCHEMA: Dict[str, Any] = {
    "$schema": "http://json-schema.org/draft-07/schema#",
    "$id": "https://saga-vtt.dev/schemas/protocol.json",
    "title": "Saga VTT Protocol Schema",
    "description": "Single source of truth for all WebSocket commands and events",
    "protocol_version": 15,
    "definitions": {
        "ActivationType": {
            "type": "string",
            "enum": [
                "move",
                "charge",
                "shoot",
                "rest"
            ]
        },
        "Phase": {
            "type": "string",
            "enum": [
                "lobby",
                "running"
            ]
        },
        "TurnChoice": {
            "type": "string",
            "enum": [
                "FIRST",
                "SECOND"
            ]
        },
        "UndoActionType": {
            "type": "string",
            "enum": [
                "MOVE_TOKEN",
                "ACTIVATE_TOKEN"
            ]
        },
        "Player": {
            "type": "object",
            "required": [
                "id",
                "label"
            ],
            "properties": {
                "id": {
                    "type": "string"
                },
                "label": {
                    "type": "string"
                }
            },
            "additionalProperties": False
        },
        "Token": {
            "type": "object",
            "required": [
                "id",
                "label",
                "x_mm",
                "y_mm",
                "r_mm",
                "activation_count_this_turn",
                "last_activation_type"
            ],
            "properties": {
                "id": {
                    "type": "string"
                },
                "label": {
                    "type": "string"
                },
                "x_mm": {
                    "type": "integer"
                },
                "y_mm": {
                    "type": "integer"
                },
                "r_mm": {
                    "type": "integer"
                },
                "activation_count_this_turn": {
                    "type": "integer"
                },
                "last_activation_type": {
                    "oneOf": [
                        {
                            "$ref": "#/definitions/ActivationType"
                        },
                        {
                            "type": "null"
                        }
                    ]
                }
            },
            "additionalProperties": False
        },
        "Unit": {
            "type": "object",
            "required": [
                "id",
                "label",
                "owner_player_id",
                "unit_type_id",
                "figure_count",
                "fatigue",
                "activation_count_this_turn",
                "token_id"
            ],
            "properties": {
                "id": {
                    "type": "string"
                },
                "label": {
                    "type": "string"
                },
                "owner_player_id": {
                    "oneOf": [
                        {
                            "type": "string"
                        },
                        {
                            "type": "null"
                        }
                    ]
                },
                "unit_type_id": {
                    "type": "string"
                },
                "figure_count": {
                    "type": "integer"
                },
                "fatigue": {
                    "type": "integer"
                },
                "activation_count_this_turn": {
                    "type": "integer"
                },
                "token_id": {
                    "oneOf": [
                        {
                            "type": "string"
                        },
                        {
                            "type": "null"
                        }
                    ]
                }
            },
            "additionalProperties": False
        },
        "Board": {
            "type": "object",
            "required": [
                "width_mm",
                "height_mm"
            ],
            "properties": {
                "width_mm": {
                    "type": "integer"
                },
                "height_mm": {
                    "type": "integer"
                }
            },
            "additionalProperties": False
        },
        "RulesModule": {
            "type": "object",
            "required": [
                "id",
                "name",
                "version"
            ],
            "properties": {
                "id": {
                    "type": "string"
                },
                "name": {
                    "type": "string"
                },
                "version": {
                    "type": "string"
                }
            },
            "additionalProperties": False
        },
        "TurnState": {
            "type": "object",
            "required": [
                "phase",
                "round",
                "active_player_id"
            ],
            "properties": {
                "phase": {
                    "$ref": "#/definitions/Phase"
                },
                "round": {
                    "type": "integer"
                },
                "active_player_id": {
                    "oneOf": [
                        {
                            "type": "string"
                        },
                        {
                            "type": "null"
                        }
                    ]
                }
            },
            "additionalProperties": False
        },
        "InitiativeState": {
            "type": "object",
            "required": [
                "winner_player_id",
                "loser_player_id",
                "winner_roll",
                "loser_roll",
                "chooser_choice",
                "first_player_id",
                "second_player_id"
            ],
            "properties": {
                "winner_player_id": {
                    "type": "string"
                },
                "loser_player_id": {
                    "type": "string"
                },
                "winner_roll": {
                    "type": "integer"
                },
                "loser_roll": {
                    "type": "integer"
                },
                "chooser_choice": {
                    "oneOf": [
                        {
                            "$ref": "#/definitions/TurnChoice"
                        },
                        {
                            "type": "null"
                        }
                    ]
                },
                "first_player_id": {
                    "oneOf": [
                        {
                            "type": "string"
                        },
                        {
                            "type": "null"
                        }
                    ]
                },
                "second_player_id": {
                    "oneOf": [
                        {
                            "type": "string"
                        },
                        {
                            "type": "null"
                        }
                    ]
                }
            },
            "additionalProperties": False
        },
        "UndoRequest": {
            "type": "object",
            "required": [
                "requester_player_id",
                "responder_player_id",
                "action_type",
                "token_id"
            ],
            "properties": {
                "requester_player_id": {
                    "type": "string"
                },
                "responder_player_id": {
                    "type": "string"
                },
                "action_type": {
                    "$ref": "#/definitions/UndoActionType"
                },
                "token_id": {
                    "type": "string"
                }
            },
            "additionalProperties": False
        },
        "UndoState": {
            "type": "object",
            "required": [
                "pending_request",
                "undo_used_this_turn_player_ids"
            ],
            "properties": {
                "pending_request": {
                    "oneOf": [
                        {
                            "$ref": "#/definitions/UndoRequest"
                        },
                        {
                            "type": "null"
                        }
                    ]
                },
                "undo_used_this_turn_player_ids": {
                    "type": "array",
                    "items": {
                        "type": "string"
                    }
                }
            },
            "additionalProperties": False
        },
        "PingPayload": {
            "type": "object",
            "properties": {
                "client_time": {
                    "type": "string"
                }
            },
            "additionalProperties": False
        },
        "TableStatus": {
            "type": "string",
            "enum": [
                "seating",
                "active",
                "paused"
            ]
        },
        "BundlePurchase": {
            "type": "object",
            "required": [
                "profile_id",
                "points"
            ],
            "properties": {
                "profile_id": {
                    "type": "string"
                },
                "points": {
                    "type": "integer",
                    "minimum": 1,
                    "maximum": 8
                }
            },
            "additionalProperties": False
        },
        "BundleExchange": {
            "type": "object",
            "required": [
                "give",
                "take"
            ],
            "properties": {
                "give": {
                    "type": "string"
                },
                "take": {
                    "type": "string"
                }
            },
            "additionalProperties": False
        },
        "FigureCount": {
            "type": "object",
            "required": [
                "profile_id",
                "count"
            ],
            "properties": {
                "profile_id": {
                    "type": "string"
                },
                "count": {
                    "type": "integer",
                    "minimum": 1
                }
            },
            "additionalProperties": False
        },
        "SeatPool": {
            "type": "object",
            "required": [
                "seat_id",
                "figures"
            ],
            "properties": {
                "seat_id": {
                    "type": "string"
                },
                "figures": {
                    "type": "array",
                    "items": {
                        "$ref": "#/definitions/FigureCount"
                    }
                }
            },
            "additionalProperties": False
        },
        "SagaBoard": {
            "type": "object",
            "required": [
                "coordinate_system",
                "width_q",
                "height_q",
                "q_per_inch",
                "foot_radius_q",
                "mounted_radius_q"
            ],
            "properties": {
                "coordinate_system": {
                    "type": "string",
                    "enum": [
                        "q"
                    ]
                },
                "width_q": {
                    "type": "integer",
                    "minimum": 1
                },
                "height_q": {
                    "type": "integer",
                    "minimum": 1
                },
                "q_per_inch": {
                    "type": "integer",
                    "minimum": 1
                },
                "foot_radius_q": {
                    "type": "integer",
                    "minimum": 1
                },
                "mounted_radius_q": {
                    "type": "integer",
                    "minimum": 1
                }
            },
            "additionalProperties": False
        },
        "FigurePosition": {
            "type": "object",
            "required": [
                "x_q",
                "y_q"
            ],
            "properties": {
                "x_q": {
                    "type": "integer",
                    "minimum": 0,
                    "maximum": 12192
                },
                "y_q": {
                    "type": "integer",
                    "minimum": 0,
                    "maximum": 9144
                }
            },
            "additionalProperties": False
        },
        "SagaFigure": {
            "type": "object",
            "required": [
                "id",
                "x_q",
                "y_q",
                "radius_q"
            ],
            "properties": {
                "id": {
                    "type": "string"
                },
                "x_q": {
                    "type": "integer",
                    "minimum": 0
                },
                "y_q": {
                    "type": "integer",
                    "minimum": 0
                },
                "radius_q": {
                    "type": "integer",
                    "minimum": 1
                }
            },
            "additionalProperties": False
        },
        "SagaUnit": {
            "type": "object",
            "required": [
                "id",
                "seat_id",
                "profile_id",
                "loadout_id",
                "original_count",
                "fatigue",
                "activations_this_turn",
                "move_charge_shoot_this_turn",
                "figures"
            ],
            "properties": {
                "id": {
                    "type": "string"
                },
                "seat_id": {
                    "type": "string"
                },
                "profile_id": {
                    "type": "string"
                },
                "loadout_id": {
                    "type": "string"
                },
                "original_count": {
                    "type": "integer",
                    "minimum": 1,
                    "maximum": 12
                },
                "fatigue": {
                    "type": "integer",
                    "minimum": 0,
                    "maximum": 3
                },
                "activations_this_turn": {
                    "type": "integer",
                    "minimum": 0
                },
                "move_charge_shoot_this_turn": {
                    "type": "integer",
                    "minimum": 0
                },
                "figures": {
                    "type": "array",
                    "items": {
                        "$ref": "#/definitions/SagaFigure"
                    }
                }
            },
            "additionalProperties": False
        },
        "DeploymentZone": {
            "type": "object",
            "required": [
                "seat_id",
                "x_min_q",
                "y_min_q",
                "x_max_q",
                "y_max_q"
            ],
            "properties": {
                "seat_id": {
                    "type": "string"
                },
                "x_min_q": {
                    "type": "integer",
                    "minimum": 0
                },
                "y_min_q": {
                    "type": "integer",
                    "minimum": 0
                },
                "x_max_q": {
                    "type": "integer",
                    "minimum": 0
                },
                "y_max_q": {
                    "type": "integer",
                    "minimum": 0
                }
            },
            "additionalProperties": False
        },
        "SagaDeployment": {
            "type": "object",
            "required": [
                "method",
                "stage",
                "first_seat_id",
                "active_seat_id",
                "declared_units",
                "first_player_rolls",
                "first_player_coin",
                "editable_unit_ids",
                "zones",
                "terrain_final_offer"
            ],
            "properties": {
                "method": {
                    "type": "string",
                    "enum": [
                        "A"
                    ]
                },
                "stage": {
                    "type": "string",
                    "enum": [
                        "first_player",
                        "terrain",
                        "declaration",
                        "first_batch",
                        "opponent",
                        "remainder",
                        "complete"
                    ]
                },
                "first_seat_id": {
                    "oneOf": [
                        {
                            "type": "string"
                        },
                        {
                            "type": "null"
                        }
                    ]
                },
                "active_seat_id": {
                    "oneOf": [
                        {
                            "type": "string"
                        },
                        {
                            "type": "null"
                        }
                    ]
                },
                "declared_units": {
                    "oneOf": [
                        {
                            "type": "integer",
                            "minimum": 1
                        },
                        {
                            "type": "null"
                        }
                    ]
                },
                "first_player_rolls": {
                    "type": "array",
                    "items": {
                        "type": "integer",
                        "minimum": 1,
                        "maximum": 6
                    },
                    "maxItems": 2
                },
                "first_player_coin": {
                    "oneOf": [
                        {
                            "type": "integer",
                            "minimum": 1,
                            "maximum": 2
                        },
                        {
                            "type": "null"
                        }
                    ]
                },
                "editable_unit_ids": {
                    "type": "array",
                    "items": {
                        "type": "string"
                    }
                },
                "zones": {
                    "type": "array",
                    "items": {
                        "$ref": "#/definitions/DeploymentZone"
                    }
                },
                "terrain_final_offer": {
                    "type": "boolean"
                }
            },
            "additionalProperties": False
        },
        "SagaPhase": {
            "type": "string",
            "enum": [
                "recruitment",
                "deployment",
                "pregame",
                "battle",
                "ended"
            ]
        },
        "SagaFace": {
            "type": "string",
            "enum": [
                "normal",
                "uncommon",
                "rare"
            ]
        },
        "SagaBoardAbility": {
            "type": "object",
            "required": [
                "id",
                "name",
                "timings",
                "costs",
                "troop_classes"
            ],
            "properties": {
                "id": {
                    "type": "string"
                },
                "name": {
                    "type": "string"
                },
                "timings": {
                    "type": "array",
                    "items": {
                        "type": "string",
                        "enum": [
                            "orders",
                            "activation",
                            "melee",
                            "shooting",
                            "shooting_reaction"
                        ]
                    }
                },
                "costs": {
                    "type": "array",
                    "items": {
                        "type": "array",
                        "items": {
                            "$ref": "#/definitions/SagaFace"
                        }
                    }
                },
                "troop_classes": {
                    "type": "array",
                    "items": {
                        "type": "string"
                    }
                }
            },
            "additionalProperties": False
        },
        "SagaBattleBoard": {
            "type": "object",
            "required": [
                "faces",
                "abilities"
            ],
            "properties": {
                "faces": {
                    "type": "array",
                    "items": {
                        "$ref": "#/definitions/SagaFace"
                    },
                    "minItems": 6,
                    "maxItems": 6
                },
                "abilities": {
                    "type": "array",
                    "items": {
                        "$ref": "#/definitions/SagaBoardAbility"
                    }
                }
            },
            "additionalProperties": False
        },
        "SagaDie": {
            "type": "object",
            "required": [
                "id",
                "seat_id",
                "state",
                "value",
                "ability_id"
            ],
            "properties": {
                "id": {
                    "type": "string"
                },
                "seat_id": {
                    "type": "string"
                },
                "state": {
                    "type": "string",
                    "enum": [
                        "available",
                        "inactive",
                        "placed"
                    ]
                },
                "value": {
                    "oneOf": [
                        {
                            "type": "integer",
                            "minimum": 1,
                            "maximum": 6
                        },
                        {
                            "type": "null"
                        }
                    ]
                },
                "ability_id": {
                    "oneOf": [
                        {
                            "type": "string"
                        },
                        {
                            "type": "null"
                        }
                    ]
                }
            },
            "additionalProperties": False
        },
        "SagaActivationAction": {
            "type": "string",
            "enum": [
                "move",
                "rest",
                "manoeuvre",
                "shoot",
                "charge"
            ]
        },
        "FreeGrant": {
            "type": "object",
            "description": "A free activation from a special rule (P11.1): Determination activates the unit that has it; We Obey activates another friendly unit within S.",
            "required": [
                "rule_id",
                "source_unit_id"
            ],
            "properties": {
                "rule_id": {
                    "type": "string",
                    "enum": [
                        "determination",
                        "we_obey"
                    ]
                },
                "source_unit_id": {
                    "type": "string"
                }
            },
            "additionalProperties": False
        },
        "SagaCover": {
            "type": "string",
            "enum": [
                "none",
                "light",
                "solid"
            ]
        },
        "CasualtyPrevention": {
            "type": "object",
            "description": "Special rules the unit choosing casualties may use first (P11.2): Resilience exchanges (one fatigue each, cancelling up to resilience_x casualties) and friendly Hearthguard figures within S that Bodyguards may remove instead.",
            "required": [
                "resilience_x",
                "resilience_max",
                "bodyguard_ids"
            ],
            "properties": {
                "resilience_x": {
                    "type": "integer",
                    "minimum": 0
                },
                "resilience_max": {
                    "type": "integer",
                    "minimum": 0,
                    "maximum": 3
                },
                "bodyguard_ids": {
                    "type": "array",
                    "items": {
                        "type": "string"
                    }
                }
            },
            "additionalProperties": False
        },
        "SagaCombat": {
            "type": "object",
            "required": [
                "kind",
                "attacker_unit_id",
                "target_unit_id",
                "attacker_seat_id",
                "defender_seat_id",
                "shooter_ids",
                "step",
                "next_seat_id",
                "passes",
                "starting_pool",
                "attack_dice",
                "defence_bonus",
                "base_armour",
                "armour",
                "cover",
                "save_on",
                "attack_rolls",
                "hits",
                "defence_rolls",
                "cancelled",
                "casualties",
                "suggested_casualty_ids",
                "prevention",
                "resilience_cancelled",
                "bodyguard_ids"
            ],
            "properties": {
                "kind": {
                    "type": "string",
                    "enum": [
                        "shooting"
                    ]
                },
                "attacker_unit_id": {
                    "type": "string"
                },
                "target_unit_id": {
                    "type": "string"
                },
                "attacker_seat_id": {
                    "type": "string"
                },
                "defender_seat_id": {
                    "type": "string"
                },
                "shooter_ids": {
                    "type": "array",
                    "items": {
                        "type": "string"
                    }
                },
                "step": {
                    "type": "string",
                    "enum": [
                        "abilities",
                        "casualties"
                    ]
                },
                "next_seat_id": {
                    "oneOf": [
                        {
                            "type": "string"
                        },
                        {
                            "type": "null"
                        }
                    ]
                },
                "passes": {
                    "type": "integer",
                    "minimum": 0
                },
                "starting_pool": {
                    "type": "integer",
                    "minimum": 0,
                    "maximum": 8
                },
                "attack_dice": {
                    "type": "integer",
                    "minimum": 0
                },
                "defence_bonus": {
                    "type": "integer",
                    "minimum": 0
                },
                "base_armour": {
                    "type": "integer",
                    "minimum": 1
                },
                "armour": {
                    "type": "integer",
                    "minimum": 2,
                    "maximum": 6
                },
                "cover": {
                    "$ref": "#/definitions/SagaCover"
                },
                "save_on": {
                    "type": "integer",
                    "minimum": 2,
                    "maximum": 6
                },
                "attack_rolls": {
                    "type": "array",
                    "items": {
                        "type": "integer",
                        "minimum": 1,
                        "maximum": 6
                    }
                },
                "hits": {
                    "oneOf": [
                        {
                            "type": "integer",
                            "minimum": 0
                        },
                        {
                            "type": "null"
                        }
                    ]
                },
                "defence_rolls": {
                    "type": "array",
                    "items": {
                        "type": "integer",
                        "minimum": 1,
                        "maximum": 6
                    }
                },
                "cancelled": {
                    "oneOf": [
                        {
                            "type": "integer",
                            "minimum": 0
                        },
                        {
                            "type": "null"
                        }
                    ]
                },
                "casualties": {
                    "oneOf": [
                        {
                            "type": "integer",
                            "minimum": 0
                        },
                        {
                            "type": "null"
                        }
                    ]
                },
                "suggested_casualty_ids": {
                    "type": "array",
                    "items": {
                        "type": "string"
                    }
                },
                "prevention": {
                    "oneOf": [
                        {
                            "$ref": "#/definitions/CasualtyPrevention"
                        },
                        {
                            "type": "null"
                        }
                    ]
                },
                "resilience_cancelled": {
                    "type": "integer",
                    "minimum": 0
                },
                "bodyguard_ids": {
                    "type": "array",
                    "items": {
                        "type": "string"
                    }
                }
            },
            "additionalProperties": False
        },
        "SagaMeleeSide": {
            "type": "object",
            "required": [
                "unit_id",
                "seat_id",
                "starting_pool",
                "attack_dice",
                "defence_bonus",
                "base_armour",
                "armour",
                "exhausted",
                "save_on",
                "attack_rolls",
                "hits",
                "defence_rolls",
                "cancelled",
                "casualties",
                "removed_ids",
                "suggested_casualty_ids",
                "prevention",
                "resilience_cancelled",
                "bodyguard_ids"
            ],
            "properties": {
                "unit_id": {
                    "type": "string"
                },
                "seat_id": {
                    "type": "string"
                },
                "starting_pool": {
                    "type": "integer",
                    "minimum": 0,
                    "maximum": 16
                },
                "attack_dice": {
                    "type": "integer",
                    "minimum": 0
                },
                "defence_bonus": {
                    "type": "integer",
                    "minimum": 0
                },
                "base_armour": {
                    "type": "integer",
                    "minimum": 1
                },
                "armour": {
                    "type": "integer",
                    "minimum": 2,
                    "maximum": 6
                },
                "exhausted": {
                    "type": "boolean"
                },
                "save_on": {
                    "type": "integer",
                    "minimum": 2,
                    "maximum": 6
                },
                "attack_rolls": {
                    "type": "array",
                    "items": {
                        "type": "integer",
                        "minimum": 1,
                        "maximum": 6
                    }
                },
                "hits": {
                    "oneOf": [
                        {
                            "type": "integer",
                            "minimum": 0
                        },
                        {
                            "type": "null"
                        }
                    ]
                },
                "defence_rolls": {
                    "type": "array",
                    "items": {
                        "type": "integer",
                        "minimum": 1,
                        "maximum": 6
                    }
                },
                "cancelled": {
                    "oneOf": [
                        {
                            "type": "integer",
                            "minimum": 0
                        },
                        {
                            "type": "null"
                        }
                    ]
                },
                "casualties": {
                    "oneOf": [
                        {
                            "type": "integer",
                            "minimum": 0
                        },
                        {
                            "type": "null"
                        }
                    ]
                },
                "removed_ids": {
                    "type": "array",
                    "items": {
                        "type": "string"
                    }
                },
                "suggested_casualty_ids": {
                    "type": "array",
                    "items": {
                        "type": "string"
                    }
                },
                "prevention": {
                    "oneOf": [
                        {
                            "$ref": "#/definitions/CasualtyPrevention"
                        },
                        {
                            "type": "null"
                        }
                    ]
                },
                "resilience_cancelled": {
                    "type": "integer",
                    "minimum": 0
                },
                "bodyguard_ids": {
                    "type": "array",
                    "items": {
                        "type": "string"
                    }
                }
            },
            "additionalProperties": False
        },
        "SagaMelee": {
            "type": "object",
            "required": [
                "kind",
                "attacker_unit_id",
                "target_unit_id",
                "attacker_seat_id",
                "defender_seat_id",
                "step",
                "next_seat_id",
                "passes",
                "defender_cover",
                "closed_ranks",
                "attacker",
                "defender"
            ],
            "properties": {
                "kind": {
                    "type": "string",
                    "enum": [
                        "melee"
                    ]
                },
                "attacker_unit_id": {
                    "type": "string"
                },
                "target_unit_id": {
                    "type": "string"
                },
                "attacker_seat_id": {
                    "type": "string"
                },
                "defender_seat_id": {
                    "type": "string"
                },
                "step": {
                    "type": "string",
                    "enum": [
                        "close_ranks",
                        "abilities",
                        "casualties"
                    ]
                },
                "next_seat_id": {
                    "oneOf": [
                        {
                            "type": "string"
                        },
                        {
                            "type": "null"
                        }
                    ]
                },
                "passes": {
                    "type": "integer",
                    "minimum": 0
                },
                "defender_cover": {
                    "type": "string",
                    "enum": [
                        "none",
                        "solid"
                    ]
                },
                "closed_ranks": {
                    "type": "boolean"
                },
                "attacker": {
                    "$ref": "#/definitions/SagaMeleeSide"
                },
                "defender": {
                    "$ref": "#/definitions/SagaMeleeSide"
                }
            },
            "additionalProperties": False
        },
        "SagaMeleeSideResult": {
            "type": "object",
            "required": [
                "attack_rolls",
                "hits",
                "defence_rolls",
                "cancelled",
                "casualty_ids",
                "resilience_cancelled",
                "bodyguard_ids"
            ],
            "properties": {
                "attack_rolls": {
                    "type": "array",
                    "items": {
                        "type": "integer",
                        "minimum": 1,
                        "maximum": 6
                    }
                },
                "hits": {
                    "type": "integer",
                    "minimum": 0
                },
                "defence_rolls": {
                    "type": "array",
                    "items": {
                        "type": "integer",
                        "minimum": 1,
                        "maximum": 6
                    }
                },
                "cancelled": {
                    "type": "integer",
                    "minimum": 0
                },
                "casualty_ids": {
                    "type": "array",
                    "items": {
                        "type": "string"
                    }
                },
                "resilience_cancelled": {
                    "type": "integer",
                    "minimum": 0
                },
                "bodyguard_ids": {
                    "type": "array",
                    "items": {
                        "type": "string"
                    }
                }
            },
            "additionalProperties": False
        },
        "SagaMeleeResult": {
            "type": "object",
            "required": [
                "kind",
                "attacker_unit_id",
                "target_unit_id",
                "attacker",
                "defender",
                "outcome",
                "destroyed_unit_ids",
                "withdrawn_unit_id"
            ],
            "properties": {
                "kind": {
                    "type": "string",
                    "enum": [
                        "melee"
                    ]
                },
                "attacker_unit_id": {
                    "type": "string"
                },
                "target_unit_id": {
                    "type": "string"
                },
                "attacker": {
                    "$ref": "#/definitions/SagaMeleeSideResult"
                },
                "defender": {
                    "$ref": "#/definitions/SagaMeleeSideResult"
                },
                "outcome": {
                    "type": "string",
                    "enum": [
                        "attacker",
                        "defender",
                        "draw"
                    ]
                },
                "destroyed_unit_ids": {
                    "type": "array",
                    "items": {
                        "type": "string"
                    }
                },
                "withdrawn_unit_id": {
                    "oneOf": [
                        {
                            "type": "string"
                        },
                        {
                            "type": "null"
                        }
                    ]
                }
            },
            "additionalProperties": False
        },
        "SagaAnyCombat": {
            "oneOf": [
                {
                    "$ref": "#/definitions/SagaCombat"
                },
                {
                    "$ref": "#/definitions/SagaMelee"
                }
            ]
        },
        "SagaCombatResult": {
            "type": "object",
            "required": [
                "kind",
                "attacker_unit_id",
                "target_unit_id",
                "attack_rolls",
                "armour",
                "hits",
                "defence_rolls",
                "save_on",
                "cancelled",
                "casualty_ids",
                "destroyed",
                "resilience_cancelled",
                "bodyguard_ids"
            ],
            "properties": {
                "kind": {
                    "type": "string",
                    "enum": [
                        "shooting"
                    ]
                },
                "attacker_unit_id": {
                    "type": "string"
                },
                "target_unit_id": {
                    "type": "string"
                },
                "attack_rolls": {
                    "type": "array",
                    "items": {
                        "type": "integer",
                        "minimum": 1,
                        "maximum": 6
                    }
                },
                "armour": {
                    "type": "integer",
                    "minimum": 2,
                    "maximum": 6
                },
                "hits": {
                    "type": "integer",
                    "minimum": 0
                },
                "defence_rolls": {
                    "type": "array",
                    "items": {
                        "type": "integer",
                        "minimum": 1,
                        "maximum": 6
                    }
                },
                "save_on": {
                    "type": "integer",
                    "minimum": 2,
                    "maximum": 6
                },
                "cancelled": {
                    "type": "integer",
                    "minimum": 0
                },
                "casualty_ids": {
                    "type": "array",
                    "items": {
                        "type": "string"
                    }
                },
                "destroyed": {
                    "type": "boolean"
                },
                "resilience_cancelled": {
                    "type": "integer",
                    "minimum": 0
                },
                "bodyguard_ids": {
                    "type": "array",
                    "items": {
                        "type": "string"
                    }
                }
            },
            "additionalProperties": False
        },
        "FigureMove": {
            "type": "object",
            "required": [
                "id",
                "x_q",
                "y_q"
            ],
            "properties": {
                "id": {
                    "type": "string"
                },
                "x_q": {
                    "type": "integer",
                    "minimum": 0,
                    "maximum": 12192
                },
                "y_q": {
                    "type": "integer",
                    "minimum": 0,
                    "maximum": 9144
                }
            },
            "additionalProperties": False
        },
        "PendingActivation": {
            "type": "object",
            "required": [
                "unit_id",
                "action",
                "target_unit_id",
                "suggested_figures",
                "reduced"
            ],
            "properties": {
                "unit_id": {
                    "type": "string"
                },
                "action": {
                    "type": "string",
                    "enum": [
                        "move",
                        "manoeuvre",
                        "charge"
                    ]
                },
                "target_unit_id": {
                    "oneOf": [
                        {
                            "type": "string"
                        },
                        {
                            "type": "null"
                        }
                    ]
                },
                "suggested_figures": {
                    "type": "array",
                    "items": {
                        "$ref": "#/definitions/FigureMove"
                    }
                },
                "reduced": {
                    "type": "boolean"
                }
            },
            "additionalProperties": False
        },
        "PendingResponse": {
            "type": "object",
            "required": [
                "unit_id",
                "action",
                "target_unit_id",
                "can_cancel",
                "can_reduce"
            ],
            "properties": {
                "unit_id": {
                    "type": "string"
                },
                "action": {
                    "$ref": "#/definitions/SagaActivationAction"
                },
                "target_unit_id": {
                    "oneOf": [
                        {
                            "type": "string"
                        },
                        {
                            "type": "null"
                        }
                    ]
                },
                "can_cancel": {
                    "type": "boolean"
                },
                "can_reduce": {
                    "type": "boolean"
                }
            },
            "additionalProperties": False
        },
        "SagaTurn": {
            "type": "object",
            "required": [
                "number",
                "active_seat_id",
                "step",
                "dice_to_roll",
                "pending_activation",
                "pending_response",
                "grants_used"
            ],
            "properties": {
                "number": {
                    "type": "integer",
                    "minimum": 0
                },
                "active_seat_id": {
                    "type": "string"
                },
                "step": {
                    "type": "string",
                    "enum": [
                        "roll",
                        "orders",
                        "activation"
                    ]
                },
                "dice_to_roll": {
                    "type": "integer",
                    "minimum": 0,
                    "maximum": 8
                },
                "pending_activation": {
                    "oneOf": [
                        {
                            "$ref": "#/definitions/PendingActivation"
                        },
                        {
                            "type": "null"
                        }
                    ]
                },
                "pending_response": {
                    "oneOf": [
                        {
                            "$ref": "#/definitions/PendingResponse"
                        },
                        {
                            "type": "null"
                        }
                    ]
                },
                "grants_used": {
                    "type": "array",
                    "items": {
                        "$ref": "#/definitions/FreeGrant"
                    }
                }
            },
            "additionalProperties": False
        },
        "SagaTerrainSize": {
            "type": "string",
            "enum": [
                "small",
                "large"
            ]
        },
        "SagaTerrainType": {
            "type": "object",
            "required": [
                "id",
                "name",
                "height",
                "difficulty",
                "cover",
                "max_count",
                "sizes"
            ],
            "properties": {
                "id": {
                    "type": "string"
                },
                "name": {
                    "type": "string"
                },
                "height": {
                    "type": "string",
                    "enum": [
                        "low",
                        "high"
                    ]
                },
                "difficulty": {
                    "type": "string",
                    "enum": [
                        "open",
                        "uneven",
                        "dangerous"
                    ]
                },
                "cover": {
                    "type": "string",
                    "enum": [
                        "none",
                        "light",
                        "solid"
                    ]
                },
                "max_count": {
                    "type": "integer",
                    "minimum": 1
                },
                "sizes": {
                    "type": "array",
                    "items": {
                        "$ref": "#/definitions/SagaTerrainSize"
                    }
                }
            },
            "additionalProperties": False
        },
        "SagaTerrainDiameter": {
            "type": "object",
            "required": [
                "size",
                "min_q",
                "max_q"
            ],
            "properties": {
                "size": {
                    "$ref": "#/definitions/SagaTerrainSize"
                },
                "min_q": {
                    "type": "integer",
                    "minimum": 1
                },
                "max_q": {
                    "type": "integer",
                    "minimum": 1
                }
            },
            "additionalProperties": False
        },
        "SagaTerrainPiece": {
            "type": "object",
            "required": [
                "id",
                "type_id",
                "size",
                "x_q",
                "y_q",
                "radius_q"
            ],
            "properties": {
                "id": {
                    "type": "string"
                },
                "type_id": {
                    "type": "string"
                },
                "size": {
                    "$ref": "#/definitions/SagaTerrainSize"
                },
                "x_q": {
                    "type": "integer",
                    "minimum": 0
                },
                "y_q": {
                    "type": "integer",
                    "minimum": 0
                },
                "radius_q": {
                    "type": "integer",
                    "minimum": 1
                }
            },
            "additionalProperties": False
        },
        "SagaLoss": {
            "type": "object",
            "required": [
                "seat_id",
                "profile_id",
                "figures",
                "units_destroyed"
            ],
            "properties": {
                "seat_id": {
                    "type": "string"
                },
                "profile_id": {
                    "type": "string"
                },
                "figures": {
                    "type": "integer",
                    "minimum": 0
                },
                "units_destroyed": {
                    "type": "integer",
                    "minimum": 0
                }
            },
            "additionalProperties": False
        },
        "SagaScore": {
            "type": "object",
            "required": [
                "seat_id",
                "points",
                "heroes",
                "hearthguards",
                "warriors",
                "levies",
                "destroyed_units"
            ],
            "properties": {
                "seat_id": {
                    "type": "string"
                },
                "points": {
                    "type": "integer",
                    "minimum": 0
                },
                "heroes": {
                    "type": "integer",
                    "minimum": 0
                },
                "hearthguards": {
                    "type": "integer",
                    "minimum": 0
                },
                "warriors": {
                    "type": "integer",
                    "minimum": 0
                },
                "levies": {
                    "type": "integer",
                    "minimum": 0
                },
                "destroyed_units": {
                    "type": "integer",
                    "minimum": 0
                }
            },
            "additionalProperties": False
        },
        "SagaResult": {
            "type": "object",
            "required": [
                "reason",
                "winner_seat_id",
                "turns_played",
                "scores"
            ],
            "properties": {
                "reason": {
                    "type": "string",
                    "enum": [
                        "turn_limit",
                        "no_saga_dice",
                        "concession"
                    ]
                },
                "winner_seat_id": {
                    "oneOf": [
                        {
                            "type": "string"
                        },
                        {
                            "type": "null"
                        }
                    ]
                },
                "turns_played": {
                    "type": "integer",
                    "minimum": 0
                },
                "scores": {
                    "type": "array",
                    "items": {
                        "$ref": "#/definitions/SagaScore"
                    }
                }
            },
            "additionalProperties": False
        },
        "SagaGame": {
            "type": "object",
            "required": [
                "pack_id",
                "pack_version",
                "points",
                "phase",
                "pools",
                "board",
                "deployment",
                "turn",
                "battle_board",
                "dice",
                "units",
                "terrain",
                "terrain_catalog",
                "terrain_diameters",
                "combat",
                "last_combat",
                "losses",
                "result"
            ],
            "properties": {
                "pack_id": {
                    "type": "string"
                },
                "pack_version": {
                    "type": "string"
                },
                "points": {
                    "type": "integer",
                    "minimum": 4,
                    "maximum": 8
                },
                "phase": {
                    "$ref": "#/definitions/SagaPhase"
                },
                "board": {
                    "$ref": "#/definitions/SagaBoard"
                },
                "deployment": {
                    "$ref": "#/definitions/SagaDeployment"
                },
                "turn": {
                    "oneOf": [
                        {
                            "$ref": "#/definitions/SagaTurn"
                        },
                        {
                            "type": "null"
                        }
                    ]
                },
                "battle_board": {
                    "$ref": "#/definitions/SagaBattleBoard"
                },
                "dice": {
                    "type": "array",
                    "items": {
                        "$ref": "#/definitions/SagaDie"
                    }
                },
                "terrain": {
                    "type": "array",
                    "items": {
                        "$ref": "#/definitions/SagaTerrainPiece"
                    }
                },
                "terrain_catalog": {
                    "type": "array",
                    "items": {
                        "$ref": "#/definitions/SagaTerrainType"
                    }
                },
                "terrain_diameters": {
                    "type": "array",
                    "items": {
                        "$ref": "#/definitions/SagaTerrainDiameter"
                    }
                },
                "combat": {
                    "oneOf": [
                        {
                            "$ref": "#/definitions/SagaCombat"
                        },
                        {
                            "$ref": "#/definitions/SagaMelee"
                        },
                        {
                            "type": "null"
                        }
                    ]
                },
                "losses": {
                    "type": "array",
                    "items": {
                        "$ref": "#/definitions/SagaLoss"
                    }
                },
                "result": {
                    "oneOf": [
                        {
                            "$ref": "#/definitions/SagaResult"
                        },
                        {
                            "type": "null"
                        }
                    ]
                },
                "last_combat": {
                    "oneOf": [
                        {
                            "$ref": "#/definitions/SagaCombatResult"
                        },
                        {
                            "$ref": "#/definitions/SagaMeleeResult"
                        },
                        {
                            "type": "null"
                        }
                    ]
                },
                "units": {
                    "type": "array",
                    "items": {
                        "$ref": "#/definitions/SagaUnit"
                    }
                },
                "pools": {
                    "type": "array",
                    "items": {
                        "$ref": "#/definitions/SeatPool"
                    }
                }
            },
            "additionalProperties": False
        },
        "SeatState": {
            "type": "object",
            "required": [
                "seat_id",
                "claimed",
                "connected"
            ],
            "properties": {
                "seat_id": {
                    "type": "string"
                },
                "claimed": {
                    "type": "boolean"
                },
                "connected": {
                    "type": "boolean"
                }
            },
            "additionalProperties": False
        }
    },
    "commands": {
        "PING": {
            "payload": {
                "type": "object",
                "properties": {
                    "client_time": {
                        "type": "string"
                    }
                },
                "additionalProperties": False
            }
        },
        "MOVE_TOKEN": {
            "payload": {
                "type": "object",
                "required": [
                    "token_id",
                    "x_mm",
                    "y_mm"
                ],
                "properties": {
                    "token_id": {
                        "type": "string"
                    },
                    "x_mm": {
                        "type": "integer"
                    },
                    "y_mm": {
                        "type": "integer"
                    }
                },
                "additionalProperties": False
            }
        },
        "ACTIVATE_TOKEN": {
            "payload": {
                "type": "object",
                "required": [
                    "token_id",
                    "activation_type"
                ],
                "properties": {
                    "token_id": {
                        "type": "string"
                    },
                    "activation_type": {
                        "$ref": "#/definitions/ActivationType"
                    }
                },
                "additionalProperties": False
            }
        },
        "START_GAME": {
            "payload": {
                "type": "object",
                "properties": {},
                "additionalProperties": False
            }
        },
        "CHOOSE_TURN_ORDER": {
            "payload": {
                "type": "object",
                "required": [
                    "choice"
                ],
                "properties": {
                    "choice": {
                        "$ref": "#/definitions/TurnChoice"
                    }
                },
                "additionalProperties": False
            }
        },
        "END_TURN": {
            "payload": {
                "type": "object",
                "properties": {},
                "additionalProperties": False
            }
        },
        "REQUEST_UNDO": {
            "payload": {
                "type": "object",
                "properties": {},
                "additionalProperties": False
            }
        },
        "RESPOND_UNDO_REQUEST": {
            "payload": {
                "type": "object",
                "required": [
                    "accept"
                ],
                "properties": {
                    "accept": {
                        "type": "boolean"
                    }
                },
                "additionalProperties": False
            }
        },
        "ROLL_DICE": {
            "payload": {
                "type": "object",
                "required": [
                    "count",
                    "sides"
                ],
                "properties": {
                    "count": {
                        "type": "integer",
                        "minimum": 1,
                        "maximum": 20
                    },
                    "sides": {
                        "type": "integer",
                        "minimum": 2,
                        "maximum": 1000
                    },
                    "modifier": {
                        "type": "integer",
                        "minimum": -1000,
                        "maximum": 1000
                    }
                },
                "additionalProperties": False
            }
        },
        "CLAIM_SEAT": {
            "payload": {
                "type": "object",
                "required": [
                    "seat_id"
                ],
                "properties": {
                    "seat_id": {
                        "type": "string"
                    }
                },
                "additionalProperties": False
            }
        },
        "RESUME_SEAT": {
            "payload": {
                "type": "object",
                "required": [
                    "resume_credential"
                ],
                "properties": {
                    "resume_credential": {
                        "type": "string"
                    }
                },
                "additionalProperties": False
            }
        },
        "ROLL_FIRST_PLAYER": {
            "payload": {
                "type": "object",
                "required": [],
                "properties": {},
                "additionalProperties": False
            }
        },
        "DECLARE_UNIT_COUNT": {
            "payload": {
                "type": "object",
                "required": [
                    "units"
                ],
                "properties": {
                    "units": {
                        "type": "integer",
                        "minimum": 1,
                        "maximum": 25
                    }
                },
                "additionalProperties": False
            }
        },
        "REPOSITION_DEPLOYMENT_UNIT": {
            "payload": {
                "type": "object",
                "required": [
                    "unit_id",
                    "figures"
                ],
                "properties": {
                    "unit_id": {
                        "type": "string"
                    },
                    "figures": {
                        "type": "array",
                        "minItems": 1,
                        "maxItems": 12,
                        "items": {
                            "$ref": "#/definitions/FigurePosition"
                        }
                    }
                },
                "additionalProperties": False
            }
        },
        "RETURN_DEPLOYMENT_UNIT": {
            "payload": {
                "type": "object",
                "required": [
                    "unit_id"
                ],
                "properties": {
                    "unit_id": {
                        "type": "string"
                    }
                },
                "additionalProperties": False
            }
        },
        "FINISH_DEPLOYMENT": {
            "payload": {
                "type": "object",
                "required": [],
                "properties": {},
                "additionalProperties": False
            }
        },
        "DEPLOY_UNIT": {
            "payload": {
                "type": "object",
                "required": [
                    "loadout_id",
                    "figures"
                ],
                "properties": {
                    "loadout_id": {
                        "type": "string"
                    },
                    "figures": {
                        "type": "array",
                        "minItems": 1,
                        "maxItems": 12,
                        "items": {
                            "$ref": "#/definitions/FigurePosition"
                        }
                    }
                },
                "additionalProperties": False
            }
        },
        "SUBMIT_RECRUITMENT": {
            "payload": {
                "type": "object",
                "required": [
                    "bundles",
                    "exchange"
                ],
                "properties": {
                    "bundles": {
                        "type": "array",
                        "items": {
                            "$ref": "#/definitions/BundlePurchase"
                        }
                    },
                    "exchange": {
                        "oneOf": [
                            {
                                "$ref": "#/definitions/BundleExchange"
                            },
                            {
                                "type": "null"
                            }
                        ]
                    }
                },
                "additionalProperties": False
            }
        },
        "PLACE_TERRAIN": {
            "payload": {
                "type": "object",
                "required": [
                    "type_id",
                    "size",
                    "diameter_q",
                    "x_q",
                    "y_q"
                ],
                "properties": {
                    "type_id": {
                        "type": "string"
                    },
                    "size": {
                        "$ref": "#/definitions/SagaTerrainSize"
                    },
                    "diameter_q": {
                        "type": "integer",
                        "minimum": 1,
                        "maximum": 9144
                    },
                    "x_q": {
                        "type": "integer",
                        "minimum": 0,
                        "maximum": 12192
                    },
                    "y_q": {
                        "type": "integer",
                        "minimum": 0,
                        "maximum": 9144
                    }
                },
                "additionalProperties": False
            }
        },
        "MOVE_TERRAIN": {
            "payload": {
                "type": "object",
                "required": [
                    "piece_id",
                    "x_q",
                    "y_q"
                ],
                "properties": {
                    "piece_id": {
                        "type": "string"
                    },
                    "x_q": {
                        "type": "integer",
                        "minimum": 0,
                        "maximum": 12192
                    },
                    "y_q": {
                        "type": "integer",
                        "minimum": 0,
                        "maximum": 9144
                    }
                },
                "additionalProperties": False
            }
        },
        "DECLINE_TERRAIN": {
            "payload": {
                "type": "object",
                "required": [],
                "properties": {},
                "additionalProperties": False
            }
        },
        "CONCEDE": {
            "payload": {
                "type": "object",
                "required": [],
                "properties": {},
                "additionalProperties": False
            }
        },
        "ROLL_SAGA_DICE": {
            "payload": {
                "type": "object",
                "required": [
                    "reclaim_die_ids"
                ],
                "properties": {
                    "reclaim_die_ids": {
                        "type": "array",
                        "items": {
                            "type": "string"
                        },
                        "maxItems": 8
                    }
                },
                "additionalProperties": False
            }
        },
        "PLACE_SAGA_DIE": {
            "payload": {
                "type": "object",
                "required": [
                    "die_id",
                    "ability_id"
                ],
                "properties": {
                    "die_id": {
                        "type": "string"
                    },
                    "ability_id": {
                        "type": "string"
                    }
                },
                "additionalProperties": False
            }
        },
        "PLACE_SAGA_DICE": {
            "payload": {
                "type": "object",
                "description": "Place several rolled dice at once, all or none: the confirmed result of a drag-and-drop placement draft.",
                "required": [
                    "placements"
                ],
                "properties": {
                    "placements": {
                        "type": "array",
                        "minItems": 1,
                        "maxItems": 8,
                        "items": {
                            "type": "object",
                            "required": [
                                "die_id",
                                "ability_id"
                            ],
                            "properties": {
                                "die_id": {
                                    "type": "string"
                                },
                                "ability_id": {
                                    "type": "string"
                                }
                            },
                            "additionalProperties": False
                        }
                    }
                },
                "additionalProperties": False
            }
        },
        "TRIGGER_ORDERS_ABILITY": {
            "payload": {
                "type": "object",
                "required": [
                    "die_id"
                ],
                "properties": {
                    "die_id": {
                        "type": "string"
                    }
                },
                "additionalProperties": False
            }
        },
        "END_ORDERS": {
            "payload": {
                "type": "object",
                "required": [],
                "properties": {},
                "additionalProperties": False
            }
        },
        "ACTIVATE_UNIT": {
            "payload": {
                "type": "object",
                "required": [
                    "unit_id",
                    "action",
                    "die_id"
                ],
                "properties": {
                    "unit_id": {
                        "type": "string"
                    },
                    "action": {
                        "$ref": "#/definitions/SagaActivationAction"
                    },
                    "die_id": {
                        "oneOf": [
                            {
                                "type": "string"
                            },
                            {
                                "type": "null"
                            }
                        ]
                    },
                    "target_unit_id": {
                        "oneOf": [
                            {
                                "type": "string"
                            },
                            {
                                "type": "null"
                            }
                        ]
                    },
                    "grant": {
                        "oneOf": [
                            {
                                "$ref": "#/definitions/FreeGrant"
                            },
                            {
                                "type": "null"
                            }
                        ]
                    }
                },
                "additionalProperties": False
            }
        },
        "TRIGGER_COMBAT_ABILITY": {
            "payload": {
                "type": "object",
                "required": [
                    "die_id"
                ],
                "properties": {
                    "die_id": {
                        "type": "string"
                    },
                    "bonus": {
                        "type": "string",
                        "enum": [
                            "attack",
                            "defence"
                        ]
                    }
                },
                "additionalProperties": False
            }
        },
        "USE_ENEMY_FATIGUE": {
            "payload": {
                "type": "object",
                "required": [],
                "properties": {
                    "effect": {
                        "type": "string",
                        "enum": [
                            "raise_armour",
                            "lower_armour"
                        ]
                    }
                },
                "additionalProperties": False
            }
        },
        "CLOSE_RANKS": {
            "payload": {
                "type": "object",
                "required": [
                    "close"
                ],
                "properties": {
                    "close": {
                        "type": "boolean"
                    }
                },
                "additionalProperties": False
            }
        },
        "RESPOND_TO_ACTIVATION": {
            "payload": {
                "type": "object",
                "required": [
                    "response"
                ],
                "properties": {
                    "response": {
                        "type": "string",
                        "enum": [
                            "accept",
                            "cancel",
                            "reduce"
                        ]
                    }
                },
                "additionalProperties": False
            }
        },
        "CHARGE_UNIT": {
            "payload": {
                "type": "object",
                "required": [
                    "figures"
                ],
                "properties": {
                    "figures": {
                        "type": "array",
                        "minItems": 1,
                        "maxItems": 12,
                        "items": {
                            "$ref": "#/definitions/FigureMove"
                        }
                    }
                },
                "additionalProperties": False
            }
        },
        "PASS_COMBAT": {
            "payload": {
                "type": "object",
                "required": [],
                "properties": {},
                "additionalProperties": False
            }
        },
        "REMOVE_CASUALTIES": {
            "payload": {
                "type": "object",
                "required": [
                    "figure_ids"
                ],
                "properties": {
                    "figure_ids": {
                        "type": "array",
                        "maxItems": 12,
                        "items": {
                            "type": "string"
                        }
                    },
                    "resilience": {
                        "type": "integer",
                        "minimum": 0,
                        "maximum": 3
                    },
                    "bodyguard_ids": {
                        "type": "array",
                        "maxItems": 24,
                        "items": {
                            "type": "string"
                        }
                    }
                },
                "additionalProperties": False
            }
        },
        "MOVE_UNIT": {
            "payload": {
                "type": "object",
                "required": [
                    "figures"
                ],
                "properties": {
                    "figures": {
                        "type": "array",
                        "minItems": 1,
                        "maxItems": 12,
                        "items": {
                            "$ref": "#/definitions/FigureMove"
                        }
                    },
                    "vias": {
                        "type": "array",
                        "maxItems": 12,
                        "items": {
                            "$ref": "#/definitions/FigureMove"
                        },
                        "description": "Turning points of figures that split an L move into two M moves (p.17): a full M to the turning point, then up to M."
                    }
                },
                "additionalProperties": False
            }
        },
        "RESYNC": {
            "payload": {
                "type": "object",
                "properties": {
                    "after_position": {
                        "type": "integer",
                        "minimum": 0
                    }
                },
                "additionalProperties": False
            }
        }
    },
    "events": {
        "PONG": {
            "payload": {
                "type": "object",
                "required": [
                    "echo"
                ],
                "properties": {
                    "echo": {
                        "$ref": "#/definitions/PingPayload"
                    }
                },
                "additionalProperties": False
            }
        },
        "HELLO": {
            "payload": {
                "type": "object",
                "required": [
                    "game_id",
                    "protocol_version",
                    "board",
                    "tokens",
                    "units",
                    "players",
                    "self_player_id",
                    "turn",
                    "initiative",
                    "undo",
                    "rules_module"
                ],
                "properties": {
                    "game_id": {
                        "type": "string"
                    },
                    "protocol_version": {
                        "type": "integer"
                    },
                    "board": {
                        "$ref": "#/definitions/Board"
                    },
                    "tokens": {
                        "type": "array",
                        "items": {
                            "$ref": "#/definitions/Token"
                        }
                    },
                    "units": {
                        "type": "array",
                        "items": {
                            "$ref": "#/definitions/Unit"
                        }
                    },
                    "players": {
                        "type": "array",
                        "items": {
                            "$ref": "#/definitions/Player"
                        }
                    },
                    "rules_module": {
                        "$ref": "#/definitions/RulesModule"
                    },
                    "self_player_id": {
                        "type": "string"
                    },
                    "turn": {
                        "$ref": "#/definitions/TurnState"
                    },
                    "initiative": {
                        "oneOf": [
                            {
                                "$ref": "#/definitions/InitiativeState"
                            },
                            {
                                "type": "null"
                            }
                        ]
                    },
                    "undo": {
                        "$ref": "#/definitions/UndoState"
                    }
                },
                "additionalProperties": False
            }
        },
        "PLAYER_JOINED": {
            "payload": {
                "type": "object",
                "required": [
                    "player"
                ],
                "properties": {
                    "player": {
                        "$ref": "#/definitions/Player"
                    }
                },
                "additionalProperties": False
            }
        },
        "PLAYER_LEFT": {
            "payload": {
                "type": "object",
                "required": [
                    "player_id"
                ],
                "properties": {
                    "player_id": {
                        "type": "string"
                    }
                },
                "additionalProperties": False
            }
        },
        "INITIATIVE_ROLLED": {
            "payload": {
                "type": "object",
                "required": [
                    "initiative"
                ],
                "properties": {
                    "initiative": {
                        "$ref": "#/definitions/InitiativeState"
                    }
                },
                "additionalProperties": False
            }
        },
        "TURN_ORDER_CHOSEN": {
            "payload": {
                "type": "object",
                "required": [
                    "initiative"
                ],
                "properties": {
                    "initiative": {
                        "$ref": "#/definitions/InitiativeState"
                    }
                },
                "additionalProperties": False
            }
        },
        "GAME_STARTED": {
            "payload": {
                "type": "object",
                "required": [
                    "turn",
                    "undo"
                ],
                "properties": {
                    "turn": {
                        "$ref": "#/definitions/TurnState"
                    },
                    "undo": {
                        "$ref": "#/definitions/UndoState"
                    }
                },
                "additionalProperties": False
            }
        },
        "INITIATIVE_RESET": {
            "payload": {
                "type": "object",
                "required": [
                    "reason"
                ],
                "properties": {
                    "reason": {
                        "type": "string",
                        "enum": [
                            "player_joined",
                            "player_left"
                        ]
                    }
                },
                "additionalProperties": False
            }
        },
        "TURN_CHANGED": {
            "payload": {
                "type": "object",
                "required": [
                    "turn",
                    "tokens",
                    "undo"
                ],
                "properties": {
                    "turn": {
                        "$ref": "#/definitions/TurnState"
                    },
                    "tokens": {
                        "type": "array",
                        "items": {
                            "$ref": "#/definitions/Token"
                        }
                    },
                    "undo": {
                        "$ref": "#/definitions/UndoState"
                    }
                },
                "additionalProperties": False
            }
        },
        "TOKEN_MOVED": {
            "payload": {
                "type": "object",
                "required": [
                    "token",
                    "client_msg_id"
                ],
                "properties": {
                    "token": {
                        "$ref": "#/definitions/Token"
                    },
                    "client_msg_id": {
                        "type": "string"
                    }
                },
                "additionalProperties": False
            }
        },
        "TOKEN_ACTIVATED": {
            "payload": {
                "type": "object",
                "required": [
                    "token",
                    "client_msg_id"
                ],
                "properties": {
                    "token": {
                        "$ref": "#/definitions/Token"
                    },
                    "client_msg_id": {
                        "type": "string"
                    }
                },
                "additionalProperties": False
            }
        },
        "UNDO_REQUESTED": {
            "payload": {
                "type": "object",
                "required": [
                    "request",
                    "undo"
                ],
                "properties": {
                    "request": {
                        "$ref": "#/definitions/UndoRequest"
                    },
                    "undo": {
                        "$ref": "#/definitions/UndoState"
                    }
                },
                "additionalProperties": False
            }
        },
        "UNDO_APPLIED": {
            "payload": {
                "type": "object",
                "required": [
                    "request",
                    "token",
                    "undo"
                ],
                "properties": {
                    "request": {
                        "$ref": "#/definitions/UndoRequest"
                    },
                    "token": {
                        "$ref": "#/definitions/Token"
                    },
                    "undo": {
                        "$ref": "#/definitions/UndoState"
                    }
                },
                "additionalProperties": False
            }
        },
        "UNDO_REJECTED": {
            "payload": {
                "type": "object",
                "required": [
                    "request",
                    "undo"
                ],
                "properties": {
                    "request": {
                        "$ref": "#/definitions/UndoRequest"
                    },
                    "undo": {
                        "$ref": "#/definitions/UndoState"
                    }
                },
                "additionalProperties": False
            }
        },
        "UNDO_CANCELLED": {
            "payload": {
                "type": "object",
                "required": [
                    "reason",
                    "undo"
                ],
                "properties": {
                    "reason": {
                        "type": "string",
                        "enum": [
                            "player_left"
                        ]
                    },
                    "undo": {
                        "$ref": "#/definitions/UndoState"
                    }
                },
                "additionalProperties": False
            }
        },
        "DICE_ROLLED": {
            "payload": {
                "type": "object",
                "required": [
                    "count",
                    "sides",
                    "modifier",
                    "rolls",
                    "total",
                    "notation",
                    "client_msg_id"
                ],
                "properties": {
                    "count": {
                        "type": "integer"
                    },
                    "sides": {
                        "type": "integer"
                    },
                    "modifier": {
                        "type": "integer"
                    },
                    "rolls": {
                        "type": "array",
                        "items": {
                            "type": "integer"
                        }
                    },
                    "total": {
                        "type": "integer"
                    },
                    "notation": {
                        "type": "string"
                    },
                    "client_msg_id": {
                        "type": "string"
                    }
                },
                "additionalProperties": False
            }
        },
        "ERROR": {
            "payload": {
                "type": "object",
                "required": [
                    "message",
                    "code"
                ],
                "properties": {
                    "message": {
                        "type": "string"
                    },
                    "code": {
                        "type": "string"
                    },
                    "client_msg_id": {
                        "type": "string"
                    }
                },
                "additionalProperties": False
            }
        },
        "TABLE_SNAPSHOT": {
            "payload": {
                "type": "object",
                "required": [
                    "state_version",
                    "position",
                    "status",
                    "seats",
                    "self_seat_id",
                    "game"
                ],
                "properties": {
                    "state_version": {
                        "type": "integer",
                        "minimum": 0
                    },
                    "position": {
                        "type": "integer",
                        "minimum": 0
                    },
                    "status": {
                        "$ref": "#/definitions/TableStatus"
                    },
                    "seats": {
                        "type": "array",
                        "items": {
                            "$ref": "#/definitions/SeatState"
                        }
                    },
                    "self_seat_id": {
                        "oneOf": [
                            {
                                "type": "string"
                            },
                            {
                                "type": "null"
                            }
                        ]
                    },
                    "game": {
                        "oneOf": [
                            {
                                "$ref": "#/definitions/SagaGame"
                            },
                            {
                                "type": "null"
                            }
                        ]
                    }
                },
                "additionalProperties": False
            }
        },
        "SEAT_CLAIMED": {
            "payload": {
                "type": "object",
                "required": [
                    "seat_id"
                ],
                "properties": {
                    "seat_id": {
                        "type": "string"
                    }
                },
                "additionalProperties": False
            }
        },
        "SEAT_CREDENTIAL": {
            "payload": {
                "type": "object",
                "required": [
                    "seat_id",
                    "resume_credential"
                ],
                "properties": {
                    "seat_id": {
                        "type": "string"
                    },
                    "resume_credential": {
                        "type": "string"
                    }
                },
                "additionalProperties": False
            }
        },
        "SEAT_RESUMED": {
            "payload": {
                "type": "object",
                "required": [
                    "seat_id"
                ],
                "properties": {
                    "seat_id": {
                        "type": "string"
                    }
                },
                "additionalProperties": False
            }
        },
        "SEAT_PRESENCE": {
            "payload": {
                "type": "object",
                "required": [
                    "seat_id",
                    "connected"
                ],
                "properties": {
                    "seat_id": {
                        "type": "string"
                    },
                    "connected": {
                        "type": "boolean"
                    }
                },
                "additionalProperties": False
            }
        },
        "GAME_PAUSED": {
            "payload": {
                "type": "object",
                "required": [
                    "absent_seat_ids"
                ],
                "properties": {
                    "absent_seat_ids": {
                        "type": "array",
                        "items": {
                            "type": "string"
                        }
                    }
                },
                "additionalProperties": False
            }
        },
        "GAME_RESUMED": {
            "payload": {
                "type": "object",
                "properties": {},
                "additionalProperties": False
            }
        },
        "COMMAND_RECEIPT": {
            "payload": {
                "type": "object",
                "required": [
                    "client_msg_id",
                    "state_version",
                    "positions",
                    "duplicate"
                ],
                "properties": {
                    "client_msg_id": {
                        "type": "string"
                    },
                    "state_version": {
                        "type": "integer",
                        "minimum": 1
                    },
                    "positions": {
                        "type": "array",
                        "items": {
                            "type": "integer",
                            "minimum": 1
                        }
                    },
                    "duplicate": {
                        "type": "boolean"
                    }
                },
                "additionalProperties": False
            }
        },
        "RECRUITMENT_SUBMITTED": {
            "payload": {
                "type": "object",
                "required": [
                    "seat_id",
                    "bundles",
                    "exchange",
                    "figures"
                ],
                "properties": {
                    "seat_id": {
                        "type": "string"
                    },
                    "bundles": {
                        "type": "array",
                        "items": {
                            "$ref": "#/definitions/BundlePurchase"
                        }
                    },
                    "exchange": {
                        "oneOf": [
                            {
                                "$ref": "#/definitions/BundleExchange"
                            },
                            {
                                "type": "null"
                            }
                        ]
                    },
                    "figures": {
                        "type": "array",
                        "items": {
                            "$ref": "#/definitions/FigureCount"
                        }
                    }
                },
                "additionalProperties": False
            }
        },
        "RANDOM_DRAWN": {
            "payload": {
                "type": "object",
                "required": [
                    "purpose",
                    "sides",
                    "values"
                ],
                "properties": {
                    "purpose": {
                        "type": "string"
                    },
                    "sides": {
                        "type": "integer",
                        "minimum": 2
                    },
                    "values": {
                        "type": "array",
                        "items": {
                            "type": "integer",
                            "minimum": 1
                        },
                        "minItems": 1,
                        "maxItems": 100
                    }
                },
                "additionalProperties": False
            }
        },
        "FIRST_PLAYER_DETERMINED": {
            "payload": {
                "type": "object",
                "required": [
                    "first_seat_id",
                    "rolls",
                    "coin"
                ],
                "properties": {
                    "first_seat_id": {
                        "type": "string"
                    },
                    "rolls": {
                        "type": "array",
                        "items": {
                            "type": "integer",
                            "minimum": 1,
                            "maximum": 6
                        },
                        "minItems": 2,
                        "maxItems": 2
                    },
                    "coin": {
                        "oneOf": [
                            {
                                "type": "integer",
                                "minimum": 1,
                                "maximum": 2
                            },
                            {
                                "type": "null"
                            }
                        ]
                    }
                },
                "additionalProperties": False
            }
        },
        "UNIT_COUNT_DECLARED": {
            "payload": {
                "type": "object",
                "required": [
                    "seat_id",
                    "units"
                ],
                "properties": {
                    "seat_id": {
                        "type": "string"
                    },
                    "units": {
                        "type": "integer",
                        "minimum": 1,
                        "maximum": 25
                    }
                },
                "additionalProperties": False
            }
        },
        "UNIT_REPOSITIONED": {
            "payload": {
                "type": "object",
                "required": [
                    "unit"
                ],
                "properties": {
                    "unit": {
                        "$ref": "#/definitions/SagaUnit"
                    }
                },
                "additionalProperties": False
            }
        },
        "UNIT_RETURNED": {
            "payload": {
                "type": "object",
                "required": [
                    "unit_id"
                ],
                "properties": {
                    "unit_id": {
                        "type": "string"
                    }
                },
                "additionalProperties": False
            }
        },
        "DEPLOYMENT_FINISHED": {
            "payload": {
                "type": "object",
                "required": [
                    "seat_id",
                    "unit_ids"
                ],
                "properties": {
                    "seat_id": {
                        "type": "string"
                    },
                    "unit_ids": {
                        "type": "array",
                        "items": {
                            "type": "string"
                        }
                    }
                },
                "additionalProperties": False
            }
        },
        "UNIT_PLACED": {
            "payload": {
                "type": "object",
                "required": [
                    "unit"
                ],
                "properties": {
                    "unit": {
                        "$ref": "#/definitions/SagaUnit"
                    }
                },
                "additionalProperties": False
            }
        },
        "DEPLOYMENT_STAGE_CHANGED": {
            "payload": {
                "type": "object",
                "required": [
                    "stage"
                ],
                "properties": {
                    "stage": {
                        "type": "string",
                        "enum": [
                            "first_player",
                            "terrain",
                            "declaration",
                            "first_batch",
                            "opponent",
                            "remainder",
                            "complete"
                        ]
                    }
                },
                "additionalProperties": False
            }
        },
        "PHASE_CHANGED": {
            "payload": {
                "type": "object",
                "required": [
                    "phase"
                ],
                "properties": {
                    "phase": {
                        "$ref": "#/definitions/SagaPhase"
                    }
                },
                "additionalProperties": False
            }
        },
        "TERRAIN_PLACED": {
            "payload": {
                "type": "object",
                "required": [
                    "seat_id",
                    "piece"
                ],
                "properties": {
                    "seat_id": {
                        "type": "string"
                    },
                    "piece": {
                        "$ref": "#/definitions/SagaTerrainPiece"
                    }
                },
                "additionalProperties": False
            }
        },
        "TERRAIN_MOVED": {
            "payload": {
                "type": "object",
                "required": [
                    "seat_id",
                    "piece_id",
                    "x_q",
                    "y_q"
                ],
                "properties": {
                    "seat_id": {
                        "type": "string"
                    },
                    "piece_id": {
                        "type": "string"
                    },
                    "x_q": {
                        "type": "integer",
                        "minimum": 0
                    },
                    "y_q": {
                        "type": "integer",
                        "minimum": 0
                    }
                },
                "additionalProperties": False
            }
        },
        "TERRAIN_DECLINED": {
            "payload": {
                "type": "object",
                "required": [
                    "seat_id"
                ],
                "properties": {
                    "seat_id": {
                        "type": "string"
                    }
                },
                "additionalProperties": False
            }
        },
        "SHOOTING_STARTED": {
            "payload": {
                "type": "object",
                "required": [
                    "combat"
                ],
                "properties": {
                    "combat": {
                        "$ref": "#/definitions/SagaAnyCombat"
                    }
                },
                "additionalProperties": False
            }
        },
        "COMBAT_ABILITY_TRIGGERED": {
            "payload": {
                "type": "object",
                "required": [
                    "seat_id",
                    "die_id",
                    "ability_id",
                    "dice",
                    "combat"
                ],
                "properties": {
                    "seat_id": {
                        "type": "string"
                    },
                    "die_id": {
                        "type": "string"
                    },
                    "ability_id": {
                        "type": "string"
                    },
                    "dice": {
                        "type": "integer",
                        "minimum": 0
                    },
                    "combat": {
                        "$ref": "#/definitions/SagaAnyCombat"
                    }
                },
                "additionalProperties": False
            }
        },
        "COMBAT_FATIGUE_USED": {
            "payload": {
                "type": "object",
                "required": [
                    "seat_id",
                    "unit_id",
                    "combat"
                ],
                "properties": {
                    "seat_id": {
                        "type": "string"
                    },
                    "unit_id": {
                        "type": "string"
                    },
                    "combat": {
                        "$ref": "#/definitions/SagaAnyCombat"
                    }
                },
                "additionalProperties": False
            }
        },
        "COMBAT_PASSED": {
            "payload": {
                "type": "object",
                "required": [
                    "seat_id",
                    "combat"
                ],
                "properties": {
                    "seat_id": {
                        "type": "string"
                    },
                    "combat": {
                        "$ref": "#/definitions/SagaAnyCombat"
                    }
                },
                "additionalProperties": False
            }
        },
        "ATTACK_ROLLED": {
            "payload": {
                "type": "object",
                "required": [
                    "values",
                    "hits",
                    "combat"
                ],
                "properties": {
                    "values": {
                        "type": "array",
                        "items": {
                            "type": "integer",
                            "minimum": 1,
                            "maximum": 6
                        }
                    },
                    "hits": {
                        "type": "integer",
                        "minimum": 0
                    },
                    "combat": {
                        "$ref": "#/definitions/SagaAnyCombat"
                    }
                },
                "additionalProperties": False
            }
        },
        "DEFENCE_ROLLED": {
            "payload": {
                "type": "object",
                "required": [
                    "values",
                    "cancelled",
                    "combat"
                ],
                "properties": {
                    "values": {
                        "type": "array",
                        "items": {
                            "type": "integer",
                            "minimum": 1,
                            "maximum": 6
                        }
                    },
                    "cancelled": {
                        "type": "integer",
                        "minimum": 0
                    },
                    "combat": {
                        "$ref": "#/definitions/SagaAnyCombat"
                    }
                },
                "additionalProperties": False
            }
        },
        "CASUALTIES_REMOVED": {
            "payload": {
                "type": "object",
                "required": [
                    "unit_id",
                    "figure_ids",
                    "cause"
                ],
                "properties": {
                    "unit_id": {
                        "type": "string"
                    },
                    "figure_ids": {
                        "type": "array",
                        "items": {
                            "type": "string"
                        }
                    },
                    "cause": {
                        "type": "string",
                        "enum": [
                            "shooting",
                            "melee",
                            "bodyguards"
                        ]
                    }
                },
                "additionalProperties": False
            }
        },
        "UNIT_DESTROYED": {
            "payload": {
                "type": "object",
                "required": [
                    "unit_id",
                    "seat_id"
                ],
                "properties": {
                    "unit_id": {
                        "type": "string"
                    },
                    "seat_id": {
                        "type": "string"
                    }
                },
                "additionalProperties": False
            }
        },
        "COMBAT_ENDED": {
            "payload": {
                "type": "object",
                "required": [
                    "result"
                ],
                "properties": {
                    "result": {
                        "oneOf": [
                            {
                                "$ref": "#/definitions/SagaCombatResult"
                            },
                            {
                                "$ref": "#/definitions/SagaMeleeResult"
                            }
                        ]
                    }
                },
                "additionalProperties": False
            }
        },
        "CHARGE_DECLARED": {
            "payload": {
                "type": "object",
                "required": [
                    "unit_id",
                    "target_unit_id",
                    "suggested_figures",
                    "allowance_q"
                ],
                "properties": {
                    "unit_id": {
                        "type": "string"
                    },
                    "target_unit_id": {
                        "type": "string"
                    },
                    "suggested_figures": {
                        "type": "array",
                        "items": {
                            "$ref": "#/definitions/FigureMove"
                        }
                    },
                    "allowance_q": {
                        "type": "integer",
                        "minimum": 0
                    }
                },
                "additionalProperties": False
            }
        },
        "UNIT_CHARGED": {
            "payload": {
                "type": "object",
                "required": [
                    "unit_id",
                    "target_unit_id",
                    "figures"
                ],
                "properties": {
                    "unit_id": {
                        "type": "string"
                    },
                    "target_unit_id": {
                        "type": "string"
                    },
                    "figures": {
                        "type": "array",
                        "items": {
                            "$ref": "#/definitions/FigureMove"
                        }
                    }
                },
                "additionalProperties": False
            }
        },
        "MELEE_STARTED": {
            "payload": {
                "type": "object",
                "required": [
                    "combat"
                ],
                "properties": {
                    "combat": {
                        "$ref": "#/definitions/SagaAnyCombat"
                    }
                },
                "additionalProperties": False
            }
        },
        "RANKS_DECIDED": {
            "payload": {
                "type": "object",
                "required": [
                    "seat_id",
                    "close",
                    "combat"
                ],
                "properties": {
                    "seat_id": {
                        "type": "string"
                    },
                    "close": {
                        "type": "boolean"
                    },
                    "combat": {
                        "$ref": "#/definitions/SagaAnyCombat"
                    }
                },
                "additionalProperties": False
            }
        },
        "MELEE_ROLLED": {
            "payload": {
                "type": "object",
                "required": [
                    "side",
                    "kind",
                    "values",
                    "combat"
                ],
                "properties": {
                    "side": {
                        "type": "string",
                        "enum": [
                            "attacker",
                            "defender"
                        ]
                    },
                    "kind": {
                        "type": "string",
                        "enum": [
                            "attack",
                            "defence"
                        ]
                    },
                    "values": {
                        "type": "array",
                        "items": {
                            "type": "integer",
                            "minimum": 1,
                            "maximum": 6
                        }
                    },
                    "combat": {
                        "$ref": "#/definitions/SagaAnyCombat"
                    }
                },
                "additionalProperties": False
            }
        },
        "CASUALTIES_REQUIRED": {
            "payload": {
                "type": "object",
                "required": [
                    "seat_id",
                    "unit_id",
                    "count",
                    "combat"
                ],
                "properties": {
                    "seat_id": {
                        "type": "string"
                    },
                    "unit_id": {
                        "type": "string"
                    },
                    "count": {
                        "type": "integer",
                        "minimum": 1
                    },
                    "combat": {
                        "$ref": "#/definitions/SagaAnyCombat"
                    }
                },
                "additionalProperties": False
            }
        },
        "UNIT_WITHDREW": {
            "payload": {
                "type": "object",
                "required": [
                    "unit_id",
                    "figures"
                ],
                "properties": {
                    "unit_id": {
                        "type": "string"
                    },
                    "figures": {
                        "type": "array",
                        "items": {
                            "$ref": "#/definitions/FigureMove"
                        }
                    }
                },
                "additionalProperties": False
            }
        },
        "GAME_ENDED": {
            "payload": {
                "type": "object",
                "required": [
                    "result"
                ],
                "properties": {
                    "result": {
                        "$ref": "#/definitions/SagaResult"
                    }
                },
                "additionalProperties": False
            }
        },
        "ACTIVATION_RESPONSE_OFFERED": {
            "payload": {
                "type": "object",
                "required": [
                    "response"
                ],
                "properties": {
                    "response": {
                        "$ref": "#/definitions/PendingResponse"
                    }
                },
                "additionalProperties": False
            }
        },
        "ACTIVATION_ACCEPTED": {
            "payload": {
                "type": "object",
                "required": [
                    "unit_id"
                ],
                "properties": {
                    "unit_id": {
                        "type": "string"
                    }
                },
                "additionalProperties": False
            }
        },
        "ACTIVATION_REDUCED": {
            "payload": {
                "type": "object",
                "required": [
                    "unit_id"
                ],
                "properties": {
                    "unit_id": {
                        "type": "string"
                    }
                },
                "additionalProperties": False
            }
        },
        "ACTIVATION_CANCELLED": {
            "payload": {
                "type": "object",
                "required": [
                    "unit_id",
                    "action",
                    "reason"
                ],
                "properties": {
                    "unit_id": {
                        "type": "string"
                    },
                    "action": {
                        "$ref": "#/definitions/SagaActivationAction"
                    },
                    "reason": {
                        "type": "string",
                        "enum": [
                            "fatigue",
                            "out_of_reach"
                        ]
                    }
                },
                "additionalProperties": False
            }
        },
        "TURN_STARTED": {
            "payload": {
                "type": "object",
                "required": [
                    "turn",
                    "seat_id",
                    "dice_to_roll"
                ],
                "properties": {
                    "turn": {
                        "type": "integer",
                        "minimum": 0
                    },
                    "seat_id": {
                        "type": "string"
                    },
                    "dice_to_roll": {
                        "type": "integer",
                        "minimum": 0,
                        "maximum": 8
                    }
                },
                "additionalProperties": False
            }
        },
        "TURN_STEP_CHANGED": {
            "payload": {
                "type": "object",
                "required": [
                    "step"
                ],
                "properties": {
                    "step": {
                        "type": "string",
                        "enum": [
                            "roll",
                            "orders",
                            "activation"
                        ]
                    }
                },
                "additionalProperties": False
            }
        },
        "SAGA_DICE_RECLAIMED": {
            "payload": {
                "type": "object",
                "required": [
                    "seat_id",
                    "die_ids"
                ],
                "properties": {
                    "seat_id": {
                        "type": "string"
                    },
                    "die_ids": {
                        "type": "array",
                        "items": {
                            "type": "string"
                        }
                    }
                },
                "additionalProperties": False
            }
        },
        "SAGA_DICE_ROLLED": {
            "payload": {
                "type": "object",
                "required": [
                    "seat_id",
                    "source",
                    "dice"
                ],
                "properties": {
                    "seat_id": {
                        "type": "string"
                    },
                    "source": {
                        "type": "string",
                        "enum": [
                            "pregame",
                            "orders",
                            "activation_pool"
                        ]
                    },
                    "dice": {
                        "type": "array",
                        "items": {
                            "type": "object",
                            "required": [
                                "id",
                                "value"
                            ],
                            "properties": {
                                "id": {
                                    "type": "string"
                                },
                                "value": {
                                    "type": "integer",
                                    "minimum": 1,
                                    "maximum": 6
                                }
                            },
                            "additionalProperties": False
                        }
                    }
                },
                "additionalProperties": False
            }
        },
        "SAGA_DIE_PLACED": {
            "payload": {
                "type": "object",
                "required": [
                    "seat_id",
                    "die_id",
                    "ability_id"
                ],
                "properties": {
                    "seat_id": {
                        "type": "string"
                    },
                    "die_id": {
                        "type": "string"
                    },
                    "ability_id": {
                        "type": "string"
                    }
                },
                "additionalProperties": False
            }
        },
        "ORDERS_ABILITY_TRIGGERED": {
            "payload": {
                "type": "object",
                "required": [
                    "seat_id",
                    "die_id",
                    "ability_id"
                ],
                "properties": {
                    "seat_id": {
                        "type": "string"
                    },
                    "die_id": {
                        "type": "string"
                    },
                    "ability_id": {
                        "type": "string"
                    }
                },
                "additionalProperties": False
            }
        },
        "ORDERS_ENDED": {
            "payload": {
                "type": "object",
                "required": [
                    "seat_id",
                    "returned_die_ids"
                ],
                "properties": {
                    "seat_id": {
                        "type": "string"
                    },
                    "returned_die_ids": {
                        "type": "array",
                        "items": {
                            "type": "string"
                        }
                    }
                },
                "additionalProperties": False
            }
        },
        "UNIT_ACTIVATED": {
            "payload": {
                "type": "object",
                "required": [
                    "seat_id",
                    "unit_id",
                    "action",
                    "die_id",
                    "ability_id",
                    "grant"
                ],
                "properties": {
                    "seat_id": {
                        "type": "string"
                    },
                    "unit_id": {
                        "type": "string"
                    },
                    "action": {
                        "$ref": "#/definitions/SagaActivationAction"
                    },
                    "die_id": {
                        "oneOf": [
                            {
                                "type": "string"
                            },
                            {
                                "type": "null"
                            }
                        ]
                    },
                    "ability_id": {
                        "oneOf": [
                            {
                                "type": "string"
                            },
                            {
                                "type": "null"
                            }
                        ]
                    },
                    "grant": {
                        "oneOf": [
                            {
                                "$ref": "#/definitions/FreeGrant"
                            },
                            {
                                "type": "null"
                            }
                        ]
                    }
                },
                "additionalProperties": False
            }
        },
        "UNIT_MOVED": {
            "payload": {
                "type": "object",
                "required": [
                    "unit_id",
                    "figures",
                    "vias"
                ],
                "properties": {
                    "unit_id": {
                        "type": "string"
                    },
                    "figures": {
                        "type": "array",
                        "items": {
                            "$ref": "#/definitions/FigureMove"
                        }
                    },
                    "vias": {
                        "type": "array",
                        "items": {
                            "$ref": "#/definitions/FigureMove"
                        }
                    }
                },
                "additionalProperties": False
            }
        },
        "FATIGUE_CHANGED": {
            "payload": {
                "type": "object",
                "required": [
                    "unit_id",
                    "fatigue",
                    "reason"
                ],
                "properties": {
                    "unit_id": {
                        "type": "string"
                    },
                    "fatigue": {
                        "type": "integer",
                        "minimum": 0,
                        "maximum": 3
                    },
                    "reason": {
                        "type": "string",
                        "enum": [
                            "rest",
                            "repeated_activation",
                            "dangerous_terrain",
                            "horse_terrain",
                            "used_by_enemy",
                            "unit_destroyed",
                            "melee",
                            "resilience"
                        ]
                    }
                },
                "additionalProperties": False
            }
        },
        "ACTIVATION_RESOLVED": {
            "payload": {
                "type": "object",
                "required": [
                    "unit_id",
                    "action"
                ],
                "properties": {
                    "unit_id": {
                        "type": "string"
                    },
                    "action": {
                        "$ref": "#/definitions/SagaActivationAction"
                    }
                },
                "additionalProperties": False
            }
        }
    }
}
