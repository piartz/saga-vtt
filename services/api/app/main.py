from __future__ import annotations

import json
import secrets
from typing import Any, Dict

from fastapi import Body, FastAPI, Header, HTTPException, WebSocket, WebSocketDisconnect
from fastapi.middleware.cors import CORSMiddleware

from app.commands import Emit, connection_closed, connection_opened, dispatch_message
from app.rooms import (
    BOARD_HEIGHT_MM,
    BOARD_WIDTH_MM,
    PROTOCOL_VERSION,
    ROOMS,
    GameMode,
    GameRoom,
    active_lobby_rooms_snapshot,
    create_room,
    make_event,
    room_by_creator_client_id,
    room_rules_module_snapshot,
    room_units_snapshot,
    utc_now_iso,
)
from app.rooms import validate_unit_state as validate_unit_state  # re-exported for callers
from app.protocol_generated import Player as PlayerState
from app.rules.packs import available_packs, load_pack, pack_snapshot
from app.rules.saga import GameConfig, saga_engine
from app.rules import (
    DEFAULT_RULES_MODULE_ID,
    RulesModule,
    RulesModuleManifest,
    get_rules_module,
    list_rules_modules,
    require_rules_module,
)


def selected_rules_module_from_body(body: Any) -> RulesModule:
    if body is None:
        return require_rules_module(DEFAULT_RULES_MODULE_ID)
    if not isinstance(body, dict):
        raise HTTPException(status_code=400, detail="POST /games body must be an object.")

    module_id = body.get("rules_module_id", DEFAULT_RULES_MODULE_ID)
    if not isinstance(module_id, str) or not module_id.strip():
        raise HTTPException(status_code=400, detail="rules_module_id must be a non-empty string.")

    try:
        return require_rules_module(module_id.strip())
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


app = FastAPI(title="Skirmish VTT API", version="0.1.0")

# Dev-friendly CORS for local frontend
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173", "http://127.0.0.1:5173"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.get("/health")
def health() -> Dict[str, str]:
    return {"status": "ok", "time": utc_now_iso()}


@app.get("/rules/modules")
def rules_modules() -> Dict[str, Any]:
    return {"modules": [module.snapshot() for module in list_rules_modules()]}


@app.get("/rules/modules/{module_id}")
def rules_module_manifest(module_id: str) -> RulesModuleManifest:
    module = get_rules_module(module_id)
    if module is None:
        raise HTTPException(status_code=404, detail=f"Unknown rules module '{module_id}'.")
    return module.manifest()


@app.get("/rules/packs")
def rules_packs() -> Dict[str, Any]:
    packs = [load_pack(pack_id, version).manifest for pack_id, version in available_packs()]
    return {
        "packs": [
            {"id": m.id, "version": m.version, "name": m.name, "status": m.status} for m in packs
        ]
    }


@app.get("/rules/packs/{pack_id}/{version}")
def rules_pack(pack_id: str, version: str) -> Dict[str, Any]:
    if (pack_id, version) not in available_packs():
        raise HTTPException(status_code=404, detail=f"Unknown pack '{pack_id}/{version}'.")
    return pack_snapshot(load_pack(pack_id, version))


def selected_game_kind_from_body(body: Any) -> tuple[GameMode, GameConfig | None]:
    """``mode: "saga"`` starts an enforced SAGA game; anything else is today's sandbox."""
    if not isinstance(body, dict) or body.get("mode", "sandbox") == "sandbox":
        return "sandbox", None
    if body.get("mode") != "saga":
        raise HTTPException(status_code=400, detail="mode must be 'sandbox' or 'saga'.")
    points = body.get("points", GameConfig().points)
    if isinstance(points, bool) or not isinstance(points, int) or not 4 <= points <= 8:
        raise HTTPException(status_code=400, detail="points must be an integer from 4 to 8.")
    return "enforced", GameConfig(points=points)


@app.post("/games")
def create_game(
    body: Dict[str, Any] | None = Body(default=None),
    x_client_id: str | None = Header(default=None),
) -> Dict[str, Any]:
    rules_module = selected_rules_module_from_body(body)
    mode, saga_config = selected_game_kind_from_body(body)
    creator_client_id = x_client_id.strip() if isinstance(x_client_id, str) and x_client_id.strip() else None
    if creator_client_id is not None:
        existing_room = room_by_creator_client_id(creator_client_id, mode)
        if existing_room is not None:
            return {
                "game_id": existing_room.game_id,
                "mode": existing_room.mode,
                "protocol_version": PROTOCOL_VERSION,
                "board": {"width_mm": BOARD_WIDTH_MM, "height_mm": BOARD_HEIGHT_MM},
                "tokens": list(existing_room.tokens.values()),
                "units": room_units_snapshot(existing_room),
                "rules_module": room_rules_module_snapshot(existing_room),
                "created": False,
            }

    while True:
        game_id = secrets.token_hex(4)
        if game_id not in ROOMS:
            break

    engine = saga_engine(game_id, saga_config) if saga_config is not None else None
    room = create_room(
        game_id,
        creator_client_id=creator_client_id,
        rules_module=rules_module,
        mode=mode,
        engine=engine,
    )
    return {
        "game_id": game_id,
        "mode": room.mode,
        "protocol_version": PROTOCOL_VERSION,
        "board": {"width_mm": BOARD_WIDTH_MM, "height_mm": BOARD_HEIGHT_MM},
        "tokens": list(room.tokens.values()),
        "units": room_units_snapshot(room),
        "rules_module": room_rules_module_snapshot(room),
        "created": True,
    }


@app.get("/rooms")
def list_active_rooms() -> Dict[str, Any]:
    return {"rooms": active_lobby_rooms_snapshot()}


async def deliver(room: GameRoom, ws: WebSocket, emits: list[Emit]) -> None:
    """Build and send each emitted event in order, so seq follows send order."""
    for emit in emits:
        event = make_event(room, emit.event_type, emit.payload, emit.actor_player_id)
        if emit.cursor is not None:
            event["position"], event["state_version"] = emit.cursor
        if emit.audience == "sender":
            await ws.send_text(json.dumps(event))
        elif emit.audience == "others":
            await room.broadcast(event, exclude_ws=ws)
        else:
            await room.broadcast(event)


async def handle_text(room: GameRoom, ws: WebSocket, player_id: str, text: str) -> None:
    """Run one message as the room's only writer, then send its events before releasing."""
    async with room.lock:
        await deliver(room, ws, dispatch_message(room, player_id, text))


async def leave_room(room: GameRoom, ws: WebSocket, player: PlayerState) -> None:
    async with room.lock:
        seat_id = room.connections.seat_of(player["id"])
        disconnected_player = room.connections.remove(ws)
        if disconnected_player is not None:
            await deliver(room, ws, connection_closed(room, disconnected_player, seat_id))
        # Sandbox rooms end with their last connection; enforced games wait for their seats.
        if (
            room.mode == "sandbox"
            and not room.connections.has_any()
            and ROOMS.get(room.game_id) is room
        ):
            ROOMS.pop(room.game_id, None)


PROTOCOL_MISMATCH_CLOSE_CODE = 4400


def protocol_mismatch(requested: str | None) -> dict[str, Any] | None:
    """The ERROR to send a client that asked for another protocol version, if it did.

    Clients pass ``?protocol_version=N`` on the websocket URL. Omitting it is still accepted.
    """
    if requested is None or requested == str(PROTOCOL_VERSION):
        return None
    return {
        "kind": "EVENT",
        "type": "ERROR",
        "seq": 0,
        "server_time": utc_now_iso(),
        "payload": {
            "message": (
                f"Protocol version {requested} is not supported; this server speaks "
                f"version {PROTOCOL_VERSION}. Reload the client."
            ),
            "code": "protocol_version_mismatch",
        },
    }


@app.websocket("/games/{game_id}/ws")
async def game_ws(ws: WebSocket, game_id: str) -> None:
    await ws.accept()
    mismatch = protocol_mismatch(ws.query_params.get("protocol_version"))
    if mismatch is not None:
        await ws.send_text(json.dumps(mismatch))
        await ws.close(code=PROTOCOL_MISMATCH_CLOSE_CODE)
        return
    room: GameRoom | None = None
    player: PlayerState | None = None

    try:
        while room is None:
            candidate = ROOMS.get(game_id) or create_room(game_id)
            async with candidate.lock:
                # The room may have been removed while this connection waited for its lock.
                if ROOMS.get(game_id) is not candidate:
                    continue
                room, player = candidate, candidate.connections.add(ws)
                await deliver(room, ws, connection_opened(room, player))
        assert player is not None
        while True:
            message = await ws.receive_text()
            await handle_text(room, ws, player["id"], message)
    except WebSocketDisconnect:
        pass
    finally:
        if room is not None and player is not None:
            await leave_room(room, ws, player)
