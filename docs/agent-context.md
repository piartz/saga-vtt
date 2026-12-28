# Agent Context

Last updated: 2026-12-28 (post-MVP: close ranks, the opponent's fatigue use on activation, the Warlord's Determination, We Obey, Pride, Resilience, and Bodyguards, then bent L moves; the basic-rules MVP is playable end to end, see rules-roadmap/mvp-plan.md)

Purpose: persistent, fast-loading context for agentic coding tools so each new session can avoid rescanning the whole repo.

## Project Mission
- Build a browser-based, server-authoritative virtual tabletop (VTT) for skirmish play.
- Keep the engine generic and rules-modular, with SAGA mechanics isolated in the rules module.
- Near-term product target: two players can complete a full online game flow with shared state and an audit-friendly action log.

Primary references:
- `docs/vision.md`
- `docs/roadmap.md`
- `docs/architecture.md`

## Constraints (Important)
- Do not commit copyrighted rule prose, published examples, battle-board layout, or artwork.
- Canonical names/labels from the game are allowed in code, tests, and UI for units, terrain, special rules, battle-board abilities, scenarios, and other game terms. Rules behavior may be implemented in original code, but explanatory rulebook prose should not be copied.
- Keep "VTT core" and "rules module" separated.
- Server remains source of truth (moves, dice, legality checks).
- The project owner stated on 2026-11-24 that Studio Tomahawk has authorized the work. Use the local rules as reference for mechanics; retain the repository's original-code/data and no-copied-prose/art boundaries.
- **Do NOT mention AI tools or add "Co-Authored-By" lines in commits or documentation.** Keep all references to development tools and processes neutral.

## Current Implementation Snapshot

### Repo shape
- Monorepo with:
  - `apps/web` (React + TypeScript, Vite)
  - `services/api` (FastAPI + WebSocket)
  - `schemas` (JSON Schema protocol definitions - single source of truth)
  - `tools` (type generators for TypeScript and Python)
  - `docs` (vision, architecture, protocol, roadmap, playbook)
  - `rules-roadmap` (rules-module planning, boundaries, phased implementation plan)
- GitHub Actions CI currently runs:
  - web lint + build (with automatic type generation)
  - API `ruff`, `mypy`, and `pytest` (including integration smoke test)
  - deterministic dependency installs (`pnpm --frozen-lockfile`, `poetry install --sync`)
  - security scanning:
    - `pip-audit` for Python dependency vulnerabilities
    - `bandit` for Python security issues (static analysis)
    - `pnpm audit` for JavaScript dependency vulnerabilities
- Dependabot configured for automatic dependency updates:
  - Python dependencies (weekly, Monday)
  - JavaScript dependencies (weekly, Monday)
  - GitHub Actions (weekly, Monday)
  - `.github/workflows/dependabot-auto-merge.yml` enables squash auto-merge for Dependabot PRs whose updates are all patch/minor; majors and minor bumps of `0.x` packages are left for manual review
  - auto-merge waits for the `web`, `api`, and `security` checks, which a repository ruleset on `main` marks as required
- Ruff lint rules are pinned in `services/api/pyproject.toml` (`[tool.ruff.lint] select`) so ruff upgrades cannot widen lint scope; adopting newer rule families is a deliberate, separate change
- A source-based, documentation-only game engine plan now exists under `rules-roadmap/`:
  - `README.md` defines complete playable scope and reading order.
  - `implementation-plan.md` replaces the former Phase 0-10 outline with work packages P00-P15, dependencies, implementation slices, migration obligations, and exit criteria.
  - `rules-coverage.md` maps R01-R34 to the supplied 2022 rulebook, including all core actions, unit/equipment/special rules, setup, terrain, dice, scenarios, and online play requirements.
  - `rules-module-design.md` specifies proposed runtime/state, per-figure geometry, reaction choices, event transactions, protocol evolution, content packs, UI, and recovery.
  - `validation-and-release.md` defines focused tests and full-game/restart/replay acceptance scripts.
  - `decisions-and-source-gaps.md` records engineering defaults, explicit digital adaptations, owner rulings, remaining source questions, and missing complete faction material. Q01-Q04 are resolved: C means S; Resilience exchanges may reach exhaustion but cannot start exhausted and cancel up to X casualties per fatigue; use bands/inches; Presence only affects SAGA abilities. Corrected Q05: close ranks is charge-only, never against shooting; Improvised Projectiles forbids it, superseding the earlier permission. Other prohibited equipment/status includes bows/slings, javelins, crossbows, horse mounts, heavy weapons, and Unarmed; retain composite bows and further sourced restrictions. The list is non-exhaustive.
  - `generic-warband.md` defines the first implementation target: four CORE-2022 base profiles, all inherited troop rules, and seven owner-selected loadouts. Corrected Q06 supersedes earlier owner-supplied numbers: base Armour is 5 for Warlord/Hearthguards and 4 for Warriors/Levies; horses and bows derive Armour penalties. Levy base Aggression is 1/3 melee / 1/2 shooting, with melee 1/2 without ranged weapons; Warrior shooting Aggression is 1/2. Both Warlord loadouts retain Determination, We Obey, Presence, Bodyguards, Pride, and Resilience(1). Q07-Q10 set cancellation before Activation/Reaction, consumption of cancelled free attempts including Old Grudge, unit formation during scenario-directed deployment, and coin tosses for tied initiative d6 rolls.
  - `iteration-playbook.md` gives per-slice implementation and handoff instructions.
  - `review-readiness.md` records the final source/code review. Corrections make intermediate movement/deployment cohesion, sight versus movement gaps, combat fatigue prohibitions, pre-pool limits, preview versus enforced-play capability gates, and transactional dedupe explicit. The legacy onboarding task list now points to the P00-P15 plan.
  - Q11 resolves Clash's quota: first player declares final unit count N including Warlord before deployment; first batch is ceil(N/2) including Warlord, then opponent-all, then floor(N/2). Sizes/equipment remain deployment-time choices; every commitment must leave a feasible remaining partition matching N.
  - The plan was checked against `rules/SAGA_-_Rulebook_2022_261124_161828.pdf`; the PDF is a local untracked reference, not a committed asset. No engine, schema, protocol, or data-model implementation changed with this plan.
- P00.1 machine-readable registry (`services/api/app/rules/provenance/`):
  - `data/*.json` indexes sources (CORE-2022 pinned by SHA-256 and page count; errata unverified; faction/expansion sources missing), R01-R34 with CORE-2022 pages, owning packages and decision links, D01-D15/Q01-Q11, P00-P15 with milestones/dependencies/slice status, and the selected measurement (VS/S/M/L = 2/4/6/12 inches, C->S, 48 x 36 inch table, 1 inch ruler, 10 internal units per mm) and Clash coin-toss tie-break conventions
  - `load_registry()` validates with strict pydantic models: unique sorted IDs, known cross-references, pages within the source, every decision linked to a requirement, rulebook-primary sources for core rules, `verified` only with implementation/test paths, earlier-package-only dependencies, and exact inch-to-internal-unit conversion
  - it records identifiers and status only, never rules text; nothing at runtime consumes it yet
  - P00.2 added `interpretations.json` (I01: p.26 melee pre-pool cap over the p.29 example; I02: unitless shooting rolls source-granted dice without a figure cap; I03, added with the M3 fixes: the formation circle of radius S/M is centred on the reference figure and wholly contains every base; I04: a destroyed Warlord scores 4 + 1, owner-confirmed; I05: We Obey activates another friendly unit, never the Warlord itself, owner-confirmed), `content_gates.json` (G01-G06 mirroring the missing-content table; the `GENERIC-BOARD` source is missing and open G01 blocks P12.1-P12.3), and `regression_cases.json` (RC01-RC19, RC17 for I03, RC18 for I04, and RC19 for I05, indexing the validation table's rows for owner rulings/interpretations, each with requirements and owning slices)
  - additional checks: an open gate's blocked slices cannot be `complete`; a satisfied gate needs available sources; every resolved owner ruling and recorded interpretation has a regression case; a case's slices belong to its requirements' packages; `verified` cases need test paths
  - P00.3 linked D-decisions to ADRs via the `adr` field (restricted to `docs/adrs/NNNN-*.md`)
  - P00 (P00.1-P00.3), P01 (P01.1-P01.4), P02.1, and P02.2 are marked complete in `work_packages.json`; R02, R03, R27, R28, R29, R30, and R32 are `in_progress` with engine/seat/boundary implementation and test paths; M2 also advances R01, R04, R06, R07, and R31; RC06 (deployment choices) and RC09 (coin tie-break) are verified by `test_deployment.py`, while other regression cases remain `planned`
- ADRs in `docs/adrs/` (all Accepted 2026-11-24, recording plan defaults):
  - 0001 fixed seats, private resume credentials (hashed, sent in the first websocket message), presence/spectators separate, pause on disconnect (D01, D06)
  - 0002 decide/reduce split, one writer per room, dedupe inside the transaction, domain cursor separate from transport `seq`, injectable RNG, in-memory store then Postgres (D08, D09)
  - 0003 explicit immutable `sandbox`/`enforced` room mode; legacy token/dice/undo commands rejected in enforced play; committed undo disabled there (D07, D12)
  - 0004 per-figure geometry, integer `q` = 0.1 mm coordinates (1 inch = 254 q), band-first imperial display, exact threshold comparisons; tolerance bound left to P03.3 (D02, D03, D14)
  - 0005 content packs at `services/api/app/rules/packs/<pack-id>/<version>/` as strict-validated JSON, handler IDs instead of executable content, released versions immutable with locked SHA-256, capability status `missing`/`preview`/`enforced` with computed preview- and enforced-readiness (D10, D13)
- `rules-roadmap/rules-module-design.md` now specifies the module manifest's planned `source`, `capabilities`, `packs`, and `readiness` fields; not implemented yet
- Generic warband content pack (P02.1, ADR 0005): `services/api/app/rules/packs/generic/1/` (draft) with `pack.json`, `profiles.json` (Warlord, Hearthguards, Warriors, Levies), `equipment.json` (Horses, Bows), `loadouts.json` (seven loadouts), and `special_rules.json` (the six Warlord rules).
  - `app/rules/packs/models.py`: strict pydantic models; references, legal equipment per profile (one mount, one ranged weapon, foot-only versus mount), and the free Warlord are validated on load.
  - `app/rules/packs/__init__.py`: `load_pack` (citations checked against the registry), `derive`/`derive_loadout` (each modifier once from the unchanged base, with breakdown and the Levy no-ranged-weapon exception), `attack_dice` (round up), `saga_dice` (generation thresholds), `CAPABILITIES` (all rule/equipment behavior `missing`; profiles/loadouts `preview`), `readiness` (enforced-ready needs every required capability enforced and G01 satisfied), and `pack_snapshot`.
  - `battle_board.json` (owner-supplied generic board, G01 satisfied): d6 results 1-3/4-5/6 map to faces `normal`/`uncommon`/`rare`; five basic abilities with cost alternatives, timings, effect handler IDs (`activate_unit`, `combat_dice`, `roll_available_dice`), and capabilities (`board.*`, all `missing`). `BoardAbility.payable_with(faces)` checks a cost
  - HTTP: `GET /rules/packs`, `GET /rules/packs/{pack_id}/{version}` (includes `battle_board`). SAGA rooms use this pack for recruitment and deployment; sandbox metadata remains passive.
- SAGA rules runtime (`app/rules/saga/`, MVP M1-M6):
  - `POST /games {"mode":"saga","points":N}` creates an enforced seated engine over the generic pack. Development creation bypasses readiness while reporting it accurately (owner direction 2026-11-30).
  - `SUBMIT_RECRUITMENT` makes per-seat pools with stable figure IDs and advances to deployment when both recruit; pools must be legally groupable.
  - `ROLL_FIRST_PLAYER` asks the engine for two d6 results and, only on a tie, a coin prebound to seats (1 = seat-1, 2 = seat-2). Draws and `FIRST_PLAYER_DETERMINED` are recorded for dedupe/replay.
  - `DECLARE_UNIT_COUNT` fixes the first player's final N. `DEPLOY_UNIT` places a provisional unit (`UNIT_PLACED`), consuming owned pool figures and assigning server IDs/radii. `REPOSITION_DEPLOYMENT_UNIT` replaces positions only; `RETURN_DEPLOYMENT_UNIT` restores exact figure IDs and permits reforming without unit-ID reuse. `FINISH_DEPLOYMENT` validates quotas, Warlord, remaining pool feasibility, zone/overlap/VS connectivity/S-M reference/no figure in another unit's gap, then locks the current batch and advances. Placing the last unit never auto-passes. Clash uses ceil(N/2) including Warlord, opponent-all, then remainder (Q09/Q11).
  - `app/geometry/` supplies generic integer circle queries. `saga/deployment.py` owns bands, the 48 × 36 inch table, Method A zones, deployment formation and quotas. SAGA positions are q (0.1 mm), exactly 254 q/inch; foot/mounted base defaults are 25/40 mm round, declared in the draft pack manifest. Finish checks connected VS formation (a legal ordered placement traversal exists) and a reference figure whose S/M circle wholly contains every base (I03); rejected handoffs change nothing. Draft geometry can be temporarily invalid while rearranging.
  - Turns (`saga/turns.py`, M3): finishing deployment enters `pregame` (turn 0: the second player rolls three dice and must place them all, no triggers), then `battle` with alternating player turns from the first player. Steps `roll` → `orders` → `activation`. Eight identified dice per seat (`available`/`inactive`/`placed`). `ROLL_SAGA_DICE {reclaim_die_ids}` takes back placed dice then rolls min(generated, available) (draw `saga.orders`; `resume` binds values to the lowest-numbered available dice via `SAGA_DICE_ROLLED`). `PLACE_SAGA_DIE` checks single-die costs by face; `TRIGGER_ORDERS_ABILITY` supports Activation Pool (`roll_available_dice`, draw `saga.activation_pool`). `END_ORDERS` returns inactive dice. `ACTIVATE_UNIT {unit_id, action: move|rest|manoeuvre, die_id}` spends a die from an Activation ability matching the unit's troop class (manoeuvre is free, first activation, > L from all enemies); rest resolves at once, move/manoeuvre leave `pending_activation` until `MOVE_UNIT {figures}`. Units carry `fatigue`, `activations_this_turn`, `move_charge_shoot_this_turn`; repeated move/charge/shoot activations add fatigue, exhaustion at 3 allows only rest, rest must be first. `END_TURN` starts the other seat's turn and resets histories (fatigue and placed dice persist). Fatigue on activation (P08.1, protocol v11): `_activate` opens a window (`ACTIVATION_RESPONSE_OFFERED`, kept as `pending_response`) when the unit has two fatigue (cancel) or one and moves, manoeuvres, or charges (limit to S). The active seat gets `awaiting_response` until the opponent's `RESPOND_TO_ACTIVATION` accepts (`_proceed` starts the shot or resolves the rest), cancels (minus two, `ACTIVATION_CANCELLED`, nothing counted, die spent), or reduces (minus one, `ACTIVATION_REDUCED`, `pending_reduced` caps `movement_problem`/`charge_problem` at S; a charge is planned again or cancelled `out_of_reach`). Warlord rules (P11.1, protocol v12): `ACTIVATE_UNIT.grant` takes a free activation from Determination or We Obey instead of a die (`_grant_problem`; `grants_used` records each source and rule once per turn, even when cancelled); `_declare_charge` refuses `pride` when a unit with Pride targets a non-Hero while `suggest_charge` finds a charge on an enemy Hero. Casualty prevention (`saga/prevention.py`, P11.2, protocol v13): `prevention()` offers Resilience exchanges and Bodyguards Hearthguard figures on the full incoming count; shooting `_defended` and melee `_casualties` always open the casualty step when something is offered; `resolve()` validates `REMOVE_CASUALTIES {resilience, bodyguard_ids}` and emits the fatigue and Hearthguard removals (with destruction fatigue) before the unit's own losses. Melee `removed_ids` (the outcome) excludes Bodyguards.
  - Terrain (`saga/terrain.py`, M4): after `FIRST_PLAYER_DETERMINED` the deployment stage is `terrain`. `PLACE_TERRAIN`/`MOVE_TERRAIN`/`DECLINE_TERRAIN` follow p.48 (alternate from the first player, S spacing, catalog counts, one large per type, move up to M after three pieces, then one final offer). Circular pieces; the seven Clash presets carry height/difficulty/cover. Uneven or dangerous terrain anywhere in a move slows the whole unit to S; dangerous and horse terrain fatigue apply at the end of a move; manoeuvres need open terrain. Height and cover are inert until M5.
  - Shooting (`saga/shooting.py`, M5a): `ACTIVATE_UNIT {action:"shoot", target_unit_id}` for ranged loadouts; shooters need range L (edge to edge) and centre-line sight (bases, third-unit hulls, high terrain); pool ceil(n x Aggression) <= 8. `state.combat` drives an alternating Saga ability step (`TRIGGER_COMBAT_ABILITY`, `USE_ENEMY_FATIGUE`, `PASS_COMBAT`; the non-active seat acts out of turn), then `combat.attack`/`combat.defence` draws resolved in `resume_combat`, then `REMOVE_CASUALTIES` by the defender (chain kept), destruction fatigue, repeated-activation fatigue, `ACTIVATION_RESOLVED`. Combat events carry the whole `combat` so client and server reduce identically; turn commands get `combat_pending` meanwhile.
  - Charges and melee (`saga/melee.py`, M5b): `ACTIVATE_UNIT {action:"charge", target_unit_id}` emits `CHARGE_DECLARED` with a server-suggested placement (`suggest_charge` samples contact positions, then closing-in positions); `CHARGE_UNIT {figures}` (move order) is validated by `charge_problem`, then fatigue, then `MELEE_STARTED` with a `SagaMelee` state (both sides). The ability step reuses the combat commands with `bonus`/`effect` options; `resume_melee` rolls attacker/defender attack then defence draws (`melee.*`), `_casualties` asks each side in turn (`CASUALTIES_REQUIRED`, defender first), and `_end` computes the outcome, destruction and end fatigue, and `withdrawal` (block translation, opponent fallback). Contact tolerance 5 q (ADR 0004 interim note). Close ranks: `start_melee` begins at `step:"close_ranks"` when `can_close_ranks` (no equipment with `forbids_close_ranks`); `CLOSE_RANKS` halves the natural pool (ceil discarded, then cap 16) and saves on 4+; `closed_ranks` also triggers the solid-cover withdrawal rule.
  - End of game (`saga/scoring.py`, M6): `ledger` (losses per seat/profile from `CASUALTIES_REMOVED`/`UNIT_DESTROYED`), `next_turn` ends the game at the turn limit (12 player turns) or when the warband about to play generates no SAGA dice, `CONCEDE` from either seat; `game_over` emits `PHASE_CHANGED {ended}` and `GAME_ENDED {result}` with per-seat massacre points; all commands then get `game_over`. The web computes the live score from `game.losses` (`scoring.ts`).
  - Movement (`saga/movement.py`): straight per-figure paths up to M/L, table bounds, no crossing other units, no enemy contact, no passing through another unit's gap (≤ S, or M for a mounted unit), no ending in contact with friendly units, final VS connectivity and the S/M formation circle (I03). `app/geometry` adds exact point/segment distances (Fractions). Own-unit figures are checked only at final positions.
  - Protocol v5 `TABLE_SNAPSHOT.game` includes typed `board`, `deployment`, `turn` (or null), `battle_board` (faces and abilities), `dice`, and individual `units`. Domain events update the same projection; the web mirrors them in `sagaView.ts` and renders `SagaBattle.tsx` for pregame/battle. While `turn.pending_response` is set, `SagaBattle.tsx` shows the opponent a response card (Cancel the activation, Limit to S, Let it happen) and the active seat a waiting note; a reduced move draws S allowance rings and hints. Clicking one of your units opens a unit card: `usableDice` lists the Activation abilities whose dice can activate it, preselecting one, and `freeGrants` offers Free: Determination / Free: We Obey, which send `grant` instead of a die. `manoeuvreBlock` explains a refused manoeuvre, and `activationNotes` warns about repeat fatigue and the opponent's fatigue options. Concede sits at the bottom of the panel behind a typed CONCEDE. Dice placement is a local draft (`diceDraft.ts`: `placeInDraft`, `liveDraft`, `draftCommand`) built by HTML5 drag and drop or clicks, confirmed with `PLACE_SAGA_DICE` (protocol v15); during your Orders the battle boards render above the battlefield.
  - M2/M3 started with Method A, fixed round bases, open ground, straight rulers, and no reactions, fatigue cancellation, Warlord rules, charges, shooting, terrain, or turn limit. Later slices added everything in that list except other deployment methods, nonround bases, and reactions; see `rules-roadmap/mvp-plan.md`.
- Rules-module scaffolding has started (Phase 0 in the previous roadmap):
  - `services/api/app/rules/` contains a placeholder rules module interface, registry, and passive `saga-core` module metadata
  - `GET /rules/modules` lists registered modules
  - `GET /rules/modules/{module_id}` returns passive module manifests with canonical game terminology for unit types, terrain traits, ability timings, and scenario metadata
  - Unit type manifests expose SAGA dice generation thresholds via `generates_saga_dice_at_figures`
  - `POST /games` accepts optional `rules_module_id` and rejects unknown module ids
  - room creation, active-room listings, and `HELLO` snapshots include `rules_module`
  - room creation and `HELLO` snapshots include passive unit state seeded from SAGA Core (`Unit`)
  - protocol schema and generated TypeScript/Python protocol types include `RulesModule` and `Unit`
- SAGA distance bands (deployment now, broader measurement later):
  - `VS` = 2 inches, `S` = 4 inches, `M` = 6 inches, `L` = 12 inches
  - numeric prefixes multiply the band, e.g. `2L` = 24 inches
  - sandbox tokens use integer mm; SAGA figures now use explicit protocol-v3 fixed-point q (0.1 mm) coordinates preserving exact inch conversions. Per owner instruction, player-facing distances use bands or inches, C normalizes to S in distance contexts, table is 48 x 36 inches, ruler width is 1 inch, and no metric rules mode is planned. Band arithmetic beyond deployment and nonround geometry remain P03 work.
- **Typed Protocol Schema System**:
  - Single source of truth for WebSocket protocol in `schemas/protocol.json`
  - Auto-generates TypeScript types (`apps/web/src/protocol.generated.ts`)
  - Auto-generates Python TypedDicts (`services/api/app/protocol_generated.py`)
  - Schema now matches runtime token and ping/pong payload shape (`label`/`r_mm`, `PING.client_time`, `PONG.echo`)
  - Phase 1 adoption started in runtime code:
    - `apps/web/src/ui/App.tsx` now imports generated envelope/state types
    - `services/api/app/main.py` now imports generated protocol TypedDict/Literal aliases and payload types
  - TypeScript generation runs automatically before build (`prebuild` script)
  - See `schemas/README.md` and `docs/typed-protocol-schema.md` for details
- Bootstrap script `tools/setup-and-run.sh` is interactive and platform-aware:
  - detects Linux/macOS
  - prompts before tool install/upgrade
  - uses installer fallbacks (pnpm prefers Homebrew on macOS)

### Backend (`services/api/app/main.py`, `rooms.py`, `commands/`, `engine/`, `connections.py`)
- Module layout (P01.1):
  - `app/main.py`: FastAPI app, HTTP endpoints, and the websocket transport only.
    - `game_ws` joins the room under `room.lock` (registering the connection and sending `connection_opened`'s emits), runs each message through `handle_text`, and leaves through `leave_room`. All three hold the room lock while they decide and send, so a room has one writer and every connection receives events in commit order (ADR 0002).
    - Joining re-checks after taking the lock that the room is still registered.
    - `leave_room` removes a sandbox room only if it is still the registered one.
    - `deliver` builds each event with `make_event` at send time so `seq` follows send order, and adds `position`/`state_version` for emits that carry a domain cursor.
    - Re-exports `ROOMS` and `validate_unit_state` for existing callers.
  - `app/rooms.py`: `GameRoom`, the in-memory `ROOMS` registry, `make_event`, room creation/lookup, default tokens/units, unit validation, and state snapshots. `GameRoom.mode` is `sandbox` (default) or `enforced` and, with `GameRoom.engine` and `GameRoom.seat_credentials`, cannot be reassigned after creation; an enforced room requires a seated engine (`seated_engine`) for the same game id and a sandbox room refuses one. `create_room(..., mode=, engine=)` is server-side only: `POST /games` defaults to sandbox and accepts `mode: "saga"` for the SAGA engine; websocket auto-creation makes sandbox rooms
  - `app/commands/emit.py`: `Emit(event_type, payload, audience, actor_player_id)` with audience `sender`/`room`/`others`, plus the private `error()` helper
  - `app/commands/validation.py`: `parse_envelope` validates every incoming envelope (object, allowed fields, `kind`, `type`, `client_msg_id`, `expected_state_version`, object payload) and, for commands in the schema, the payload against the embedded `PROTOCOL_SCHEMA` via a small JSON Schema subset validator (`schema_error`)
  - `app/commands/dispatch.py`: JSON parsing, envelope validation, and mode-aware routing. `TRANSPORT_HANDLERS` (`PING`) work in every room; sandbox rooms then use `SANDBOX_COMMAND_HANDLERS`, one handler per command returning emits; enforced rooms go to `dispatch_enforced`. Handlers never touch sockets
  - `app/commands/enforced.py`: `dispatch_enforced` refuses `SANDBOX_ONLY_COMMANDS` (`MOVE_TOKEN`, `ACTIVATE_TOKEN`, `ROLL_DICE`, `REQUEST_UNDO`, `RESPOND_UNDO_REQUEST`) before the rules see them and requires an object payload.
    - `CLAIM_SEAT` goes through the engine, then the room issues a resume credential, binds the connection, and sends a private `SEAT_CREDENTIAL`.
    - `RESUME_SEAT` checks a credential and binds the connection to that seat.
    - A connection that already holds a seat cannot claim or resume another one.
    - Spectators cannot issue gameplay commands.
    - A seated connection's command must carry a non-empty `client_msg_id` and an integer `expected_state_version`, and goes to `room.engine.execute` with the seat ID as actor.
    - Committed events are broadcast to the room in stream order with their cursor, then a private `COMMAND_RECEIPT` goes to the sender. A duplicate gets only the original receipt (`duplicate: true`).
    - A rejection is a private `ERROR` with its `code`, message, and `client_msg_id`.
    - `sync_presence` reports the connected seats to the table after every claim, resume, and seat disconnect; `table_snapshot` builds the `TABLE_SNAPSHOT` payload.
  - `app/commands/lifecycle.py`: HELLO and presence notices in every room. Sandbox rooms run the join policy (lobby initiative reset) and leave policy (undo cancellation, initiative reset, active-turn pass). Enforced rooms instead send a private `TABLE_SNAPSHOT` on join; when a seat loses its last connection they send `SEAT_PRESENCE` and commit the pause even if nobody is left. `connection_closed` takes the seat the connection held, read in `game_ws` before removal
  - `app/connections.py`: `RoomConnectionManager` also keeps enforced-room seat bindings (`bind_seat`, `seat_of`, `connected_seat_ids`); removing a connection drops its binding
  - `app/engine/` (generic, no SAGA or room knowledge, ADR 0002):
    - `contract.py`: `Command`, `DomainEvent`, `Plan` (ordered events), `Rejection(code, message)`, the `Rules` protocol (`decide`, `reduce`), and canonical JSON encoding of events
    - `store.py`: `EventStore` protocol and `InMemoryEventStore`. Per-game append-only streams; `append(game_id, expected_state_version, events, receipt_key)` commits all events or none, together with the command's `Receipt` (state version and positions), and raises `VersionConflict` on a stale version or `DuplicateReceipt` on a reused key; `receipt(game_id, actor, client_msg_id)` looks one up; `state_version` counts commits, `position` counts events; stored history is detached from caller objects
    - `runtime.py`: `GameEngine.execute(command)` is one transaction, run in this order:
      1. Look up the dedupe receipt (actor + `client_msg_id`): a same-payload retry returns `Duplicate(receipt)` before any version check, and a different payload is rejected (`client_msg_id_reused`).
      2. Check `expected_state_version` (`stale_version`).
      3. Decide, then reduce the canonical events into a working state.
      4. Draw any `DrawRequest`s from the injected `Rng`, recording and reducing each as a `RANDOM_DRAWN` fact, then call `rules.resume`, for at most 64 rounds. Rules cannot plan `RANDOM_DRAWN`, and rejecting after drawing is a bug that commits nothing.
      5. Commit the events with the receipt, then swap state.

      Rejections, empty plans, reducer failures, and conflicts change nothing. Constructing an engine over an existing stream rehydrates it with `replay`, which never calls `decide` or draws.
    - `rng.py`: `Rng` protocol (`randbelow`), `SystemRng` (`secrets`), `ScriptedRng` (tests; counts draws)
    - the `Rules` protocol is now `decide`, `reduce`, and `resume`; `Command` has `expected_state_version`; `command_digest` identifies a command for dedupe
    - `table.py` (ADR 0001): `SeatedRules` wraps any rules runtime with `TableState` (fixed `seat_ids` `seat-1`/`seat-2`, `claimed_seat_ids`, `status` `seating`/`active`/`paused`, and the wrapped `rules` state).
      - `CLAIM_SEAT` emits `SEAT_CLAIMED`; claiming every seat makes the table active.
      - Gameplay commands need a claimed-seat actor and an active table.
      - The server-only `SYNC_PRESENCE` command (actor `None`; players cannot send it) emits `GAME_PAUSED`/`GAME_RESUMED` only when an active table has an absent seat or a paused table has none.
      - A wrapped runtime that plans a table event raises.
      - `seated_engine(...)` builds an engine around a rules runtime.
    - `credentials.py`: `SeatCredentials` issues one `secrets.token_urlsafe(32)` credential per seat, keeps only its SHA-256 digest, and checks every seat with `hmac.compare_digest`
    - `Command.actor_player_id` is `None` for server-issued commands
    - SAGA rooms use `SagaRules`; generic engine/table tests use the non-SAGA `TallyRules`
  - `app/commands/sandbox.py`: bootstrap rules moved verbatim from `main.py` (`apply_*`, guards, undo history, dice)
- `GET /health` returns status + UTC time.
- `POST /games` creates in-memory room with:
  - random `game_id`
  - `protocol_version = 4` (from `schemas/protocol.json`; the websocket refuses `?protocol_version=` mismatches with `protocol_version_mismatch` and close code 4400)
  - board size `800x500` mm
  - default tokens A/B
  - default passive units `A-warlord` and `B-warlord`, anchored to tokens A/B with no owner assigned yet
- Per-room websocket transport/presence state is isolated in `RoomConnectionManager`:
  - registers/removes websocket connections
  - assigns ephemeral player identities
  - provides player snapshots and connected-player ordering
  - handles broadcast fan-out and stale websocket cleanup
- `WS /games/{game_id}/ws`:
  - accepts connection
  - assigns ephemeral player identity per connection
  - emits `HELLO` event with protocol version, board, token snapshot, unit snapshot, and player list
  - emits `PLAYER_JOINED` to existing clients when a new player connects
  - emits `PLAYER_LEFT` to remaining clients when a player disconnects
  - handles `PING` -> broadcasts `PONG` with echoed payload (`client_time` when provided)
  - includes `actor_player_id` on player-attributed events (presence, movement, dice, and command errors)
  - includes `self_player_id` in `HELLO.payload` for client-local identity
  - includes turn snapshot in `HELLO.payload.turn` (`phase`, `round`, `active_player_id`)
  - includes initiative snapshot in `HELLO.payload.initiative` (or `null`)
  - handles `START_GAME` -> `INITIATIVE_ROLLED` (d20 roll-off, tie reroll, two-player flow)
  - handles `CHOOSE_TURN_ORDER` (winner chooses `FIRST`/`SECOND`) -> `TURN_ORDER_CHOSEN` then `GAME_STARTED`
  - handles `END_TURN` -> `TURN_CHANGED` turn progression
  - emits `INITIATIVE_RESET` in lobby when initiative becomes invalid due to player join/leave
  - includes undo snapshot in `HELLO.payload.undo` and turn transition events
  - while game is running, enforces active-player-only `MOVE_TOKEN`, `ACTIVATE_TOKEN`, and `ROLL_DICE`
  - handles `MOVE_TOKEN`:
    - validates payload shape/types
    - validates integer mm coordinates
    - validates board bounds using token radius
    - mutates room token state
    - broadcasts `TOKEN_MOVED` with updated token + `client_msg_id`
  - handles `ACTIVATE_TOKEN`:
    - validates payload shape/types (`token_id`, `activation_type`)
    - supports activation types: `move`, `charge`, `shoot`, `rest`
    - token cannot be deactivated manually in-turn; repeated activations are allowed and counted
    - `rest` activation is only valid before any prior activation in the same turn
    - broadcasts `TOKEN_ACTIVATED` with updated token + `client_msg_id`
  - handles `REQUEST_UNDO` for latest board action this turn (`MOVE_TOKEN`/`ACTIVATE_TOKEN`)
    - requires active player and exactly one connected opponent
    - enforces one undo request per player turn
    - emits `UNDO_REQUESTED`
  - handles `RESPOND_UNDO_REQUEST` from opponent (`accept: boolean`)
    - emits `UNDO_APPLIED` with reverted token state when accepted
    - emits `UNDO_REJECTED` when declined
    - emits `UNDO_CANCELLED` if pending request is invalidated by disconnect
  - on `END_TURN`, server clears all token activations and includes token snapshot in `TURN_CHANGED.payload.tokens`
  - handles `ROLL_DICE`:
    - validates payload shape/types (`count`, `sides`, optional `modifier`)
    - enforces bounds (`count: 1..20`, `sides: 2..1000`, `modifier: -1000..1000`)
    - rolls server-side via `secrets`
    - broadcasts `DICE_ROLLED` with `rolls`, `total`, `notation`, and `client_msg_id`
  - emits `ERROR` events with a stable `code` (table in `docs/protocol.md`, Errors) for bad input/unknown commands; every envelope and schema-defined payload is validated first (see `docs/protocol.md`, Validation), so handler-level type checks are now mostly a second line of defence
  - cleans up a sandbox room when its last connection leaves; enforced rooms are kept (see `docs/protocol.md`, Enforced rooms)

### Frontend (`apps/web/src/ui`)
- SAGA games (MVP M1/M2): "Create SAGA Game (6 pts)" in the lobby; a room that sends `TABLE_SNAPSHOT` renders `SagaTable.tsx` instead of the sandbox board.
  - `SagaTable.tsx` shows seats with claim buttons. It stores the `SEAT_CREDENTIAL` in `localStorage` (`saga-vtt:seat:<game_id>`) and sends `RESUME_SEAT` automatically after reconnecting. It also has a recruitment form (points per bundle, optional half-bundle exchange), shows both pools and the phase, disables gameplay while paused/disconnected/pending, and offers Refresh table (`RESYNC`).
  - `sagaView.ts` (`deriveSagaView`) is a pure function that folds the latest snapshot plus later events into the view, tracking `state_version` for `expected_state_version` and the domain `position` to ignore already-seen replay events. `SagaDeployment.tsx` loads permitted loadouts from the pack API, displays first-player results, takes the unit-count declaration, and renders zones and individual bases. Players select Place unit, position a cursor-following shadow, then drag whole units or individual figures with advisory cohesion guides. Current-batch units can return to the pool. Only Finish deployment validates and locks the batch; failed finish errors appear beside the controls. Gestures capture the starting state version; the board has zoom/fit controls. SAGA pages hide sandbox dice/undo/turn controls.
  - Each seat shows recruitment submitted/pending separately from connection status. Once the local recruitment is accepted, a waiting message names the outstanding seat; deployment starts automatically after both accepted submissions.
  - The websocket URL carries `?protocol_version=` from the generated `PROTOCOL_VERSION`.
- Opens WS connection for current room.
- Displays connection status, connected players, and event log.
- Event log shows actor attribution using `actor_player_id` plus presence labels.
- Event log defaults to human-readable summaries with an "Advanced (JSON)" tab for raw payload inspection.
- Supports:
  - create room (`POST /games`)
  - set room id manually
  - send `PING`
  - send sample `ROLL_DICE` (`3d6+1`)
  - roll initiative (`START_GAME`) and choose turn order (`CHOOSE_TURN_ORDER`)
  - loser waiting prompt: "Waiting for your opponent to choose..."
  - final assignment prompt: "You are the first player" / "You are the second player"
  - start game and end turn commands
  - activate token from hover actions (`ACTIVATE_TOKEN`)
  - request undo for latest board action and respond to opponent undo requests
  - toggle movement confirmation mode
  - board token drag preview with:
    - immediate send on release (confirmation off)
    - one-token-at-a-time pending move + explicit confirm/cancel (confirmation on)
- Applies authoritative updates from events:
  - `HELLO` token + player snapshot
  - `HELLO` self identity + initiative snapshot
  - `INITIATIVE_ROLLED` / `TURN_ORDER_CHOSEN` / `INITIATIVE_RESET` initiative flow updates
  - `HELLO` / `GAME_STARTED` / `TURN_CHANGED` turn snapshot
  - `PLAYER_JOINED` / `PLAYER_LEFT` player presence updates
  - `TOKEN_MOVED` token updates
  - `TOKEN_ACTIVATED` token activation updates
  - `UNDO_REQUESTED` / `UNDO_APPLIED` / `UNDO_REJECTED` / `UNDO_CANCELLED` undo flow updates
  - `TURN_CHANGED.payload.tokens` token activation resets
- Board UI:
  - SVG board with mm coordinate system
  - local drag preview
  - optional one-token-at-a-time move confirmation workflow to avoid chaotic multi-token pending states
  - mouse-wheel zoom (`50%` to `250%`) with +/- controls and reset
  - drag-background panning when zoomed in
  - touchpad two-finger scroll no longer auto-zooms below 100%; panning remains active only when zoomed in
  - Option/Alt or pinch/Cmd/Ctrl wheel gestures trigger board zoom
  - wheel gestures over the board are isolated from page scroll (page scroll continues normally outside board area)

### Tests
- `services/api/tests/test_rules_provenance.py`
  - verifies registry completeness and rejects invalid registry data (29 mutation cases)
  - checks ADRs follow the template (title, numbering, sections) and that each ADR's recorded D-decisions match the registry's `adr` links
  - checks the registry against `rules-roadmap/rules-coverage.md` (IDs, titles, pages, packages, cited decisions, fingerprint, measurement values), `implementation-plan.md` (package titles, slice IDs, milestones, dependency-graph closure), `decisions-and-source-gaps.md` (decision IDs, resolved status, content-gate rows), and `validation-and-release.md` (regression case areas and order); interpretation citations in coverage sections must match their requirement links
  - verifies the local rulebook PDF against the pinned SHA-256 when present; skipped otherwise (CI)
- `services/api/tests/test_rules_modules.py`
  - verifies module listing/manifests, room selection, passive unit snapshots, and basic unit validation
  - does not verify SAGA gameplay; its recruitment-sized unit validation needs separation from surviving-unit validation in P02
- `services/api/tests/conftest.py`
  - `client` fixture: a `TestClient` entered as a context manager so every HTTP and websocket session shares one event loop, as under a real server
- `services/api/tests/test_connections.py`
  - verifies `RoomConnectionManager` player assignment and snapshots
  - verifies broadcast exclusion and stale websocket cleanup
- `services/api/tests/test_health.py`
- `services/api/tests/test_rooms_and_moves.py`
  - verifies room creation
  - verifies presence join/leave events and `HELLO` player snapshot
  - verifies authoritative token move broadcast to two WS clients
  - verifies authoritative token activation broadcast to two WS clients
  - verifies rest-activation constraint (rest only before first activation this turn)
  - verifies authoritative dice roll broadcast to two WS clients
  - verifies dice payload validation errors
  - verifies game start, turn progression, and active-player command restrictions
  - verifies only initiative winner can choose turn order
  - verifies move undo requires opponent acceptance and one-undo-per-turn limit
  - verifies activation undo rejection leaves board state unchanged
  - verifies non-board actions cannot be undone
- `services/api/tests/test_integration_smoke.py`
  - comprehensive integration smoke test that validates complete game flow
  - tests room creation, player connection, initiative roll, turn order choice, token movement, token activation, turn progression, and round advancement
  - serves as CI smoke test for end-to-end system validation
- `services/api/tests/test_engine.py`
  - commits, state version versus event position, rejections and empty plans changing nothing, reducer failure committing nothing, replay/rehydration without `decide`, live and replay reducers seeing identical canonical events, stale-writer conflicts, all-or-nothing appends, unstorable events, detached history, per-game streams and cursor reads
- `services/api/tests/test_recruitment.py`
  - budgets, illegal budgets, all exchange directions and refusals, stable figure IDs, unit organization sizes/loadouts/pool limits, the enforced-room setup flow to deployment with replay, refusals with codes, rehydration
- `services/api/tests/test_generic_pack.py`
  - base profiles and all seven derived loadouts against `rules-roadmap/generic-warband.md`, no double application or base mutation, illegal equipment, dice rounding, generation thresholds, Warlord rules and no implicit shooting, readiness, invalid pack data refused, pack endpoints
- `services/api/tests/test_validation.py`
  - generated types match the schema file and keep mixed required/optional keys, every command the web client sends validates, payload problems are named, the schema subset (oneOf/null, arrays, `$ref` enums), and enforced-room `RESYNC`
- `services/api/tests/test_transactions.py`
  - draws recorded as facts and resumed, replay without drawing, rules unable to fake draws or reject after drawing or draw forever, draw validation, RNG sources
  - retries returning the original receipt before the version check without redrawing, reused IDs, stale versions refused before deciding, receipts only for commits and per actor, receipts written only with their commit
  - enforced rooms: duplicate gameplay command gets the same receipt and rolls once, two seats cannot act on the same version, the room lock keeps every connection in commit order under concurrent senders, and private traffic never creates domain cursor gaps (while transport `seq` does)
- `services/api/tests/test_seats.py`
  - table rules: seat claims in fixed order, bad claims, gameplay needing a seat and an active table, pause/resume only on real presence changes, players unable to send server commands, replay across pause/resume, rules runtimes unable to plan table events
  - credentials (random, digest-only storage) and connection seat bindings
  - over websockets: reconnecting to a seat with its credential while the game pauses and resumes, extra connections sharing a seat, an enforced game outliving all its connections, filling the table while a seat is away, and credentials never reaching other clients or the event stream
- `services/api/tests/test_room_modes.py`
  - sandbox default, fixed mode/engine/credentials, invalid mode/engine combinations, seated engine required, enforced routing of accepted/rejected commands, refusal of every sandbox-only command without reaching the rules or sandbox state, other commands reaching the rules instead of sandbox handlers, `PING` leaving engine state alone, payload/`client_msg_id` shape checks, identical envelope errors in both modes, sandbox join/leave policies skipped in enforced rooms, and one enforced room over websockets
- `services/api/tests/tally_rules.py`: a tiny non-SAGA rules runtime (`TallyRules`, `TallyState`) used by those tests
- `services/api/tests/test_sandbox_transcript.py`
  - golden transcript of one scripted multi-client session (every command branch, envelope errors, initiative reset on join/leave, undo request/accept/reject/cancel, disconnect turn pass, room cleanup) compared event-by-event (type, seq, actor, payload) with `tests/fixtures/sandbox_transcript.json`
  - deterministic via patched `secrets.token_hex`/`secrets.randbelow`; runs all clients on one event loop, waits for server disconnect handling (the test client otherwise cancels it after the first broadcast), and syncs with a PING from the command's sender
  - regenerate only for intentional protocol changes: `UPDATE_SANDBOX_TRANSCRIPT=1 poetry run pytest tests/test_sandbox_transcript.py`
- `services/api/tests/test_deployment.py`: exact circle/zone boundaries, formation/reference radius, counts 4–7, either first player, dynamic grouping/loadouts, explicit finish, editable/invalid drafts, Warlord/quota/remainder validation, locked earlier batches, return/reform identity conservation, dedupe/stale edits/finish, audited draws, rehydration, websocket broadcast/resync/pause/resume.
- `services/api/tests/test_activation_response.py` plays reduce, accept, and cancel end to end, checks replay and every payload against the schema, and writes `apps/web/tests/fixtures/response.json`; `apps/web/tests/response.test.mjs` mirrors it (window open/close, `reduced`, the S hint, a cancelled activation not counted).
- `services/api/tests/test_warlord_rules.py` covers Determination, We Obey (I05), a cancelled grant, and Pride, and writes `apps/web/tests/fixtures/warlord.json`; `apps/web/tests/warlord.test.mjs` mirrors it and checks `freeGrants`. Its Resilience and Bodyguards tests (RC14, RC15) write `apps/web/tests/fixtures/prevention.json`, mirrored by `apps/web/tests/prevention.test.mjs` with the `casualties.ts` preview arithmetic.
- `apps/web/tests/sagaView.test.mjs` (`pnpm test:web`, also in CI): actual web reducer versus the API-produced `tests/fixtures/deployment.json`, duplicate replay after a snapshot, snapshot recovery, and event immutability. `test_deployment.py` verifies that the fixture still matches API output; regenerate intentionally with `UPDATE_DEPLOYMENT_FIXTURE=1 poetry run pytest tests/test_deployment.py` from `services/api`.
- `apps/web/tests/deploymentDraft.test.mjs`: compact cursor ghost geometry, group and single-figure dragging without source mutation, board clamping, and exact advisory zone/overlap/cohesion feedback. Ten web tests run in CI across preview helpers and the server-backed view fixture.
- Manual browser validation (Chrome against a scripted WebSocket opponent) completed placement, whole-unit dragging, individual rearrangement, incomplete-finish rejection, last-placement remaining editable, and finish/locking through `ready`. No automated DOM/browser suite exists yet.

## Docs vs Code Notes
- Docs often describe "starter/placeholder" behavior.
- Current code already includes token movement command/event path and room creation endpoint.
- When planning new work, treat implementation state above as canonical unless code changes.

## Future Goals (From Roadmap)
1. Shared tabletop polish:
   - pan/zoom polish (basic controls implemented)
   - better token placement/selection ergonomics
   - move preview + explicit confirm UX refinement (basic one-token confirm flow implemented)
2. Basic scenario loop:
   - activation markers (implemented: repeatable typed activations with per-turn count/last-type tracking)
   - richer action log UI
3. Rules-module interface:
   - explicit `RulesModule` boundary
   - keep core usable with the SAGA Core module first
4. Accounts/persistence:
   - database-backed games/events/snapshots
   - replays and spectators

## Next Recommended Tasks
- Follow `rules-roadmap/README.md` and the P00-P15 plan; the old Phase 0-10 numbering is superseded.
- The owner supplied the generic battle board on 2026-11-30, so G01 is satisfied. Five basic abilities (activate Hero/Hearthguards, Warriors, Levies; Combat Bonus; Activation Pool) are recorded in `rules-roadmap/generic-warband.md#generic-battle-board` and the pack's `battle_board.json`. Named faction sources are later work.
- P00, P01, and P02.1 are complete. Priority now is a playable MVP (owner, 2026-11-30). P02.2 and MVP M1/M2 (seats, recruitment, exact round-base Clash deployment, projection and web placement) are done. Follow `rules-roadmap/mvp-plan.md`: next is M3 (Orders/Activation turn loop with the generic board and fatigue), M4 (terrain), M5 (combat), M6 (end of game). Record each MVP simplification there. The generic board is recorded, so the Orders/Activation loop can be built from it.
- Every slice from now on updates requirement status/evidence, regression case status/test paths, and slice status in `services/api/app/rules/provenance/data/`. When a new source ambiguity appears, add an open Q-question or an I-interpretation there rather than hiding it in code.
- Apply corrected Q05 throughout P10/P11: definition-level close-ranks prohibitions include Improvised Projectiles; test every listed restriction, combinations, additional restricting definitions, and an eligible ordinary foot defender.
- Use P02-P03 for source-backed base profiles, inherited rules and derived equipment characteristics, actual ownership, recruitment versus surviving-unit validation, individual figures, and exact geometry. Follow corrected Q06 and the generic-warband tables; passive metadata does not count as completed rules enforcement.
- **Complete remaining Phase 1 adoption and begin Phase 2 cleanup** (remove remaining duplicate inline protocol types/parsers in `apps/web/src/ui/App.tsx` and `services/api/app/main.py`).
- Add WS reconnect/backoff client wrapper with resync behavior.
- Enforced rooms pause on disconnect (P01.2); sandbox rooms still auto-pass the disconnected active player's turn, by design (ADR 0001). Durable resume is P14.
- Expand dice UX (custom notation input + richer readable log details/filters for `DICE_ROLLED`).
- Add deployment workflow with explicit manual approval gate for production (CI step 4).
- Record further ADRs as P01-P03 introduce protocol/state decisions not covered by 0001-0005; P03.3 must amend ADR 0004 with the geometry tolerance bound.
- Decide whether to adopt ruff's wider default rules (UP/SIM/B/RUF/I families; about 138 findings, mostly auto-fixable) in a dedicated cleanup PR.
- Extend the sixteen web preview/view tests with browser interaction smoke tests for the deployment drag/finish and M3 dice/move flows (the M3 panel has not been clicked through in a browser yet).
- Web dev servers can target another API with `VITE_API_PORT` (default 8000); the API's CORS list still names only ports 5173, so a second web server needs its origin added locally.
- The MVP (M1-M6) is complete. Close ranks (P10.2), fatigue use on activation (P08.1), the Warlord's Determination, We Obey, and Pride (P11.1), Resilience and Bodyguards (P11.2), and bent L moves for horses (P08.2) followed, so the generic warband's rules are complete apart from Presence, which has nothing to count yet. Owner UX feedback (2026-12-28) comes first: board rotation (own edge at the bottom by default) and a measuring tool, a player-directed withdrawal (p.28: the first figure goes S directly away; the player places the rest), and a visual pass on the board. Then durable games (P14), because a restart loses every game; then combat depth (P09/P10), reactions (P05; RC07 then becomes testable), Warlord and equipment special rules (P11), full geometry and shaped terrain (P03/P04), remaining setup options (P07), and durable games (P14). A destroyed Warlord scores 4 + 1 (owner, 2026-12-26; I04) (Clash turn limit, zero-generation defeat, scoring).

## Open Decisions / Risks
- The provenance registry mirrors the roadmap documents; editing a requirement's pages/packages/title, a package heading or slice list, or the decision table without updating the registry fails `test_rules_provenance.py`. Decision links on R27-R34 and some core D-links (R01, R02, R04, R05, R07, R25) are curated in the registry and not cited inline in `rules-coverage.md`; tests only require the doc's citations to be a subset. Regression case requirement/slice links are likewise curated; the "Distance label C" row was added to the validation table so Q01 has a recorded case.
- M1/M2 enforce SAGA recruitment and round-base Method A deployment only. The d20 initiative, 800x500 mm board, token activations, generic dice, and permissive movement belong to sandbox. M3 adds the SAGA turn loop with move/rest/manoeuvre only; the game is not complete until combat (M5) and the end of game (M6).
- The generic warband is the initial target; named faction lists/boards are no longer an initial implementation gate. The generic battle board is recorded; its activation economy and behavior remain to be implemented before a complete game can be claimed. Troop values and special rules now come from CORE-2022 pp.44-47 and referenced equipment sections; earlier generic numerical overrides are superseded. Base Armour must remain separate from derived modifiers. Shooting characteristics do not grant ordinary ranged actions to loadouts without a weapon.
- Owner rulings resolve Q01-Q11. Deployment quota/counting is scenario-defined; Clash fixes only the first player's declared total unit count before deployment, not future groupings/equipment. Do not impose that procedure globally. Close ranks is only against charges, never shooting; corrected Q05 forbids it for Improvised Projectiles and the other listed equipment/status categories. Restrictions are extensible; the earlier Improvised Projectiles permission is superseded. Do not reopen these rulings; future source gaps must be tracked separately.
- The final review supports starting P00/P01 against the supplied book and owner rulings. Generic board costs/effects are recorded (G01 satisfied); handler behavior remains unfinished. Official FAQ currency is unverified. P03 must prove geometry feasibility/tolerance behavior, and production release remains gated on complete selected pack/scenario capabilities. Development SAGA rooms are allowed by the owner's MVP-first direction. A roster preview is not evidence of playable rules enforcement.
- Seats, hashed resume credentials, serialized transactions, event replay/resync, disconnect pause, and per-figure deployment ownership are implemented. Durable storage remains P14. Presence IDs remain ephemeral; gameplay ownership uses stable seat IDs. Connected players alone do not complete recruitment: each distinct seat must have an accepted submission, now shown explicitly in the UI.
- Draft geometry may temporarily be invalid and is identified by `deployment.editable_unit_ids`; only explicit finish proves legality and locks that batch. The browser's previews are advisory. Prior finished batches cannot be edited when the first player returns for their remainder.
- M2 fixes Method A and round 25/40 mm bases, with no terrain/barriers/corridors or nonround geometry. Full P03/P07 slices remain `in_progress`; do not mark them complete from this MVP subset.
- M5b charge placement is a sampled heuristic (suggestion) plus validation that does not prove maximal approach; withdrawal is a block translation. Close ranks covers the generic pack's bows and horses; RC13's other prohibited equipment needs packs that define it.
- The fatigue window on activation always waits for the opponent, even when the answer is obvious. There is no timeout or auto-accept, so a slow opponent stalls the turn (a paused game also stalls it, as intended). Limiting a move that terrain already slows to S is allowed but changes nothing (p.32 calls it redundant); the UI does not warn.
- Pride uses the charge suggestion to decide whether an enemy Hero is in reach. The suggestion is a heuristic, so a Hero it cannot place a charge against does not force the Warlord, even if some hand-placed charge would reach. We Obey never targets the Warlord itself (I05, confirmed by the owner).
- Bodyguards Hearthguards must keep their own unit's VS chain, so a redirection that would split them is refused even when the figure is within S; the eligible figures are highlighted violet in the casualty step.
- M5a sight uses centre lines; destroyed units are dropped from `units` with no per-figure loss ledger yet (M6 scoring needs one).
- M4 terrain pieces are circles; height and cover do nothing yet; no impassable terrain. Terrain setup is part of the deployment stage list (`terrain`).
- M3 movement validates own-unit figures at final positions only. Since 2026-12-28 an L move may turn once after a full M (`vias`; first-leg tolerance 1 q); ordered per-figure movement and terrain corridors still belong to P03/P08.2. The web move hint checks the leg lengths, terrain and end positions; only the server checks every path for crossings and gaps. The gap rule uses the convex region between two same-unit bases. Repeated-activation fatigue is per unit per player turn; activations in the opponent's turn (reactions) do not exist yet. Turns never end (no Clash limit until M6).
- In-memory room state means process restart loses all games.
- The websocket handler is now transport-only; command dispatch and join/leave policy live in `app/commands/`. The sandbox leave policy still auto-passes the active player's turn (by design; enforced rooms pause instead), and all room command/join/leave handling is serialized under the room lock.
- Enforced SAGA rooms still send a sandbox-shaped HELLO before the authoritative SAGA `TABLE_SNAPSHOT`. Treat only `TABLE_SNAPSHOT.game` as the SAGA board/units; passive HELLO units/tokens are sandbox scaffolding. A reducer exception closes the connection without committing.
- The room lock is held while events are sent, so one slow client slows its whole room. Engine draws come from `SystemRng` unless a room's engine is given another `Rng`. Sandbox `ROLL_DICE` and initiative still use `secrets` directly; they are bootstrap-only and refused in enforced rooms.
- Receipts live in memory with their streams and grow without bound per game; durable receipts and retention are P14.
- Seat limits:
  - Enforced rooms are kept forever once created; there is no retention policy or cleanup yet.
  - Seat credentials, like the rooms and their streams, are lost on restart (durable in P14).
  - There is no rate limit on `RESUME_SEAT` guesses (credentials are 256-bit) and no cap on spectators.
  - Credential issuance happens right after the `SEAT_CLAIMED` commit rather than inside it; P14 must store the digest in the same transaction.
- Test harness: leaving a websocket context in the test client cancels the server task after its first send, cutting disconnect handling short. Tests that check several disconnect messages must `close(1000)` the socket and read the other clients before leaving the context (see `Client.close` in `test_seats.py` and the transcript's `disconnect`).
- `InMemoryEventStore` streams are not removed with their room and are lost on restart; durability is P14.
- Test harness: a `TestClient` used without `with` gives every websocket its own event-loop thread, so server handlers for different clients run on different loops and a cross-loop broadcast can lose a wake-up and hang. On CI's Python 3.11 with locked dependencies, `main` hung in about 12% of full-suite runs (7 of 60), always in multi-client tests. All API tests now use the shared `client` fixture in `services/api/tests/conftest.py`, which enters `with TestClient(app)` so every connection shares one loop; new websocket tests must use it.
- Generated protocol types are partially adopted. Incoming commands are now schema-validated, but outgoing events are not, and the web client still has its own parsers; full Phase 2 duplicate-type cleanup is still pending. Sandbox handler error messages for bad payload types are now mostly unreachable (schema errors come first).
- Sandbox passive units retain nullable owners and token anchors. Committed SAGA units have stable seat ownership and individual bases; future dice/activation rules must use those units.
- Rules-module work may use canonical game names/labels for units, terrain, special rules, battle-board abilities, scenarios, and similar terms. The remaining content boundary is copied prose, published examples, battle-board layout, artwork, and other expressive source material.
- Full rules enforcement will require richer unit geometry than the current single-token movement model, including formation, base footprint, contact, line-of-sight, terrain overlap, and casualty-removal validation.
- Extend the existing q-coordinate geometry using SAGA range labels (`VS`, `S`, `M`, `L`, multiples and ordered sums) and exact imperial conversions; do not copy sandbox whole-mm rounding into new rules.
- Dependabot auto-merge relies on CI as its only safety gate. The web preview helpers and reducer have ten runtime tests; DOM/browser interaction regressions still lack automated coverage.
- Auto-merges are performed with `GITHUB_TOKEN`, which does not trigger the `push` CI run on `main`; the PR's CI run is the only check for those commits.
- The `security` CI job is advisory: audit and bandit findings emit warnings and never fail the job.
- Dependabot vulnerability alerts and security updates are intentionally disabled until the app reaches MVP; only scheduled version updates are active.

## Quick Session Bootstrap (for agents)
1. Read this file.
2. Read `docs/llm-playbook.md`.
3. Open:
   - `services/api/app/main.py`
   - `apps/web/src/ui/App.tsx`
   - `apps/web/src/ui/Board.tsx`
4. For engine work, read `rules-roadmap/README.md` and select the next prerequisite-complete Pxx slice; use `docs/roadmap.md` for broader product work.
5. If behavior changes, update this file before ending the session.
