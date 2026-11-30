# Data Model (Draft)

The MVP uses in-memory state. Later, persist snapshots + event logs.

## Coordinate system
Use **continuous coordinates** in millimeters (mm) to avoid floating conversion errors.

- Table origin: top-left (0,0)
- +x to the right, +y downward
- Facing angle in degrees (0 = right, 90 = down) or radians (pick one and stick to it)

## SAGA Distance Bands
Rules-facing distances should use SAGA range labels and convert to board units at the rules/core boundary.

- `VS` = 2 inches
- `S` = 4 inches
- `M` = 6 inches
- `L` = 12 inches
- A numeric prefix multiplies the ruler length, e.g. `2L` = 24 inches and `3M` = 18 inches.
- Store board coordinates in integer mm; keep range-band labels in rules data and convert to mm for validation/display.

## Entities

### Game
- id
- created_at
- rules_module
- mode (`sandbox` / `enforced`; fixed when the room is created, see ADR 0003)
  - `sandbox` (default): the bootstrap tabletop commands mutate the fields below directly
  - `enforced`: every gameplay command runs through the room's seated rules engine and its domain event stream; the bootstrap token, dice, and undo commands are refused. Server-side only so far: clients cannot create enforced rooms, and no rules runtime is registered yet. Enforced rooms are kept when their last connection leaves
- players[]
- phase (lobby / running / finished)
- active_player_id
- round
- state_version (enforced rooms: the stream head below; not yet sent to clients)

### RulesModule
- id
- name
- version
- unit_types[]
- terrain_traits[]
- ability_timings[]
- scenarios[]

### RulesModule.unit_types[]
- id
- name
- role
- min_figures
- max_figures
- base_profile_id
- generates_saga_dice_at_figures

### RulesModule.terrain_traits[]
- id
- name
- movement_effect
- cover_effect
- blocks_line_of_sight
- adds_fatigue_on_entry

### RulesModule.ability_timings[]
- id
- name
- phase
- trigger_window
- repeatable_per_turn

### RulesModule.scenarios[]
- id
- name
- board_width_mm
- board_height_mm
- setup_steps[]
- turn_limit
- objective_ids[]

### Token
- id
- label
- x_mm
- y_mm
- r_mm
- activation_count_this_turn
- last_activation_type (`move` / `charge` / `shoot` / `rest` / null)
- tags/status (activated, fatigued, etc. — rules-specific)

### Unit
- id
- label
- owner_player_id (`string` / null while setup ownership is unresolved)
- unit_type_id
- figure_count
- fatigue
- activation_count_this_turn
- token_id (`string` / null; temporary visual anchor until richer formation state exists)

### Player (ephemeral MVP presence)
- id
- label
- connected_via (websocket session, in-memory only)
- in enforced rooms, optionally the seat this connection holds (server-side binding, not part of `Player`); a connection without one is a spectator

### Content pack (ADR 0005)
`services/api/app/rules/packs/<pack-id>/<version>/`: strict JSON, every definition citing a registry source and pages. No rules prose.
- Profile: immutable base Armour, melee/shooting Aggression as exact fractions (`"1/3"`), optional melee Aggression without ranged weapons (Levies), SAGA dice generation (`dice`, `min_figures`), unit figure range, figures per point (none for the free Warlord), special rule IDs, allowed equipment
- Equipment: `mount` or `ranged_weapon`, melee/shooting Armour modifiers, ranged range band, `foot_only`, capability ID
- Loadout: profile plus equipment; characteristics are always derived from the base profile, never stored
- SpecialRule: canonical name, optional parameter (Resilience(1)), capability ID
- Capability statuses (`missing`/`preview`/`enforced`) live in code (`CAPABILITIES`); readiness is computed from them and open registry gates

### SAGA game state (enforced rooms, `app/rules/saga/`)
- config: `pack_id`, `pack_version`, `points` (4..8, default 6)
- seat_ids, and setup `phase`: `recruitment` then `deployment`
- pools: per seat, per profile, the undeployed figure IDs (`seat-1/warriors/7`); the Warlord is one figure. Units are formed from the pool during deployment and checked with `organize_unit`
- Wrapped by the table layer (`TableState.rules`)

### Table (enforced rooms, engine state; ADR 0001)
- seat_ids: fixed seat order, `seat-1`, `seat-2`
- claimed_seat_ids: in seat order
- status: `seating` (a seat is free) / `active` (every seat claimed) / `paused` (a claimed seat has no connection)
- rules: the wrapped rules runtime's state, unchanged by pause and resume
- Domain events owned by the table: `SEAT_CLAIMED { seat_id }`, `GAME_PAUSED { absent_seat_ids }`, `GAME_RESUMED {}`. A rules runtime cannot emit these
- Seat connection presence is not engine state. The server reports it with a server-only presence command; the table commits a pause or resume only when that changes whether the game can continue

### Seat credential (enforced rooms, server-only)
- One per claimed seat: a random 256-bit token returned only to the claiming connection
- The server keeps only its SHA-256 digest and compares digests in constant time
- Never part of game state, domain events, snapshots, or other clients' messages; lost on restart until P14

### Event
- seq (monotonic)
- type
- payload
- server_time
- actor_player_id (optional)
- client_msg_id (optional echo when tied to a client command)

`seq` is transport sequencing: it advances on every event sent, including private HELLO and ERROR messages.

### Domain event stream (enforced rooms, server-side)
Kept by the engine in `services/api/app/engine/` (ADR 0002); the in-memory store is not durable.
- DomainEvent: `type`, `payload` (JSON object), `actor_player_id` (optional). Stored and replayed as canonical JSON, so reducers see the same input live and in replay
- StoredEvent: `position` (1-based domain event cursor, contiguous per game), `state_version` (of the commit that wrote it), `event`
- Commit: all events from one accepted command, written atomically only if the caller's expected `state_version` matches the stream head
- StreamHead: `state_version` (number of commits) and `position` (number of events). Rejected commands and accepted commands with no events change neither
- Receipt: `actor_player_id` (seat), `client_msg_id`, `command_digest` (SHA-256 of the command type and canonical payload), `state_version`, `positions`. Written in the same commit as the command's events; unique per game, actor, and `client_msg_id`. Rejected commands and accepted commands with no events leave no receipt
- `RANDOM_DRAWN { purpose, sides, values }`: an engine-owned fact recording each draw a rules runtime asked for (`DrawRequest(purpose, sides, count)`); values are 1..`sides`. Rules cannot plan it themselves, and replay reads it instead of drawing
- Snapshot checkpoints and a durable store follow in P14

### Connectivity payloads
- `PING.payload`: `{ client_time?: string }`
- `PONG.payload`: `{ echo: { client_time?: string } }`

### Presence payloads
- `HELLO.payload.players`: `Player[]`
- `HELLO.payload.units`: `Unit[]`
- `HELLO.payload.self_player_id`: `string`
- `HELLO.payload.rules_module`: `RulesModule`
- `HELLO.payload.turn`: `{ phase, round, active_player_id }`
- `HELLO.payload.initiative`: `Initiative | null`
- `HELLO.payload.undo`: `UndoState`
- `PLAYER_JOINED.payload.player`: `Player`
- `PLAYER_LEFT.payload.player_id`: `string`

### Turn payloads
- `INITIATIVE_ROLLED.payload.initiative`: `Initiative`
- `TURN_ORDER_CHOSEN.payload.initiative`: `Initiative`
- `INITIATIVE_RESET.payload.reason`: `string`
- `GAME_STARTED.payload.turn`: `{ phase, round, active_player_id }`
- `TURN_CHANGED.payload.turn`: `{ phase, round, active_player_id }`
- `GAME_STARTED.payload.undo`: `UndoState`
- `TURN_CHANGED.payload.undo`: `UndoState`

### Initiative payload (`Initiative`)
- winner_player_id
- loser_player_id
- winner_roll
- loser_roll
- chooser_choice (`FIRST` | `SECOND` | `null`)
- first_player_id (`string` | `null`)
- second_player_id (`string` | `null`)

### Dice roll payload (`DICE_ROLLED`)
- count
- sides
- modifier
- rolls[]
- total
- notation

### Undo payloads
- `UNDO_REQUESTED.payload.request`: `UndoRequest`
- `UNDO_REQUESTED.payload.undo`: `UndoState`
- `UNDO_APPLIED.payload.request`: `UndoRequest`
- `UNDO_APPLIED.payload.token`: `Token`
- `UNDO_APPLIED.payload.undo`: `UndoState`
- `UNDO_REJECTED.payload.request`: `UndoRequest`
- `UNDO_REJECTED.payload.undo`: `UndoState`
- `UNDO_CANCELLED.payload.reason`: `string`
- `UNDO_CANCELLED.payload.undo`: `UndoState`

### Undo request (`UndoRequest`)
- requester_player_id
- responder_player_id
- action_type (`MOVE_TOKEN` | `ACTIVATE_TOKEN`)
- token_id

### Undo state (`UndoState`)
- pending_request (`UndoRequest` | `null`)
- undo_used_this_turn_player_ids (`string[]`)

## Geometry checks (server-side)
- token collision rules (depends on game system; start permissive)
- movement distance constraints
- line-of-sight helpers (later)
