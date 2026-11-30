# Protocol (Commands & Events)

This is the current MVP protocol implemented by the API/web app.

## HTTP endpoints

### `POST /games`
- Optional JSON body:
  - `rules_module_id` (`string`, defaults to `saga-core`)
- Creates a room and returns:
  - `game_id`
  - `protocol_version`
  - `board`
  - `tokens`
  - `units`
  - `rules_module`
  - `created` (`true` when a new room was created, `false` when an existing room was returned)
- Optional header: `X-Client-Id`
  - If provided, the server enforces one created room per client id.
  - Repeated `POST /games` calls with the same `X-Client-Id` return the same room.

### `GET /rules/modules`
- Returns registered rules modules:
  - `modules[]` with:
    - `id`
    - `name`
    - `version`

### `GET /rules/modules/{module_id}`
- Returns a rules module manifest:
  - `id`
  - `name`
  - `version`
  - `unit_types[]`
  - `terrain_traits[]`
  - `ability_timings[]`
  - `scenarios[]`
- Current manifests are passive metadata only. They do not change command legality yet.

### `GET /rooms`
- Returns active rooms (rooms with at least one connected websocket player):
  - `rooms[]` with:
    - `game_id`
    - `player_count`
    - `phase`
    - `round`
    - `rules_module`

## Envelope (WebSocket)

### Command
```json
{
  "kind": "COMMAND",
  "type": "PING",
  "client_msg_id": "uuid",
  "payload": {
    "client_time": "2026-05-03T21:20:00Z"
  }
}
```

### Event
```json
{
  "kind": "EVENT",
  "type": "PONG",
  "seq": 12,
  "server_time": "2026-02-26T12:34:56Z",
  "actor_player_id": "a1b2c3",
  "payload": {
    "echo": {
      "client_time": "2026-05-03T21:20:00Z"
    }
  }
}
```

`actor_player_id` is optional and present when an event is attributable to a specific connected player.

## MVP command/event types

### Connection lifecycle / presence
- Server assigns an ephemeral player identity per websocket connection.
- `HELLO.payload` includes:
  - `game_id`
  - `protocol_version`
  - `board`
  - `tokens`
  - `units`
  - `players` (connected players snapshot)
  - `rules_module`
  - `self_player_id` (the current websocket player's id)
  - `initiative` (nullable; see turn order flow below)
  - `undo` (current undo state snapshot for the running turn)
- `PLAYER_JOINED`:
  - emitted to existing room clients when a new client connects
  - payload: `player`
  - includes `actor_player_id` of the joining player
- `PLAYER_LEFT`:
  - emitted to remaining room clients when a client disconnects
  - payload: `player_id`
  - includes `actor_player_id` of the leaving player

### Turn structure
- `HELLO.payload.turn` includes:
  - `phase` (`lobby` or `running`)
  - `round` (integer, starts at `0` in lobby)
  - `active_player_id` (`string` or `null`)
- `START_GAME` → `INITIATIVE_ROLLED`
  - currently requires exactly 2 connected players
  - rolls each player's initiative (d20, re-roll ties)
  - stores initiative winner/loser and waits for winner's choice
- `CHOOSE_TURN_ORDER` → `TURN_ORDER_CHOSEN` then `GAME_STARTED`
  - payload: `{ "choice": "FIRST" | "SECOND" }`
  - only initiative winner can choose
  - `TURN_ORDER_CHOSEN.payload.initiative` includes winner choice and resulting first/second player ids
  - `GAME_STARTED.payload.turn` contains running turn snapshot after choice
- `END_TURN` → `TURN_CHANGED`
  - allowed only for the current active player
  - advances active player to the next connected player
  - increments `round` when the active player wraps to the start of the order
  - `TURN_CHANGED.payload.turn` contains the updated turn snapshot
- `INITIATIVE_RESET`
  - emitted if initiative is invalidated in lobby (for example player joins/leaves before choice)
  - payload includes `reason` (`player_joined` or `player_left`)

### Connectivity
- `PING` → `PONG`
  - `PING.payload` supports optional `client_time` (`string`)
  - `PONG.payload.echo` mirrors that optional `client_time`
  - `PONG` includes `actor_player_id` of the player who sent the `PING`

### Board interactions
- `MOVE_TOKEN` → `TOKEN_MOVED`
- `ACTIVATE_TOKEN` → `TOKEN_ACTIVATED`
- `REQUEST_UNDO` → `UNDO_REQUESTED`
- `RESPOND_UNDO_REQUEST` → (`UNDO_APPLIED` | `UNDO_REJECTED`)
- while `phase = running`, only active player may issue `MOVE_TOKEN`
- while `phase = running`, only active player may issue `ACTIVATE_TOKEN`
- while an undo request is pending, board/turn actions are blocked until opponent responds
- Server validates:
  - payload shape and token id
  - integer mm coordinates
  - board bounds (respecting token radius)
  - activation type (`move`, `charge`, `shoot`, `rest`)
- each `ACTIVATE_TOKEN` increments token activation count for the current turn and updates last activation type
- `ACTIVATE_TOKEN` with `activation_type = rest` is only valid when token activation count for the turn is `0`
- at each `END_TURN`, all token activations are cleared in the server state
  - `TURN_CHANGED.payload.tokens` contains the post-reset token snapshot
- `TOKEN_MOVED.payload`:
  - `token`
  - `client_msg_id`
- `TOKEN_MOVED` includes `actor_player_id` of the player who sent `MOVE_TOKEN`
- `TOKEN_ACTIVATED.payload`:
  - `token`
  - `client_msg_id`
- `TOKEN_ACTIVATED` includes `actor_player_id` of the player who sent `ACTIVATE_TOKEN`
- token snapshots in `HELLO`, `TOKEN_MOVED`, `TOKEN_ACTIVATED`, and `TURN_CHANGED.payload.tokens` use:
  - `id`
  - `label`
  - `x_mm`
  - `y_mm`
  - `r_mm`
  - `activation_count_this_turn`
  - `last_activation_type`
- undo rules:
  - only board actions (`MOVE_TOKEN`, `ACTIVATE_TOKEN`) are undoable
  - undo request targets the latest undoable action made by the active player in the current turn
  - exactly one undo request is allowed per player turn
  - opponent must accept the request for state rollback to happen
  - `UNDO_REQUESTED.payload` includes:
    - `request` (`requester_player_id`, `responder_player_id`, `action_type`, `token_id`)
    - `undo` (updated undo snapshot)
  - `UNDO_APPLIED.payload` includes:
    - `request`
    - `token` (authoritative reverted token snapshot)
    - `undo` (updated undo snapshot)
  - `UNDO_REJECTED.payload` includes:
    - `request`
    - `undo` (updated undo snapshot)
  - `UNDO_CANCELLED` can be emitted if pending undo is invalidated by disconnect (`reason = player_left`)

### Dice
- `ROLL_DICE` → `DICE_ROLLED`
- while `phase = running`, only active player may issue `ROLL_DICE`
  - server-side RNG using `secrets`
  - validated payload fields:
    - `count` integer in `[1, 20]`
    - `sides` integer in `[2, 1000]`
    - optional `modifier` integer in `[-1000, 1000]` (default `0`)
  - `DICE_ROLLED.payload`:
    - `count`
    - `sides`
    - `modifier`
    - `rolls` (array of individual die values)
    - `total` (`sum(rolls) + modifier`)
    - `notation` (for example `3d6+1`)
    - `client_msg_id`
  - `DICE_ROLLED` includes `actor_player_id` of the player who sent `ROLL_DICE`

### Room lifecycle (later)
- explicit lobby commands (`JOIN_GAME`, `LEAVE_GAME`) once auth/identity is added

## Enforced rooms (server-side only)

Rooms have a fixed mode (ADR 0003). Every room a client can create today is a `sandbox` room and uses only the messages above. `enforced` rooms exist on the server and in tests, but nothing lets a client create one yet. The messages below apply only there (ADR 0001, P01.2).

### Seats and presence
- Each enforced game has two fixed seats, `seat-1` and `seat-2`; seat order never follows connection order.
- On connect, the client gets `HELLO` and then a private `TABLE_SNAPSHOT`:
  - `status`: `seating` (a seat is free), `active` (both seats claimed), or `paused` (a claimed seat has no connection)
  - `seats[]`: `seat_id`, `claimed`, `connected`
  - `self_seat_id`: always `null` on connect; every connection starts as a spectator
- `CLAIM_SEAT { seat_id }` → `SEAT_CLAIMED { seat_id }` to the room, then a private `SEAT_CREDENTIAL { seat_id, resume_credential }`.
  - The credential is 256 random bits, URL-safe base64. Keep it private and never put it in a URL. The server keeps only a hash, and the credential never appears in snapshots, domain events, or other clients' messages.
  - Claiming the second seat makes the table `active`.
- `RESUME_SEAT { resume_credential }` binds a new connection to the seat that credential belongs to.
  - The client gets a private `SEAT_RESUMED { seat_id }`.
  - If the seat had no connection, the room gets `SEAT_PRESENCE { seat_id, connected: true }`, and `GAME_RESUMED {}` once every claimed seat is connected again.
  - Several connections may hold one seat. They act as that seat and cannot create extra turns.
- A connection that already holds a seat cannot claim or resume another one.
- When a seat loses its last connection, the room gets `SEAT_PRESENCE { seat_id, connected: false }`. If the table was `active`, it also gets `GAME_PAUSED { absent_seat_ids }`.
- Enforced rooms are kept when their last connection leaves; sandbox rooms are still removed.

### Commands in enforced rooms
- `PING` works as in sandbox rooms.
- `MOVE_TOKEN`, `ACTIVATE_TOKEN`, `ROLL_DICE`, `REQUEST_UNDO`, and `RESPOND_UNDO_REQUEST` are refused with `ERROR` ("… is only available in sandbox games.").
- Every other command is a gameplay command for the room's rules runtime. It is refused in these cases:
  - from a spectator;
  - while the table is `seating` or `paused`.
- An accepted gameplay command's domain events go to the whole room, with `actor_player_id` set to the seat ID. A rejection is a private `ERROR` with a message. Typed error codes arrive in P01.4.
- `SEAT_CLAIMED`, `GAME_PAUSED`, and `GAME_RESUMED` are domain events: they advance the game's state version. Presence notices (`SEAT_PRESENCE`, `PLAYER_JOINED`, `PLAYER_LEFT`) and private replies do not.

## Versioning
When you introduce breaking changes:
- bump a `protocol_version` constant
- include it in the initial `HELLO` event
