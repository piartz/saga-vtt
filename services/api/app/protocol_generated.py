"""
AUTO-GENERATED FILE - DO NOT EDIT

This file is generated from schemas/protocol.json
Run 'poetry run python tools/generate_types.py' to regenerate
"""

from typing import Any, Dict, List, Literal, NotRequired, TypedDict

PROTOCOL_VERSION = 2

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

class SagaGame(TypedDict):
    pack_id: str
    pack_version: str
    points: int
    phase: Literal["recruitment", "deployment"]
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

class SUBMIT_RECRUITMENTPayload(TypedDict):
    bundles: List[BundlePurchase]
    exchange: BundleExchange | None

class RESYNCPayload(TypedDict):
    after_position: NotRequired[int]

CommandType = Literal["PING", "MOVE_TOKEN", "ACTIVATE_TOKEN", "START_GAME", "CHOOSE_TURN_ORDER", "END_TURN", "REQUEST_UNDO", "RESPOND_UNDO_REQUEST", "ROLL_DICE", "CLAIM_SEAT", "RESUME_SEAT", "SUBMIT_RECRUITMENT", "RESYNC"]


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

class PHASE_CHANGEDPayload(TypedDict):
    phase: Literal["recruitment", "deployment"]

EventType = Literal["PONG", "HELLO", "PLAYER_JOINED", "PLAYER_LEFT", "INITIATIVE_ROLLED", "TURN_ORDER_CHOSEN", "GAME_STARTED", "INITIATIVE_RESET", "TURN_CHANGED", "TOKEN_MOVED", "TOKEN_ACTIVATED", "UNDO_REQUESTED", "UNDO_APPLIED", "UNDO_REJECTED", "UNDO_CANCELLED", "DICE_ROLLED", "ERROR", "TABLE_SNAPSHOT", "SEAT_CLAIMED", "SEAT_CREDENTIAL", "SEAT_RESUMED", "SEAT_PRESENCE", "GAME_PAUSED", "GAME_RESUMED", "COMMAND_RECEIPT", "RECRUITMENT_SUBMITTED", "PHASE_CHANGED"]


# The protocol schema itself, for runtime validation.
PROTOCOL_SCHEMA: Dict[str, Any] = {
    "$schema": "http://json-schema.org/draft-07/schema#",
    "$id": "https://saga-vtt.dev/schemas/protocol.json",
    "title": "Saga VTT Protocol Schema",
    "description": "Single source of truth for all WebSocket commands and events",
    "protocol_version": 2,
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
        "SagaGame": {
            "type": "object",
            "required": [
                "pack_id",
                "pack_version",
                "points",
                "phase",
                "pools"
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
                    "type": "string",
                    "enum": [
                        "recruitment",
                        "deployment"
                    ]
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
        "PHASE_CHANGED": {
            "payload": {
                "type": "object",
                "required": [
                    "phase"
                ],
                "properties": {
                    "phase": {
                        "type": "string",
                        "enum": [
                            "recruitment",
                            "deployment"
                        ]
                    }
                },
                "additionalProperties": False
            }
        }
    }
}
