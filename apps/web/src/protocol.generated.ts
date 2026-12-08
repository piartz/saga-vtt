/**
 * AUTO-GENERATED FILE - DO NOT EDIT
 *
 * This file is generated from schemas/protocol.json
 * Run 'pnpm generate-types' to regenerate
 */

export const PROTOCOL_VERSION = 4;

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
  stage: "first_player" | "declaration" | "first_batch" | "opponent" | "remainder" | "complete";
  first_seat_id: string | null;
  active_seat_id: string | null;
  declared_units: number | null;
  first_player_rolls: number[];
  first_player_coin: number | null;
  editable_unit_ids: string[];
  zones: DeploymentZone[];
}

export interface SagaGame {
  pack_id: string;
  pack_version: string;
  points: number;
  phase: "recruitment" | "deployment" | "ready";
  board: SagaBoard;
  deployment: SagaDeployment;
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

export type RESYNCPayload = {
  after_position?: number;
};

export type CommandType = "PING" | "MOVE_TOKEN" | "ACTIVATE_TOKEN" | "START_GAME" | "CHOOSE_TURN_ORDER" | "END_TURN" | "REQUEST_UNDO" | "RESPOND_UNDO_REQUEST" | "ROLL_DICE" | "CLAIM_SEAT" | "RESUME_SEAT" | "ROLL_FIRST_PLAYER" | "DECLARE_UNIT_COUNT" | "REPOSITION_DEPLOYMENT_UNIT" | "RETURN_DEPLOYMENT_UNIT" | "FINISH_DEPLOYMENT" | "DEPLOY_UNIT" | "SUBMIT_RECRUITMENT" | "RESYNC";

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
  stage: "first_player" | "declaration" | "first_batch" | "opponent" | "remainder" | "complete";
};

export type PHASE_CHANGEDPayload = {
  phase: "recruitment" | "deployment" | "ready";
};

export type EventType = "PONG" | "HELLO" | "PLAYER_JOINED" | "PLAYER_LEFT" | "INITIATIVE_ROLLED" | "TURN_ORDER_CHOSEN" | "GAME_STARTED" | "INITIATIVE_RESET" | "TURN_CHANGED" | "TOKEN_MOVED" | "TOKEN_ACTIVATED" | "UNDO_REQUESTED" | "UNDO_APPLIED" | "UNDO_REJECTED" | "UNDO_CANCELLED" | "DICE_ROLLED" | "ERROR" | "TABLE_SNAPSHOT" | "SEAT_CLAIMED" | "SEAT_CREDENTIAL" | "SEAT_RESUMED" | "SEAT_PRESENCE" | "GAME_PAUSED" | "GAME_RESUMED" | "COMMAND_RECEIPT" | "RECRUITMENT_SUBMITTED" | "RANDOM_DRAWN" | "FIRST_PLAYER_DETERMINED" | "UNIT_COUNT_DECLARED" | "UNIT_REPOSITIONED" | "UNIT_RETURNED" | "DEPLOYMENT_FINISHED" | "UNIT_PLACED" | "DEPLOYMENT_STAGE_CHANGED" | "PHASE_CHANGED";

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
