# Protocol (Commands & Events)

This is the current MVP protocol implemented by the API/web app.

## HTTP endpoints

### `POST /games`
- Optional JSON body:
  - `rules_module_id` (`string`, defaults to `saga-core`)
  - `mode`: `sandbox` (default) or `saga`. `saga` creates an enforced room running the SAGA rules on the generic pack (development MVP, see `rules-roadmap/mvp-plan.md`)
  - `points` (`integer` 4..8, default 6; `saga` only)
- Creates a room and returns:
  - `game_id`
  - `protocol_version`
  - `board`
  - `tokens`
  - `units`
  - `rules_module`
  - `mode` (`sandbox` or `enforced`)
  - `created` (`true` when a new room was created, `false` when an existing room was returned)
- Optional header: `X-Client-Id`
  - If provided, the server enforces one created room per client id.
  - Repeated `POST /games` calls with the same `X-Client-Id` and mode return the same room.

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

### `GET /rules/packs`
- Lists content packs: `packs[]` with `id`, `version`, `name`, `status` (`draft`/`released`).

### `GET /rules/packs/{pack_id}/{version}`
- Returns a pack for roster preview:
  - `pack`, `profiles`, `equipment`, `special_rules`: the definitions;
  - `loadouts[]`, derived from the base profiles: Armour against melee and shooting, Aggression as exact fractions such as `"1/3"`, ranged range, special rule IDs, and a `breakdown` of applied modifiers;
  - `capabilities` (`missing`/`preview`/`enforced`);
  - `readiness`: `preview_ready`, `enforced_ready`, `unenforced_capabilities`, `open_content_gates`.
- Unknown pack or version: `404`.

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

### Validation
Every incoming message is checked before any handler runs, in every room. The first problem found is returned as a private `ERROR`:
- The message must be JSON (`Invalid JSON`), and it must be an object (`Envelope must be a JSON object.`).
- Allowed envelope fields are `kind`, `type`, `payload`, `client_msg_id`, and `expected_state_version`; any other field is refused.
  - `kind` must be `COMMAND`.
  - `type` must be a non-empty string.
  - `client_msg_id`, if present, must be a string.
  - `expected_state_version`, if present, must be a non-negative integer.
  - `payload`, if present, must be an object; a missing payload means `{}`.
- Payloads of commands defined in `schemas/protocol.json` must match their schema: types, required and unknown fields, enums, and bounds. Booleans are never integers. Errors read like `Invalid ROLL_DICE: payload.count must be at least 1.`
- Errors echo the command's `client_msg_id` when there is one. They no longer include the offending message as `received`.
- In sandbox rooms an unknown `type` gets `Unknown command <TYPE>`. In enforced rooms, commands outside the schema go to the rules runtime, which validates its own payloads.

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

## Enforced rooms

Rooms have a fixed mode (ADR 0003). `POST /games {"mode":"saga"}` creates an enforced SAGA game. The default remains `sandbox`. The messages below apply to enforced rooms (ADR 0001).

### Seats and presence
- Each enforced game has two fixed seats, `seat-1` and `seat-2`; seat order never follows connection order.
- On connect, the client gets `HELLO` and then a private `TABLE_SNAPSHOT`:
  - `state_version` and `position`: the game's state version and domain event cursor at the time of the snapshot
  - `status`: `seating` (a seat is free), `active` (both seats claimed), or `paused` (a claimed seat has no connection)
  - `seats[]`: `seat_id`, `claimed`, `connected`
  - `self_seat_id`: always `null` on connect (every connection starts as a spectator); in a `RESYNC` reply, the caller's seat
  - `game`: in SAGA rooms, `pack_id`, `pack_version`, `points`, `phase` (`recruitment`/`deployment`/`pregame`/`battle`), `pools[]` (`seat_id`, nonzero `figures[]` of `profile_id`/`count`), `board`, `deployment`, `turn`, `battle_board`, `dice[]`, and `units[]`; `null` for other rules runtimes. See SAGA deployment and SAGA turns below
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
- Gameplay command envelopes must carry, next to `client_msg_id`:
  - `client_msg_id`: a non-empty string, the dedupe key for that seat;
  - `expected_state_version`: the integer `state_version` the client decided against.

  ```json
  {"kind": "COMMAND", "type": "...", "client_msg_id": "uuid", "expected_state_version": 7, "payload": {}}
  ```
- The server checks, in order:
  1. A command with the same seat, `client_msg_id`, type, and payload as an accepted one gets its original receipt again (`COMMAND_RECEIPT` with `duplicate: true`). Nothing is re-run and no dice are redrawn. This happens before the version check, so retrying after a lost reply is safe.
  2. The same `client_msg_id` with a different type or payload is refused.
  3. An `expected_state_version` that is not the current version is refused ("Expected state version N, but the game is at M."). Of two commands decided against the same version, only the first applies.
- An accepted gameplay command's domain events go to the whole room, with `actor_player_id` set to the seat ID when attributable, followed by a private `COMMAND_RECEIPT { client_msg_id, state_version, positions, duplicate: false }` to the sender. A rejection is a private `ERROR` with `code`, `message`, and the command's `client_msg_id`.
- **Domain events** carry two extra envelope fields:
  - `position`: the 1-based domain event cursor, contiguous per game;
  - `state_version`: of the commit that wrote the event; one command's events share a commit.

  Private replies and presence notices have neither, so other clients' private traffic never looks like a gap. Clients detect missed events from `position`, not from `seq` (which still counts every event sent, including private ones).
- **Domain event types:** `SEAT_CLAIMED`, `GAME_PAUSED`, `GAME_RESUMED`, the rules runtime's events, and `RANDOM_DRAWN { purpose, sides, values }`. The server records a `RANDOM_DRAWN` whenever the rules ask for randomness. Presence notices (`SEAT_PRESENCE`, `PLAYER_JOINED`, `PLAYER_LEFT`) and private replies are not domain events.
- `RESYNC { after_position? }` (any connection): the server privately resends every domain event after `after_position` (default `0`), with its cursor, then sends a current `TABLE_SNAPSHOT` whose `self_seat_id` is the caller's seat. Use it after a gap in `position` or on reconnect. An `after_position` beyond the stream head is refused.
- `SUBMIT_RECRUITMENT { bundles: [{profile_id, points}], exchange: {give, take} | null }` (SAGA runtime, setup): spend exactly the game's points on whole bundles, with at most one half-bundle exchange; once per seat. The room gets `RECRUITMENT_SUBMITTED { seat_id, bundles, exchange, figures: [{profile_id, count}] }` (Warlord included), and `PHASE_CHANGED { phase: "deployment" }` when the second seat recruits. Refusals: `invalid_recruitment`, `already_recruited`, `wrong_phase`.
- **Ordering:** commands in one room run one at a time, and each command's events are sent before the next command starts, so every client receives domain events in `position` order.

### SAGA deployment (MVP M2)

Protocol v3 uses distinct `x_q`/`y_q`/`radius_q` fields for SAGA figures: 1 q = 0.1 mm, 1 inch = 254 q. The `board` projection reports `coordinate_system: "q"`, `width_q: 12192`, `height_q: 9144`, `q_per_inch: 254`, `foot_radius_q`, and `mounted_radius_q`. Sandbox token mm fields remain as before.

All deployment commands require an active table, seated actor, dedupe ID, and expected version:

- `ROLL_FIRST_PLAYER {}`: either seat, after recruitment and before first player is determined. Produces `RANDOM_DRAWN {purpose:"clash.first_player", sides:6, values:[a,b]}`. A tie adds one `clash.first_player_tie` draw with two sides, prebound 1 = seat-1, 2 = seat-2. Then `FIRST_PLAYER_DETERMINED {first_seat_id, rolls, coin}` (`coin` null without a tie).
- Terrain setup (stage `terrain`, MVP M4) follows the first-player roll; see SAGA terrain below.
- `DECLARE_UNIT_COUNT {units}`: first player declares a feasible final N including Warlord (integer 1..25); produces `UNIT_COUNT_DECLARED {seat_id, units}`. Sizes/loadouts of future units remain undecided.
- `DEPLOY_UNIT {loadout_id, figures:[{x_q,y_q}]}`: place a provisional unit in the current batch, producing `UNIT_PLACED {unit}`. The server validates profile/loadout, legal size, available owned figures, and assigns IDs/radii. The unit contains `id`, `seat_id`, `profile_id`, `loadout_id`, `original_count`, `fatigue`, `activations_this_turn`, `move_charge_shoot_this_turn` (all 0 at deployment), and `figures:[{id,x_q,y_q,radius_q}]`. It consumes pool figures and adds its ID to `game.deployment.editable_unit_ids`. Placement never advances the deployment stage.
- `REPOSITION_DEPLOYMENT_UNIT {unit_id, figures:[{x_q,y_q}]}`: replace every position of an editable unit, preserving its figure IDs, count, profile, loadout, ownership and radii. Produces `UNIT_REPOSITIONED {unit}`. The web client captures the version at pointer-down so another connection cannot silently overwrite a gesture's starting state.
- `RETURN_DEPLOYMENT_UNIT {unit_id}`: remove an editable unit and return its exact figure IDs to the recruitment pool, producing `UNIT_RETURNED {unit_id}`. A newly formed unit always gets a new unit ID; figure identities remain stable.
- `FINISH_DEPLOYMENT {}`: validate and lock the current batch, then hand control to the opponent or complete deployment. The first batch must have exactly ceil(N/2) units including Warlord and leave a legal partition for exactly the remaining N units. Opponent-all and remainder steps require every remaining figure to be placed. The server checks whole footprints/zones, overlaps against every other base, VS connectivity (gaps base edge to base edge), a reference figure whose circle of radius S (M mounted) centred on it wholly contains every base (I03), and that no figure stands in another unit's impassable gap (between two of its figures at most S apart, M when that unit is mounted). A connected graph supplies a valid ordered-placement traversal, so rearrangement is not constrained by the original array order. Success emits `DEPLOYMENT_FINISHED {seat_id, unit_ids}`, clears editable IDs, then emits `DEPLOYMENT_STAGE_CHANGED {stage}`. The final finish also emits `PHASE_CHANGED {phase:"pregame"}` and `TURN_STARTED {turn:0, seat_id:<second player>, dice_to_roll:3}` in that same transaction.

Only the active deploying seat can place/edit/return/finish. Only IDs in the current editable list can be changed. Finished batches, including the first player's opening batch when they return for their final step, remain locked. Temporarily invalid geometry or grouping is allowed in a shared draft while rearranging; legal unit sizes and owned pool identities are always enforced. Finish rejects the entire handoff if any condition fails and leaves the draft available for correction. Browser colours/cohesion guides are advisory previews; the server decides legality.

Clash sequence remains first player ceil(N/2) including Warlord → opponent's entire pool → first player's remainder. There is no automatic handoff on placing the last unit. Completing deployment starts the pregame dice (see SAGA turns).

`game.deployment` reports `method: "A"`, `stage` (`first_player`/`terrain`/`declaration`/`first_batch`/`opponent`/`remainder`/`complete`), `terrain_final_offer`, nullable `first_seat_id`/`active_seat_id`/`declared_units`, `first_player_rolls`, nullable `first_player_coin`, `editable_unit_ids`, and `zones:[{seat_id,x_min_q,y_min_q,x_max_q,y_max_q}]`. M2 fixes whole bases between S and L from the owner's long edge and fixed round bases (generic foot 25 mm, mounted 40 mm). Terrain and Methods B/C are deferred as recorded in `rules-roadmap/mvp-plan.md`.

`unusable_remainder` names the figures left and how many units they can and must still form. Deployment errors: `wrong_phase`, `first_player_set`, `not_deploying`, `count_required`, `count_declared`, `invalid_unit_count`, `invalid_unit`, `unit_locked`, `incomplete_deployment`, `invalid_placement`, `unusable_remainder`, `warlord_required`. Schema errors, including fractional/bool/out-of-bounds coordinates and empty/oversized lists, use `invalid_payload`. Recruitment refuses a pool that cannot be legally grouped. Every rejection leaves state/cursors unchanged; normal dedupe, stale-version, pause/resume, and `RESYNC` apply to draft edits and finish alike.

### SAGA terrain (MVP M4)

After the first-player roll the deployment stage is `terrain` (p.48). `game.terrain_catalog` lists the Clash presets (`id`, `name`, `height` low/high, `difficulty` open/uneven/dangerous, `cover` none/light/solid, `max_count`, `sizes`), `game.terrain_diameters` the allowed footprint per size (small 4-8 inches, large 6-12 inches; every MVP piece is a circle), and `game.terrain` the pieces `{id, type_id, size, x_q, y_q, radius_q}`. `deployment.active_seat_id` is the seat to act.

- `PLACE_TERRAIN {type_id, size, diameter_q, x_q, y_q}`: place a piece wholly on the table, at least S from every other piece (edge to edge), within the type's count and size options and at most one large piece per type. The first player places first, then seats alternate. Emits `TERRAIN_PLACED {seat_id, piece}`.
- `MOVE_TERRAIN {piece_id, x_q, y_q}`: once three pieces are down, instead of placing, move one piece up to M (centre to centre), still on the table and at least S from the others. Emits `TERRAIN_MOVED {seat_id, piece_id, x_q, y_q}` and sets `deployment.terrain_final_offer`; the other seat acts next.
- During the final offer, that seat may `PLACE_TERRAIN` one last piece, or `DECLINE_TERRAIN {}` (`TERRAIN_DECLINED {seat_id}`). Either way `DEPLOYMENT_STAGE_CHANGED {stage:"declaration"}` follows and terrain is locked.

Terrain errors: `invalid_terrain` (with the reason), `too_little_terrain`, `final_offer`, `no_final_offer`, `unknown_terrain`, `terrain_setup` (deployment commands before terrain is done), `terrain_locked`.

Terrain in play: a figure is in a piece when any part of its base is inside it. A unit with any figure in uneven or dangerous terrain at any point of its move (start, path, or end) moves at most S, mounted units included. Ending a move with any figure in dangerous terrain adds `FATIGUE_CHANGED {reason:"dangerous_terrain"}`; a mounted unit ending in uneven or dangerous terrain adds `reason:"horse_terrain"` too. A manoeuvre must start and stay in open terrain. Height and cover are recorded for combat (M5).

### SAGA turns (MVP M3)

After deployment the second player places three pregame SAGA dice (turn 0), then player turns alternate from the first player (turn 1, 2, ...). Each seat owns eight dice with IDs `<seat>/die/1..8`.

- `game.turn` is `null` until pregame, then `{number, active_seat_id, step, dice_to_roll, pending_activation, pending_response, grants_used}`. `step` is `roll` (start of Orders), `orders`, or `activation`. `dice_to_roll` is 3 in pregame, otherwise the dice the active warband generates (Warlord and each Hearthguards unit 1; Warriors 1 with 4+ figures; Levies 1 with 6+ figures; at most 8). `pending_activation` is `{unit_id, action: "move"|"manoeuvre"|"charge", target_unit_id, suggested_figures, reduced}` between an activation and its move or charge (`reduced`: the opponent limited it to S). `pending_response` is the open fatigue window below, or `null`.
- `game.dice[]`: `{id, seat_id, state, value, ability_id}`; `state` is `available` (neither thrown nor on the board), `inactive` (rolled this Orders phase, not placed), or `placed` (on `ability_id`). Both boards are public.
- `game.battle_board`: the pack's board, `faces` (d6 result 1..6 → `normal`/`uncommon`/`rare`) and `abilities[]` (`id`, `name`, `timings`, `costs` as alternative face lists, `troop_classes`).
- Units carry `fatigue` (0..3; 3 is exhausted), `activations_this_turn`, and `move_charge_shoot_this_turn`. Turn start resets both counters for every unit; fatigue and placed dice persist.

Commands (active seat only, with the usual dedupe ID and expected version):

- `ROLL_SAGA_DICE {reclaim_die_ids}` (step `roll`): first take back the listed dice from the active seat's board, then roll min(`dice_to_roll`, available) dice. Emits `SAGA_DICE_RECLAIMED {seat_id, die_ids}` when any, a `RANDOM_DRAWN` with purpose `saga.orders`, `SAGA_DICE_ROLLED {seat_id, source: "pregame"|"orders", dice:[{id,value}]}` binding values to the lowest-numbered available dice, and `TURN_STEP_CHANGED {step:"orders"}`. With nothing to roll it skips the draw.
- `PLACE_SAGA_DIE {die_id, ability_id}` (step `orders`): place an inactive die on an ability whose cost it pays. Emits `SAGA_DIE_PLACED {seat_id, die_id, ability_id}`.
- `PLACE_SAGA_DICE {placements:[{die_id, ability_id}]}` (step `orders`): the confirmed result of the web's drag-and-drop placement draft. Every die is checked as for `PLACE_SAGA_DIE` (rolled this step, not placed twice, its face pays the cost), and either all are placed, with one `SAGA_DIE_PLACED` each in the given order, or the command is refused and none is.
- `TRIGGER_ORDERS_ABILITY {die_id}` (step `orders`, not pregame): trigger the Orders ability the die sits on. Activation Pool returns its die to the available dice, then rolls two available dice (`saga.activation_pool`), which become inactive. Emits `ORDERS_ABILITY_TRIGGERED {seat_id, die_id, ability_id}` then `SAGA_DICE_ROLLED {source:"activation_pool"}`. Placed dice are never rerolled.
- `END_ORDERS {}` (step `orders`): inactive dice return to the available dice: `ORDERS_ENDED {seat_id, returned_die_ids}`, then `TURN_STEP_CHANGED {step:"activation"}`. In pregame every rolled die must be placed first; it emits `PHASE_CHANGED {phase:"battle"}` and `TURN_STARTED {turn:1, seat_id:<first player>, dice_to_roll}` instead.
- `ACTIVATE_UNIT {unit_id, action, die_id}` (step `activation`, nothing pending): `action` is `move` or `rest` with a die placed on an Activation ability for the unit's troop class, or `manoeuvre` with `die_id: null` (free; first activation of the unit this turn, every figure further than L from every enemy figure). Exhausted units may only rest; rest must be the unit's first activation this turn. Emits `UNIT_ACTIVATED {seat_id, unit_id, action, die_id, ability_id}` (the die returns to available). Rest resolves at once: `FATIGUE_CHANGED {unit_id, fatigue, reason:"rest"}` when the unit had fatigue, then `ACTIVATION_RESOLVED {unit_id, action}`. Move and manoeuvre set `pending_activation`.
- `MOVE_UNIT {figures:[{id,x_q,y_q}]}` (pending move): final position for every figure of the pending unit, once each. The server checks each straight path (at most M, or L when mounted), the table edge, never crossing another unit's figure, never touching an enemy, never passing through another unit's impassable gap, not ending in contact with another friendly unit, no overlaps, VS connectivity and the S/M formation circle around a reference figure; a manoeuvre also stays at least L from every enemy figure for the whole move (exactly L is allowed; it must start further than L away, p.19). Optional `vias:[{id,x_q,y_q}]` give turning points for figures that split an L move into two M moves (p.17). The first leg must be a full M (within 1 q, for rounding) and the second at most M. Both legs get every path check. Only units that move L may do this, and never when the move is limited to S by terrain or the opponent's fatigue; charges never bend. Emits `UNIT_MOVED {unit_id, figures, vias}` (`vias` empty for straight moves), `FATIGUE_CHANGED {reason:"repeated_activation"}` when the unit already resolved a move/charge/shoot this turn (ignored at 3), and `ACTIVATION_RESOLVED`. Moving zero distance is allowed.
- `END_TURN {}` (step `activation`, nothing pending): `TURN_STARTED {turn, seat_id, dice_to_roll}` for the other seat.

Turn errors: `wrong_phase`, `not_your_turn`, `wrong_step`, `activation_pending`, `no_activation`, `invalid_die`, `unknown_ability`, `wrong_face`, `no_trigger_in_pregame`, `unsupported_ability`, `dice_unplaced`, `invalid_unit`, `wrong_ability`, `exhausted`, `already_activated`, `manoeuvre_blocked`, `invalid_move`, `awaiting_response`. There are no reactions or Warlord special rules yet; see `rules-roadmap/mvp-plan.md`.

### SAGA fatigue on activation (P08.1)

When a unit is activated, the opponent may spend its fatigue before it acts (pp.31-32): two fatigue cancel any activation; one limits a move or charge to S.

- After `UNIT_ACTIVATED` (and, for a charge, `CHARGE_DECLARED`), the server opens a window only when one of those is affordable: `ACTIVATION_RESPONSE_OFFERED {response}` with `response = {unit_id, action, target_unit_id, can_cancel, can_reduce}` (`can_cancel`: two or more fatigue; `can_reduce`: at least one fatigue and a move, manoeuvre, or charge). It is kept as `turn.pending_response`. Shooting does not start and rest does not resolve until the window closes. The active seat gets `awaiting_response` for every turn command meanwhile.
- `RESPOND_TO_ACTIVATION {response:"accept"|"cancel"|"reduce"}` (the opponent of the active seat only):
  - `accept`: `ACTIVATION_ACCEPTED {unit_id}`, then whatever the activation does next (`SHOOTING_STARTED`, or the rest's fatigue and `ACTIVATION_RESOLVED`).
  - `cancel`: `FATIGUE_CHANGED {reason:"used_by_enemy"}` (minus two), then `ACTIVATION_CANCELLED {unit_id, action, reason:"fatigue"}`. The die stays spent, and nothing is counted: no activation, no repeated-activation fatigue, and a cancelled rest still leaves the unit free to rest.
  - `reduce`: `FATIGUE_CHANGED {reason:"used_by_enemy"}` (minus one) and `ACTIVATION_REDUCED {unit_id}`; `pending_activation.reduced` becomes true and every figure moves at most S. A charge is planned again within S (`CHARGE_DECLARED`), or cancelled with `ACTIVATION_CANCELLED {reason:"out_of_reach"}` when no figure can reach the target any more.
- Errors: `no_response_pending`, `opponent_only`, `not_enough_fatigue`, `cannot_reduce`.

### SAGA Warlord rules (P11.1)

- `ACTIVATE_UNIT {..., die_id: null, grant: {rule_id, source_unit_id}}` takes a free activation of any kind (not a manoeuvre, which is free anyway) from a special rule instead of a die:
  - `determination`: the activated unit is the source and has Determination.
  - `we_obey`: the source is another friendly unit with We Obey (I05), not exhausted, within S of the activated unit (base edge to base edge).
- Each source can use each rule once per player turn. `UNIT_ACTIVATED` carries the `grant` (or `null`), and `turn.grants_used` lists the grants used this turn. A grant stays used even when the opponent cancels the activation (p.31). Otherwise a free activation is an ordinary activation: it counts for repeated-activation fatigue and opens the fatigue window above. Refusal: `invalid_grant` (rule missing, already used, out of S, exhausted source, a die given as well).
- Pride (p.36): a unit with Pride (the Warlord) charging a unit that is not a Hero is refused with `pride` while a charge on an enemy Hero is possible.
- Presence counts a Hero as four figures for Saga abilities only (Q04). No generic battle-board ability counts figures, so it changes nothing yet.
- Casualty prevention (P11.2, p.36, Q02). When a unit must remove casualties and can use Resilience or Bodyguards, its owner always gets the casualty step, even when the losses would wipe it out:
  - `combat.prevention` (shooting) or the side's `prevention` (melee) is `{resilience_x, resilience_max, bodyguard_ids}`, and `casualties` is the full incoming count, not capped at the unit's size (a Warlord facing three casualties must prevent all three).
  - `REMOVE_CASUALTIES {figure_ids, resilience, bodyguard_ids}`:
    - `resilience` is the number of exchanges, each one fatigue cancelling up to `resilience_x` casualties. There are none while the unit is exhausted, the last exchange may reach exhaustion, and no exchange may cancel nothing.
    - `bodyguard_ids` are friendly Hearthguard figures within S that are removed instead. The Hearthguards must keep their chain.
    - `figure_ids` lists exactly the unit's own remaining losses.
  - Emits `FATIGUE_CHANGED {reason:"resilience"}` per exchange, then `CASUALTIES_REMOVED {cause:"bodyguards"}` for each Hearthguard unit. That unit's destruction (`UNIT_DESTROYED`) tires its friends within S as usual. Then the unit's own losses follow.
  - Bodyguards losses score for the enemy but are not the unit's losses: the melee outcome ignores them. Results record `resilience_cancelled` and `bodyguard_ids`.
  - Refusals: `no_prevention` (prevention sent for a unit without it), `invalid_prevention` (too many exchanges, ineligible or excess Hearthguards, a broken Hearthguard chain), `invalid_casualties` (the wrong number of own figures).

### SAGA shooting (MVP M5a)

- `ACTIVATE_UNIT {unit_id, action:"shoot", die_id, target_unit_id}`: a unit with a ranged weapon (generic pack: Levies with bows, range L) activates to shoot one enemy unit. Figures with the target within range (base edge to base edge) and in sight form the pool: ceil(figures x shooting Aggression), at most 8. Sight runs between base centres and is blocked by every base except the shooting unit's and the chosen target figure, by the space between figures of any third unit (the hull of its figure centres, any distance), and by passing through high terrain. Emits `UNIT_ACTIVATED` then `SHOOTING_STARTED {combat}`. Refusals: `cannot_shoot`, `invalid_target`, `no_line_of_sight`, plus the usual activation refusals.
- `game.combat` (null outside a combat): `kind`, attacker/target unit and seat IDs, `shooter_ids`, `step` (`abilities` or `casualties`), `next_seat_id`, `passes`, `starting_pool`, `attack_dice` (with bonuses, at most twice the pool), `defence_bonus`, `base_armour`, `armour` (shooting Armour with fatigue use and solid cover, 2..6), `cover` (`none`/`light`/`solid`; the whole unit must be inside covering terrain, never for mounted units), `save_on` (4, or 3 in cover), `attack_rolls`, `hits`, `defence_rolls`, `cancelled`, `casualties`, `suggested_casualty_ids`. Every combat event carries the updated `combat`.
- Saga ability step, alternating from the attacker; whoever is `next_seat_id` acts, even out of turn: `TRIGGER_COMBAT_ABILITY {die_id}` (a die on Combat Bonus: +1 attack die for the attacker or defence die for the defender, +2 with a rare die; `COMBAT_ABILITY_TRIGGERED {seat_id, die_id, ability_id, dice, combat}`, the die returns to available), `USE_ENEMY_FATIGUE {}` (defender only: remove one fatigue from the shooting unit for +1 Armour; `COMBAT_FATIGUE_USED` and `FATIGUE_CHANGED {reason:"used_by_enemy"}`), or `PASS_COMBAT {}` (`COMBAT_PASSED`). Two passes in a row roll the attack (`RANDOM_DRAWN` `combat.attack`, `ATTACK_ROLLED {values, hits, combat}`; each die at or above Armour hits) and then the defence (`combat.defence`, `DEFENCE_ROLLED {values, cancelled, combat}`; one die per hit plus bonus dice).
- With casualties short of the whole unit, `step` becomes `casualties` and the defender sends `REMOVE_CASUALTIES {figure_ids}`: exactly that many figures of the target, leaving its VS chain intact. Otherwise losses apply at once. Then `CASUALTIES_REMOVED {unit_id, figure_ids, cause}`, `UNIT_DESTROYED {unit_id, seat_id}` when no figure is left (friendly units within S of its last positions gain `FATIGUE_CHANGED {reason:"unit_destroyed"}`), `COMBAT_ENDED {result}` (kept as `game.last_combat`), repeated-activation fatigue for the shooters, and `ACTIVATION_RESOLVED {action:"shoot"}`.
- Combat errors: `no_combat`, `wrong_step`, `not_your_opportunity`, `defender_only`, `no_fatigue`, `invalid_die`, `wrong_timing`, `invalid_casualties`; turn commands during a combat get `combat_pending`.

### SAGA charges and melee (MVP M5b)

- `ACTIVATE_UNIT {unit_id, action:"charge", die_id, target_unit_id}`: declare one enemy unit. The server computes a suggested placement (first figure in base contact, others contacting where possible or closing in while keeping formation) and refuses with `charge_impossible` when no figure can reach. Emits `UNIT_ACTIVATED` and `CHARGE_DECLARED {unit_id, target_unit_id, suggested_figures, allowance_q}`; `turn.pending_activation` becomes `{action:"charge", target_unit_id, suggested_figures}` (move and manoeuvre activations report `target_unit_id: null`, `suggested_figures: []`).
- `CHARGE_UNIT {figures:[{id,x_q,y_q}]}` in move order (the suggestion's order, possibly adjusted). Each figure moves straight, at most M (L mounted; S when any figure is in uneven or dangerous terrain); paths never pass through target figures, never touch another enemy unit, never cross other units' figures or gaps; the first figure ends in base contact with the target; each later figure ends within VS of a figure already moved and inside the S (M mounted) circle around the first. Bases touch when they do not overlap and their edges are at most 5 q apart (interim bound, ADR 0004 note). Emits `UNIT_CHARGED`, repeated-activation and terrain fatigue, then `MELEE_STARTED {combat}`. Refusals: `invalid_charge`, `no_activation`; `MOVE_UNIT` during a charge gets `charge_pending`.
- `game.combat` with `kind:"melee"`: attacker/target unit and seat IDs, `step`, `next_seat_id`, `passes`, `defender_cover` (`solid` when the defender is wholly inside solid cover; never for horses), `closed_ranks`, and `attacker`/`defender` sides `{unit_id, seat_id, starting_pool (ceil(figures x melee Aggression), at most 16), attack_dice (at most twice the pool), defence_bonus, base_armour, armour, exhausted (latched at the start), save_on (5, or 4 for a defender in solid cover or closed ranks), attack_rolls, hits, defence_rolls, cancelled, casualties, removed_ids, suggested_casualty_ids}`.
- Close ranks (p.26): when the charged unit's equipment allows it (no bows or horses in the generic pack; the `forbids_close_ranks` equipment flag), the melee starts at `step:"close_ranks"` with the defender to act: `CLOSE_RANKS {close}` emits `RANKS_DECIDED {seat_id, close, combat}`. Closing discards half the defender's attack dice, rounded up, before the cap of 16, saves on 4+, and counts as solid cover for the withdrawal rule. It is never offered against shooting (`wrong_step`).
- Ability step as for shooting, alternating from the attacker, with `melee` timing: `TRIGGER_COMBAT_ABILITY {die_id, bonus:"attack"|"defence"}`; `USE_ENEMY_FATIGUE {effect:"raise_armour"|"lower_armour"}` (either side; removes one fatigue from the opposing unit; Armour stays 2..6); `PASS_COMBAT`. Two passes roll, in order, the attacker's attacks, the defender's attacks (each die at or above the opposing Armour hits; -1 to every die for a unit exhausted at the start), then each side's defence (one die per hit suffered plus bonus dice): `RANDOM_DRAWN` `melee.attack.attacker` / `melee.attack.defender` / `melee.defence.attacker` / `melee.defence.defender`, each followed by `MELEE_ROLLED {side, kind, values, combat}`.
- Casualties, defender first: when a side loses some but not all figures, `CASUALTIES_REQUIRED {seat_id, unit_id, count, combat}` and that seat sends `REMOVE_CASUALTIES {figure_ids}` (chain kept, and a figure kept in contact when the suggestion manages to). Then: the outcome (more losses inflicted wins; wiping out the enemy wins; both wiped out or equal losses is a draw), `UNIT_DESTROYED` with fatigue for friends within S, end-of-combat fatigue for each surviving unit (`reason:"melee"`), and `UNIT_WITHDREW {unit_id, figures}`: the loser (the attacker on a draw, or when the defender in solid cover or closed ranks is not outnumbered) moves S directly away, else in another direction or shorter; if it cannot, the opponent steps back just enough. No withdrawal when a unit was destroyed. `COMBAT_ENDED {result}` (`kind:"melee"`, both sides' rolls and losses, `outcome`, `destroyed_unit_ids`, `withdrawn_unit_id`) and `ACTIVATION_RESOLVED {action:"charge"}` close it.

### SAGA end of game (MVP M6)

- `game.losses`: the loss ledger, one entry per seat and profile: `{seat_id (the losing seat), profile_id, figures, units_destroyed}`, from `CASUALTIES_REMOVED` and `UNIT_DESTROYED`.
- The game ends (`PHASE_CHANGED {phase:"ended"}`, then `GAME_ENDED {result}`) when:
  - `END_TURN` finishes the twelfth player turn (six each): `reason:"turn_limit"`, winner by massacre points;
  - a player turn is about to start and that warband generates no SAGA dice: `reason:"no_saga_dice"`, the opponent wins (losing the Warlord alone does not end the game);
  - either seat sends `CONCEDE {}`, at any time and even out of turn: `reason:"concession"`, the opponent wins.
- `game.result` (null until then): `{reason, winner_seat_id (null for a draw), turns_played, scores}`; each score is `{seat_id, points, heroes, hearthguards, warriors, levies, destroyed_units}` from the enemy's losses: 4 per Hero (the Warlord included), 1 per Hearthguard, half the Warriors and a third of the Levies (each rounded up on the class total), and 1 per entirely destroyed unit. A side wins at the turn limit with at least 8 points and a lead of at least 2; otherwise it is a draw.
- After the end every command is refused with `game_over`.

## Errors
Every `ERROR.payload` has a human-readable `message` and a stable `code`, plus `client_msg_id` when the command had one. Clients should branch on `code`, not on `message`.

| Code | Meaning |
| --- | --- |
| `invalid_json` | The message is not JSON |
| `invalid_envelope` | The envelope shape is wrong (see Validation) |
| `invalid_payload` | A schema-defined command's payload breaks its schema |
| `unknown_command` | Unknown command type (sandbox), or unknown to the rules runtime (enforced) |
| `rejected` | A sandbox command its rules refused (wrong turn, phase, undo state, and so on) |
| `protocol_version_mismatch` | The client asked for another protocol version; the socket then closes with code 4400 |
| `sandbox_only` | Token, dice, or undo command sent to an enforced room |
| `spectator` | Gameplay command from a connection without a seat |
| `seat_held` | The connection already holds a seat |
| `unknown_seat`, `seat_taken` | Bad `CLAIM_SEAT` |
| `unknown_credential` | `RESUME_SEAT` credential not recognized |
| `missing_client_msg_id`, `missing_expected_state_version` | Enforced gameplay command without its dedupe ID or version |
| `client_msg_id_reused` | Same `client_msg_id`, different command |
| `stale_version` | `expected_state_version` is not the current version |
| `not_seated`, `seats_open`, `game_paused` | Table refusals (enforced rooms) |
| `resync_out_of_range` | `RESYNC` past the stream head |

Rules runtimes add their own codes for their rejections.

## Versioning
The protocol version lives in `schemas/protocol.json` (`protocol_version`, currently `10`). Both generators emit it as `PROTOCOL_VERSION`, and `HELLO` and `POST /games` report it.
- Clients connect to `/games/{game_id}/ws?protocol_version=N`; the web client does.
- A different `N` gets a private `ERROR` (`protocol_version_mismatch`) and the socket closes with code 4400 before the client joins a room.
- Omitting the parameter is still accepted, for tools and tests.
- Bump the version for breaking envelope, identity, or snapshot changes. Version 2 added seats, receipts, cursors, envelope validation, and error codes.
- Version 3 adds the SAGA board/figure q-coordinate contract, deployment state and unit snapshots, deployment commands/events, and `ready` phase. Sandbox mm fields keep their meanings.

- Version 4 adds editable deployment batches, `UNIT_PLACED` (replacing v3 `UNIT_DEPLOYED`), reposition/return commands and events, and explicit `FINISH_DEPLOYMENT`. Rebuild/reload both clients and server together and start a fresh development room. Rooms and credentials remain in memory; no durable snapshot migration exists yet.
- Version 5 replaces the `ready` phase with `pregame`/`battle`, adds `game.turn`, `game.dice`, `game.battle_board`, unit fatigue and activation counters, the turn commands and events, and the deployment gap check. Start a fresh development room.
- Version 6 adds the `terrain` deployment stage, `game.terrain`, `terrain_catalog`, `terrain_diameters`, `deployment.terrain_final_offer`, the terrain commands and events, and the terrain fatigue reasons. Start a fresh development room.
- Version 7 adds shooting: the `shoot` action with `target_unit_id`, `game.combat` and `game.last_combat`, the combat commands and events, and the `used_by_enemy`/`unit_destroyed` fatigue reasons. Start a fresh development room.
- Version 8 adds charges and melee: the `charge` action, `CHARGE_UNIT`, `pending_activation.target_unit_id`/`suggested_figures`, `SagaMelee`/`SagaMeleeResult` in `combat`/`last_combat`, the melee events, `bonus`/`effect` options on the combat commands, and the `melee` fatigue reason. Start a fresh development room.
- Version 9 adds the end of game: the `ended` phase, `game.losses`, `game.result`, `CONCEDE`, and `GAME_ENDED`. Start a fresh development room.
- Version 10 adds close ranks: the `close_ranks` melee step, `combat.closed_ranks`, `CLOSE_RANKS`, and `RANKS_DECIDED`. Start a fresh development room.
- Version 11 adds the opponent's fatigue response on activation: `turn.pending_response`, `pending_activation.reduced`, `RESPOND_TO_ACTIVATION`, and the `ACTIVATION_RESPONSE_OFFERED`/`ACCEPTED`/`REDUCED`/`CANCELLED` events. Start a fresh development room.
- Version 12 adds the Warlord's free activations: `FreeGrant`, `ACTIVATE_UNIT.grant`, `UNIT_ACTIVATED.grant`, and `turn.grants_used`. Start a fresh development room.
- Version 15 adds `PLACE_SAGA_DICE`. Start a fresh development room.
- Version 14 adds turning points for mounted moves: `MOVE_UNIT.vias` and the required `UNIT_MOVED.vias`. Start a fresh development room.
- Version 13 adds casualty prevention: `CasualtyPrevention`, `prevention`/`resilience_cancelled`/`bodyguard_ids` on shooting combats and melee sides (and the last two on their results), `REMOVE_CASUALTIES.resilience`/`bodyguard_ids`, the `bodyguards` casualty cause, and the `resilience` fatigue reason. Start a fresh development room.
