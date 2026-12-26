# Data Model (Draft)

The MVP uses in-memory state. Later, persist snapshots + event logs.

## Coordinate system
Sandbox tokens use integer millimeters (`x_mm`, `y_mm`, `r_mm`). SAGA figures use explicit integer `q` fields introduced in protocol v3: 1 q = 0.1 mm; 1 inch = 254 q exactly. Fields are never silently reinterpreted.

- Table origin: top-left (0,0)
- +x to the right, +y downward
- SAGA board: 12192 × 9144 q (48 × 36 inches). Round bases have no facing in M2; nonround orientation is later work.

## SAGA Distance Bands
Rules-facing distances should use SAGA range labels and convert to board units at the rules/core boundary.

- `VS` = 2 inches
- `S` = 4 inches
- `M` = 6 inches
- `L` = 12 inches
- A numeric prefix multiplies the ruler length, e.g. `2L` = 24 inches and `3M` = 18 inches.
- SAGA thresholds use exact squared integer comparisons of base edges: VS/S/M/L = 508/1016/1524/3048 q. Player-facing positions use inches and bands.

## Entities

### Game
- id
- created_at
- rules_module
- mode (`sandbox` / `enforced`; fixed when the room is created, see ADR 0003)
  - `sandbox` (default): the bootstrap tabletop commands mutate the fields below directly
  - `enforced`: every gameplay command runs through the room's seated rules engine and its domain event stream; bootstrap token, dice, and undo commands are refused. `POST /games {"mode":"saga"}` creates an enforced SAGA room. Enforced rooms are kept when their last connection leaves
- players[]
- phase (lobby / running / finished)
- active_player_id
- round
- state_version (enforced rooms: the stream head below, sent with domain events and snapshots)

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
- Manifest `bases`: default round diameters `foot_mm` (20..30) and `mounted_mm` (40..50); the generic pack selects 25 and 40. These source dimensions convert exactly to q radii and are not client input
- Capability statuses (`missing`/`preview`/`enforced`) live in code (`CAPABILITIES`); readiness is computed from them and open registry gates

### SAGA game state (enforced rooms, `app/rules/saga/`)
- config: `pack_id`, `pack_version`, `points` (4..8, default 6)
- seat_ids, and `phase`: `recruitment` → `deployment` → `pregame` (second player's three dice) → `battle` → `ended`
- pools: per seat, per profile, the undeployed figure IDs (`seat-1/warriors/7`); the Warlord is one figure. Units are formed during deployment; each commitment removes its figures from the pool. Public pools expose nonzero counts, not undeployed IDs
- units: ordered placed `SagaUnit` records: `id` (`seat-1/unit/2`), `seat_id`, `profile_id`, `loadout_id`, `original_count`, `fatigue` (0..3, 3 = exhausted), `activations_this_turn`, `move_charge_shoot_this_turn` (reset for every unit at each turn start), and individual `figures` (`id`, `x_q`, `y_q`, `radius_q`). IDs/ownership/base sizes come from the server. Current draft units can be repositioned or returned to the pool. Original count/composition lock when the batch finishes
- first_seat_id, first_player_rolls (one d6 per fixed seat), first_player_coin (null unless tied; 1/2 bound to seat-1/seat-2), declared_units (first player only, Warlord included)
- editable_unit_ids: the provisional units of the active deployment batch; cleared only by a successful explicit finish. All other placed units are locked. Draft geometry may temporarily be invalid while being arranged
- unit_serials: private monotonically increasing per-seat unit counters; returning a draft never permits reuse of its unit ID
- terrain (MVP M4): pieces `{id (terrain/N), type_id, size, x_q, y_q, radius_q}`, all circles; `terrain_seat_id` (alternates from the first player), `terrain_final_offer` (after a piece is moved), private `terrain_serial`. The Clash catalog lives in `app/rules/saga/terrain.py`
- ledger and result (MVP M6): `ledger` (`SagaLoss` per losing seat and profile: figures slain, units destroyed) and `result` (`SagaResult`: reason, winner or null, turns played, per-seat `SagaScore`)
- combat (MVP M5a/M5b): the shooting attack or melee being resolved (`SagaCombat` or `SagaMelee` with attacker/defender sides and `closed_ranks`; P11.2 adds the offered `prevention` and the chosen `resilience_cancelled`/`bodyguard_ids` to the shooting combat and each melee side), `pending_charge` (declared target and suggested placement), and (`SagaCombat`: pool, bonuses, Armour, cover, rolls, step, whose opportunity, casualty suggestion) and `last_combat` (`SagaCombatResult`). Destroyed units are removed from `units`; per-figure loss records for scoring arrive with M6
- deployment_stage: `first_player` → `terrain` → `declaration` → `first_batch` → `opponent` → `remainder` → `complete`; acting seat derives from the stage. M2 fixes Method A: seat-1 near y=0, seat-2 near y=9144, whole bases between S and L from the owner's long edge
- turn (MVP M3): `turn_number` (0 = pregame, then player turns 1, 2, ... alternating from the first player), `turn_seat_id`, `turn_step` (`roll` → `orders` → `activation`), `dice_to_roll` (3 in pregame, otherwise the warband's generated dice, at most 8), `pending_activation` (`(unit_id, move|manoeuvre|charge)` between an activation and its move or charge), `pending_response` (P08.1: the opponent's open fatigue window `{unit_id, action, target_unit_id, can_cancel, can_reduce}`, or None) and `pending_reduced` (the pending move or charge was limited to S; cleared when it resolves, is cancelled, or a turn starts), and `grants_used` (P11.1: `(source unit, rule)` pairs for the Determination and We Obey free activations used this player turn; reset when a turn starts)
- dice: exactly eight `SagaDie` per seat (`seat-1/die/3`): `state` `available`/`inactive`/`placed`, `value` (d6 result while rolled or placed, else null), `ability_id` (when placed). Spent and end-of-Orders inactive dice return to `available`; placed dice persist across turns until spent or taken back before a roll
- pending_draw: private; recorded `saga.*` draw values waiting to be bound to dice by `resume`
- Public `SagaGame` adds `board` (coordinate system, q dimensions, q/inch, default base radii), `deployment` (method, stage, first/active seats, count, rolls/coin, rectangular zones), and `units`. Protocol v4 exposes `deployment.editable_unit_ids`; draft and locked units share the unit shape. Snapshot construction detaches deployed figures from engine state. Protocol v5 adds `turn` (or null), `dice`, and the static `battle_board` (`faces` by d6 result, `abilities` with timings, cost alternatives, and troop classes)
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
- SAGA figures (`app/geometry`, `app/rules/saga/movement.py`): exact integer/rational circle and segment queries in q. A move checks each figure's straight path against other units (no crossing, no enemy contact, no passing through a gap of at most S, or M for a mounted unit, between two figures of another unit) and the final formation: VS chain gaps base edge to base edge, and every base wholly inside a circle of radius S (M mounted) centred on a reference figure (interpretation I03). The gap rule also applies at deployment
