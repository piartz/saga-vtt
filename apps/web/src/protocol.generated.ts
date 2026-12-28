/**
 * AUTO-GENERATED FILE - DO NOT EDIT
 *
 * This file is generated from schemas/protocol.json
 * Run 'pnpm generate-types' to regenerate
 */

export const PROTOCOL_VERSION = 15;

export type ActivationType = "move" | "charge" | "shoot" | "rest";

export type Phase = "lobby" | "running";

export type TurnChoice = "FIRST" | "SECOND";

export type UndoActionType = "MOVE_TOKEN" | "ACTIVATE_TOKEN";

export interface Player {
  id: string;
  label: string;
}

export interface Token {
  id: string;
  label: string;
  x_mm: number;
  y_mm: number;
  r_mm: number;
  activation_count_this_turn: number;
  last_activation_type: ActivationType | null;
}

export interface Unit {
  id: string;
  label: string;
  owner_player_id: string | null;
  unit_type_id: string;
  figure_count: number;
  fatigue: number;
  activation_count_this_turn: number;
  token_id: string | null;
}

export interface Board {
  width_mm: number;
  height_mm: number;
}

export interface RulesModule {
  id: string;
  name: string;
  version: string;
}

export interface TurnState {
  phase: Phase;
  round: number;
  active_player_id: string | null;
}

export interface InitiativeState {
  winner_player_id: string;
  loser_player_id: string;
  winner_roll: number;
  loser_roll: number;
  chooser_choice: TurnChoice | null;
  first_player_id: string | null;
  second_player_id: string | null;
}

export interface UndoRequest {
  requester_player_id: string;
  responder_player_id: string;
  action_type: UndoActionType;
  token_id: string;
}

export interface UndoState {
  pending_request: UndoRequest | null;
  undo_used_this_turn_player_ids: string[];
}

export interface PingPayload {
  client_time?: string;
}

export type TableStatus = "seating" | "active" | "paused";

export interface BundlePurchase {
  profile_id: string;
  points: number;
}

export interface BundleExchange {
  give: string;
  take: string;
}

export interface FigureCount {
  profile_id: string;
  count: number;
}

export interface SeatPool {
  seat_id: string;
  figures: FigureCount[];
}

export interface SagaBoard {
  coordinate_system: "q";
  width_q: number;
  height_q: number;
  q_per_inch: number;
  foot_radius_q: number;
  mounted_radius_q: number;
}

export interface FigurePosition {
  x_q: number;
  y_q: number;
}

export interface SagaFigure {
  id: string;
  x_q: number;
  y_q: number;
  radius_q: number;
}

export interface SagaUnit {
  id: string;
  seat_id: string;
  profile_id: string;
  loadout_id: string;
  original_count: number;
  fatigue: number;
  activations_this_turn: number;
  move_charge_shoot_this_turn: number;
  figures: SagaFigure[];
}

export interface DeploymentZone {
  seat_id: string;
  x_min_q: number;
  y_min_q: number;
  x_max_q: number;
  y_max_q: number;
}

export interface SagaDeployment {
  method: "A";
  stage: "first_player" | "terrain" | "declaration" | "first_batch" | "opponent" | "remainder" | "complete";
  first_seat_id: string | null;
  active_seat_id: string | null;
  declared_units: number | null;
  first_player_rolls: number[];
  first_player_coin: number | null;
  editable_unit_ids: string[];
  zones: DeploymentZone[];
  terrain_final_offer: boolean;
}

export type SagaPhase = "recruitment" | "deployment" | "pregame" | "battle" | "ended";

export type SagaFace = "normal" | "uncommon" | "rare";

export interface SagaBoardAbility {
  id: string;
  name: string;
  timings: ("orders" | "activation" | "melee" | "shooting" | "shooting_reaction")[];
  costs: SagaFace[][];
  troop_classes: string[];
}

export interface SagaBattleBoard {
  faces: SagaFace[];
  abilities: SagaBoardAbility[];
}

export interface SagaDie {
  id: string;
  seat_id: string;
  state: "available" | "inactive" | "placed";
  value: number | null;
  ability_id: string | null;
}

export type SagaActivationAction = "move" | "rest" | "manoeuvre" | "shoot" | "charge";

export interface FreeGrant {
  rule_id: "determination" | "we_obey";
  source_unit_id: string;
}

export type SagaCover = "none" | "light" | "solid";

export interface CasualtyPrevention {
  resilience_x: number;
  resilience_max: number;
  bodyguard_ids: string[];
}

export interface SagaCombat {
  kind: "shooting";
  attacker_unit_id: string;
  target_unit_id: string;
  attacker_seat_id: string;
  defender_seat_id: string;
  shooter_ids: string[];
  step: "abilities" | "casualties";
  next_seat_id: string | null;
  passes: number;
  starting_pool: number;
  attack_dice: number;
  defence_bonus: number;
  base_armour: number;
  armour: number;
  cover: SagaCover;
  save_on: number;
  attack_rolls: number[];
  hits: number | null;
  defence_rolls: number[];
  cancelled: number | null;
  casualties: number | null;
  suggested_casualty_ids: string[];
  prevention: CasualtyPrevention | null;
  resilience_cancelled: number;
  bodyguard_ids: string[];
}

export interface SagaMeleeSide {
  unit_id: string;
  seat_id: string;
  starting_pool: number;
  attack_dice: number;
  defence_bonus: number;
  base_armour: number;
  armour: number;
  exhausted: boolean;
  save_on: number;
  attack_rolls: number[];
  hits: number | null;
  defence_rolls: number[];
  cancelled: number | null;
  casualties: number | null;
  removed_ids: string[];
  suggested_casualty_ids: string[];
  prevention: CasualtyPrevention | null;
  resilience_cancelled: number;
  bodyguard_ids: string[];
}

export interface SagaMelee {
  kind: "melee";
  attacker_unit_id: string;
  target_unit_id: string;
  attacker_seat_id: string;
  defender_seat_id: string;
  step: "close_ranks" | "abilities" | "casualties";
  next_seat_id: string | null;
  passes: number;
  defender_cover: "none" | "solid";
  closed_ranks: boolean;
  attacker: SagaMeleeSide;
  defender: SagaMeleeSide;
}

export interface SagaMeleeSideResult {
  attack_rolls: number[];
  hits: number;
  defence_rolls: number[];
  cancelled: number;
  casualty_ids: string[];
  resilience_cancelled: number;
  bodyguard_ids: string[];
}

export interface SagaMeleeResult {
  kind: "melee";
  attacker_unit_id: string;
  target_unit_id: string;
  attacker: SagaMeleeSideResult;
  defender: SagaMeleeSideResult;
  outcome: "attacker" | "defender" | "draw";
  destroyed_unit_ids: string[];
  withdrawn_unit_id: string | null;
}

export type SagaAnyCombat = SagaCombat | SagaMelee;

export interface SagaCombatResult {
  kind: "shooting";
  attacker_unit_id: string;
  target_unit_id: string;
  attack_rolls: number[];
  armour: number;
  hits: number;
  defence_rolls: number[];
  save_on: number;
  cancelled: number;
  casualty_ids: string[];
  destroyed: boolean;
  resilience_cancelled: number;
  bodyguard_ids: string[];
}

export interface FigureMove {
  id: string;
  x_q: number;
  y_q: number;
}

export interface PendingActivation {
  unit_id: string;
  action: "move" | "manoeuvre" | "charge";
  target_unit_id: string | null;
  suggested_figures: FigureMove[];
  reduced: boolean;
}

export interface PendingResponse {
  unit_id: string;
  action: SagaActivationAction;
  target_unit_id: string | null;
  can_cancel: boolean;
  can_reduce: boolean;
}

export interface SagaTurn {
  number: number;
  active_seat_id: string;
  step: "roll" | "orders" | "activation";
  dice_to_roll: number;
  pending_activation: PendingActivation | null;
  pending_response: PendingResponse | null;
  grants_used: FreeGrant[];
}

export type SagaTerrainSize = "small" | "large";

export interface SagaTerrainType {
  id: string;
  name: string;
  height: "low" | "high";
  difficulty: "open" | "uneven" | "dangerous";
  cover: "none" | "light" | "solid";
  max_count: number;
  sizes: SagaTerrainSize[];
}

export interface SagaTerrainDiameter {
  size: SagaTerrainSize;
  min_q: number;
  max_q: number;
}

export interface SagaTerrainPiece {
  id: string;
  type_id: string;
  size: SagaTerrainSize;
  x_q: number;
  y_q: number;
  radius_q: number;
}

export interface SagaLoss {
  seat_id: string;
  profile_id: string;
  figures: number;
  units_destroyed: number;
}

export interface SagaScore {
  seat_id: string;
  points: number;
  heroes: number;
  hearthguards: number;
  warriors: number;
  levies: number;
  destroyed_units: number;
}

export interface SagaResult {
  reason: "turn_limit" | "no_saga_dice" | "concession";
  winner_seat_id: string | null;
  turns_played: number;
  scores: SagaScore[];
}

export interface SagaGame {
  pack_id: string;
  pack_version: string;
  points: number;
  phase: SagaPhase;
  board: SagaBoard;
  deployment: SagaDeployment;
  turn: SagaTurn | null;
  battle_board: SagaBattleBoard;
  dice: SagaDie[];
  terrain: SagaTerrainPiece[];
  terrain_catalog: SagaTerrainType[];
  terrain_diameters: SagaTerrainDiameter[];
  combat: SagaCombat | SagaMelee | null;
  losses: SagaLoss[];
  result: SagaResult | null;
  last_combat: SagaCombatResult | SagaMeleeResult | null;
  units: SagaUnit[];
  pools: SeatPool[];
}

export interface SeatState {
  seat_id: string;
  claimed: boolean;
  connected: boolean;
}

// Command Payloads

export type PINGPayload = {
  client_time?: string;
};

export type MOVE_TOKENPayload = {
  token_id: string;
  x_mm: number;
  y_mm: number;
};

export type ACTIVATE_TOKENPayload = {
  token_id: string;
  activation_type: ActivationType;
};

export type START_GAMEPayload = Record<string, never>;

export type CHOOSE_TURN_ORDERPayload = {
  choice: TurnChoice;
};

export type END_TURNPayload = Record<string, never>;

export type REQUEST_UNDOPayload = Record<string, never>;

export type RESPOND_UNDO_REQUESTPayload = {
  accept: boolean;
};

export type ROLL_DICEPayload = {
  count: number;
  sides: number;
  modifier?: number;
};

export type CLAIM_SEATPayload = {
  seat_id: string;
};

export type RESUME_SEATPayload = {
  resume_credential: string;
};

export type ROLL_FIRST_PLAYERPayload = Record<string, never>;

export type DECLARE_UNIT_COUNTPayload = {
  units: number;
};

export type REPOSITION_DEPLOYMENT_UNITPayload = {
  unit_id: string;
  figures: FigurePosition[];
};

export type RETURN_DEPLOYMENT_UNITPayload = {
  unit_id: string;
};

export type FINISH_DEPLOYMENTPayload = Record<string, never>;

export type DEPLOY_UNITPayload = {
  loadout_id: string;
  figures: FigurePosition[];
};

export type SUBMIT_RECRUITMENTPayload = {
  bundles: BundlePurchase[];
  exchange: BundleExchange | null;
};

export type PLACE_TERRAINPayload = {
  type_id: string;
  size: SagaTerrainSize;
  diameter_q: number;
  x_q: number;
  y_q: number;
};

export type MOVE_TERRAINPayload = {
  piece_id: string;
  x_q: number;
  y_q: number;
};

export type DECLINE_TERRAINPayload = Record<string, never>;

export type CONCEDEPayload = Record<string, never>;

export type ROLL_SAGA_DICEPayload = {
  reclaim_die_ids: string[];
};

export type PLACE_SAGA_DIEPayload = {
  die_id: string;
  ability_id: string;
};

export type PLACE_SAGA_DICEPayload = {
  placements: {
  die_id: string;
  ability_id: string;
}[];
};

export type TRIGGER_ORDERS_ABILITYPayload = {
  die_id: string;
};

export type END_ORDERSPayload = Record<string, never>;

export type ACTIVATE_UNITPayload = {
  unit_id: string;
  action: SagaActivationAction;
  die_id: string | null;
  target_unit_id?: string | null;
  grant?: FreeGrant | null;
};

export type TRIGGER_COMBAT_ABILITYPayload = {
  die_id: string;
  bonus?: "attack" | "defence";
};

export type USE_ENEMY_FATIGUEPayload = {
  effect?: "raise_armour" | "lower_armour";
};

export type CLOSE_RANKSPayload = {
  close: boolean;
};

export type RESPOND_TO_ACTIVATIONPayload = {
  response: "accept" | "cancel" | "reduce";
};

export type CHARGE_UNITPayload = {
  figures: FigureMove[];
};

export type PASS_COMBATPayload = Record<string, never>;

export type REMOVE_CASUALTIESPayload = {
  figure_ids: string[];
  resilience?: number;
  bodyguard_ids?: string[];
};

export type MOVE_UNITPayload = {
  figures: FigureMove[];
  vias?: FigureMove[];
};

export type RESYNCPayload = {
  after_position?: number;
};

export type CommandType = "PING" | "MOVE_TOKEN" | "ACTIVATE_TOKEN" | "START_GAME" | "CHOOSE_TURN_ORDER" | "END_TURN" | "REQUEST_UNDO" | "RESPOND_UNDO_REQUEST" | "ROLL_DICE" | "CLAIM_SEAT" | "RESUME_SEAT" | "ROLL_FIRST_PLAYER" | "DECLARE_UNIT_COUNT" | "REPOSITION_DEPLOYMENT_UNIT" | "RETURN_DEPLOYMENT_UNIT" | "FINISH_DEPLOYMENT" | "DEPLOY_UNIT" | "SUBMIT_RECRUITMENT" | "PLACE_TERRAIN" | "MOVE_TERRAIN" | "DECLINE_TERRAIN" | "CONCEDE" | "ROLL_SAGA_DICE" | "PLACE_SAGA_DIE" | "PLACE_SAGA_DICE" | "TRIGGER_ORDERS_ABILITY" | "END_ORDERS" | "ACTIVATE_UNIT" | "TRIGGER_COMBAT_ABILITY" | "USE_ENEMY_FATIGUE" | "CLOSE_RANKS" | "RESPOND_TO_ACTIVATION" | "CHARGE_UNIT" | "PASS_COMBAT" | "REMOVE_CASUALTIES" | "MOVE_UNIT" | "RESYNC";

export interface CommandEnvelope {
  kind: "COMMAND";
  type: CommandType;
  client_msg_id: string;
  expected_state_version?: number;
  payload: unknown;
}

// Event Payloads

export type PONGPayload = {
  echo: PingPayload;
};

export type HELLOPayload = {
  game_id: string;
  protocol_version: number;
  board: Board;
  tokens: Token[];
  units: Unit[];
  players: Player[];
  rules_module: RulesModule;
  self_player_id: string;
  turn: TurnState;
  initiative: InitiativeState | null;
  undo: UndoState;
};

export type PLAYER_JOINEDPayload = {
  player: Player;
};

export type PLAYER_LEFTPayload = {
  player_id: string;
};

export type INITIATIVE_ROLLEDPayload = {
  initiative: InitiativeState;
};

export type TURN_ORDER_CHOSENPayload = {
  initiative: InitiativeState;
};

export type GAME_STARTEDPayload = {
  turn: TurnState;
  undo: UndoState;
};

export type INITIATIVE_RESETPayload = {
  reason: "player_joined" | "player_left";
};

export type TURN_CHANGEDPayload = {
  turn: TurnState;
  tokens: Token[];
  undo: UndoState;
};

export type TOKEN_MOVEDPayload = {
  token: Token;
  client_msg_id: string;
};

export type TOKEN_ACTIVATEDPayload = {
  token: Token;
  client_msg_id: string;
};

export type UNDO_REQUESTEDPayload = {
  request: UndoRequest;
  undo: UndoState;
};

export type UNDO_APPLIEDPayload = {
  request: UndoRequest;
  token: Token;
  undo: UndoState;
};

export type UNDO_REJECTEDPayload = {
  request: UndoRequest;
  undo: UndoState;
};

export type UNDO_CANCELLEDPayload = {
  reason: "player_left";
  undo: UndoState;
};

export type DICE_ROLLEDPayload = {
  count: number;
  sides: number;
  modifier: number;
  rolls: number[];
  total: number;
  notation: string;
  client_msg_id: string;
};

export type ERRORPayload = {
  message: string;
  code: string;
  client_msg_id?: string;
};

export type TABLE_SNAPSHOTPayload = {
  state_version: number;
  position: number;
  status: TableStatus;
  seats: SeatState[];
  self_seat_id: string | null;
  game: SagaGame | null;
};

export type SEAT_CLAIMEDPayload = {
  seat_id: string;
};

export type SEAT_CREDENTIALPayload = {
  seat_id: string;
  resume_credential: string;
};

export type SEAT_RESUMEDPayload = {
  seat_id: string;
};

export type SEAT_PRESENCEPayload = {
  seat_id: string;
  connected: boolean;
};

export type GAME_PAUSEDPayload = {
  absent_seat_ids: string[];
};

export type GAME_RESUMEDPayload = Record<string, never>;

export type COMMAND_RECEIPTPayload = {
  client_msg_id: string;
  state_version: number;
  positions: number[];
  duplicate: boolean;
};

export type RECRUITMENT_SUBMITTEDPayload = {
  seat_id: string;
  bundles: BundlePurchase[];
  exchange: BundleExchange | null;
  figures: FigureCount[];
};

export type RANDOM_DRAWNPayload = {
  purpose: string;
  sides: number;
  values: number[];
};

export type FIRST_PLAYER_DETERMINEDPayload = {
  first_seat_id: string;
  rolls: number[];
  coin: number | null;
};

export type UNIT_COUNT_DECLAREDPayload = {
  seat_id: string;
  units: number;
};

export type UNIT_REPOSITIONEDPayload = {
  unit: SagaUnit;
};

export type UNIT_RETURNEDPayload = {
  unit_id: string;
};

export type DEPLOYMENT_FINISHEDPayload = {
  seat_id: string;
  unit_ids: string[];
};

export type UNIT_PLACEDPayload = {
  unit: SagaUnit;
};

export type DEPLOYMENT_STAGE_CHANGEDPayload = {
  stage: "first_player" | "terrain" | "declaration" | "first_batch" | "opponent" | "remainder" | "complete";
};

export type PHASE_CHANGEDPayload = {
  phase: SagaPhase;
};

export type TERRAIN_PLACEDPayload = {
  seat_id: string;
  piece: SagaTerrainPiece;
};

export type TERRAIN_MOVEDPayload = {
  seat_id: string;
  piece_id: string;
  x_q: number;
  y_q: number;
};

export type TERRAIN_DECLINEDPayload = {
  seat_id: string;
};

export type SHOOTING_STARTEDPayload = {
  combat: SagaAnyCombat;
};

export type COMBAT_ABILITY_TRIGGEREDPayload = {
  seat_id: string;
  die_id: string;
  ability_id: string;
  dice: number;
  combat: SagaAnyCombat;
};

export type COMBAT_FATIGUE_USEDPayload = {
  seat_id: string;
  unit_id: string;
  combat: SagaAnyCombat;
};

export type COMBAT_PASSEDPayload = {
  seat_id: string;
  combat: SagaAnyCombat;
};

export type ATTACK_ROLLEDPayload = {
  values: number[];
  hits: number;
  combat: SagaAnyCombat;
};

export type DEFENCE_ROLLEDPayload = {
  values: number[];
  cancelled: number;
  combat: SagaAnyCombat;
};

export type CASUALTIES_REMOVEDPayload = {
  unit_id: string;
  figure_ids: string[];
  cause: "shooting" | "melee" | "bodyguards";
};

export type UNIT_DESTROYEDPayload = {
  unit_id: string;
  seat_id: string;
};

export type COMBAT_ENDEDPayload = {
  result: SagaCombatResult | SagaMeleeResult;
};

export type CHARGE_DECLAREDPayload = {
  unit_id: string;
  target_unit_id: string;
  suggested_figures: FigureMove[];
  allowance_q: number;
};

export type UNIT_CHARGEDPayload = {
  unit_id: string;
  target_unit_id: string;
  figures: FigureMove[];
};

export type MELEE_STARTEDPayload = {
  combat: SagaAnyCombat;
};

export type RANKS_DECIDEDPayload = {
  seat_id: string;
  close: boolean;
  combat: SagaAnyCombat;
};

export type MELEE_ROLLEDPayload = {
  side: "attacker" | "defender";
  kind: "attack" | "defence";
  values: number[];
  combat: SagaAnyCombat;
};

export type CASUALTIES_REQUIREDPayload = {
  seat_id: string;
  unit_id: string;
  count: number;
  combat: SagaAnyCombat;
};

export type UNIT_WITHDREWPayload = {
  unit_id: string;
  figures: FigureMove[];
};

export type GAME_ENDEDPayload = {
  result: SagaResult;
};

export type ACTIVATION_RESPONSE_OFFEREDPayload = {
  response: PendingResponse;
};

export type ACTIVATION_ACCEPTEDPayload = {
  unit_id: string;
};

export type ACTIVATION_REDUCEDPayload = {
  unit_id: string;
};

export type ACTIVATION_CANCELLEDPayload = {
  unit_id: string;
  action: SagaActivationAction;
  reason: "fatigue" | "out_of_reach";
};

export type TURN_STARTEDPayload = {
  turn: number;
  seat_id: string;
  dice_to_roll: number;
};

export type TURN_STEP_CHANGEDPayload = {
  step: "roll" | "orders" | "activation";
};

export type SAGA_DICE_RECLAIMEDPayload = {
  seat_id: string;
  die_ids: string[];
};

export type SAGA_DICE_ROLLEDPayload = {
  seat_id: string;
  source: "pregame" | "orders" | "activation_pool";
  dice: {
  id: string;
  value: number;
}[];
};

export type SAGA_DIE_PLACEDPayload = {
  seat_id: string;
  die_id: string;
  ability_id: string;
};

export type ORDERS_ABILITY_TRIGGEREDPayload = {
  seat_id: string;
  die_id: string;
  ability_id: string;
};

export type ORDERS_ENDEDPayload = {
  seat_id: string;
  returned_die_ids: string[];
};

export type UNIT_ACTIVATEDPayload = {
  seat_id: string;
  unit_id: string;
  action: SagaActivationAction;
  die_id: string | null;
  ability_id: string | null;
  grant: FreeGrant | null;
};

export type UNIT_MOVEDPayload = {
  unit_id: string;
  figures: FigureMove[];
  vias: FigureMove[];
};

export type FATIGUE_CHANGEDPayload = {
  unit_id: string;
  fatigue: number;
  reason: "rest" | "repeated_activation" | "dangerous_terrain" | "horse_terrain" | "used_by_enemy" | "unit_destroyed" | "melee" | "resilience";
};

export type ACTIVATION_RESOLVEDPayload = {
  unit_id: string;
  action: SagaActivationAction;
};

export type EventType = "PONG" | "HELLO" | "PLAYER_JOINED" | "PLAYER_LEFT" | "INITIATIVE_ROLLED" | "TURN_ORDER_CHOSEN" | "GAME_STARTED" | "INITIATIVE_RESET" | "TURN_CHANGED" | "TOKEN_MOVED" | "TOKEN_ACTIVATED" | "UNDO_REQUESTED" | "UNDO_APPLIED" | "UNDO_REJECTED" | "UNDO_CANCELLED" | "DICE_ROLLED" | "ERROR" | "TABLE_SNAPSHOT" | "SEAT_CLAIMED" | "SEAT_CREDENTIAL" | "SEAT_RESUMED" | "SEAT_PRESENCE" | "GAME_PAUSED" | "GAME_RESUMED" | "COMMAND_RECEIPT" | "RECRUITMENT_SUBMITTED" | "RANDOM_DRAWN" | "FIRST_PLAYER_DETERMINED" | "UNIT_COUNT_DECLARED" | "UNIT_REPOSITIONED" | "UNIT_RETURNED" | "DEPLOYMENT_FINISHED" | "UNIT_PLACED" | "DEPLOYMENT_STAGE_CHANGED" | "PHASE_CHANGED" | "TERRAIN_PLACED" | "TERRAIN_MOVED" | "TERRAIN_DECLINED" | "SHOOTING_STARTED" | "COMBAT_ABILITY_TRIGGERED" | "COMBAT_FATIGUE_USED" | "COMBAT_PASSED" | "ATTACK_ROLLED" | "DEFENCE_ROLLED" | "CASUALTIES_REMOVED" | "UNIT_DESTROYED" | "COMBAT_ENDED" | "CHARGE_DECLARED" | "UNIT_CHARGED" | "MELEE_STARTED" | "RANKS_DECIDED" | "MELEE_ROLLED" | "CASUALTIES_REQUIRED" | "UNIT_WITHDREW" | "GAME_ENDED" | "ACTIVATION_RESPONSE_OFFERED" | "ACTIVATION_ACCEPTED" | "ACTIVATION_REDUCED" | "ACTIVATION_CANCELLED" | "TURN_STARTED" | "TURN_STEP_CHANGED" | "SAGA_DICE_RECLAIMED" | "SAGA_DICE_ROLLED" | "SAGA_DIE_PLACED" | "ORDERS_ABILITY_TRIGGERED" | "ORDERS_ENDED" | "UNIT_ACTIVATED" | "UNIT_MOVED" | "FATIGUE_CHANGED" | "ACTIVATION_RESOLVED";

export interface EventEnvelope {
  kind: "EVENT";
  type: EventType;
  seq: number;
  server_time: string;
  actor_player_id?: string;
  position?: number;
  state_version?: number;
  payload: unknown;
}
