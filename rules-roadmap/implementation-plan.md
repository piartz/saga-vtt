# Game Engine Implementation Plan

**Status:** planning only, 2026-11-24. Baseline: `f1cd5c6`. This replaces the older Phase 0-10 outline. Work packages are not single large pull requests: implement the numbered slices in each package independently and apply the [iteration playbook](iteration-playbook.md).

## Scope and completion

Deliver a server-authoritative, two-player game from room creation to an immutable result, implementing core mechanics with the generic warband's owner-selected loadouts and source-backed profiles first, followed by sourced faction packs. Include recruitment, base/figure geometry, all core terrain and deployment options, Orders/SAGA dice, complete supported battle boards, four activations, manoeuvres, fatigue, shooting/melee/withdrawal, equipment/Hero rules, optional battlefield chaos, scoring, reconnect, save/resume, and usable UI. [R01-R34](rules-coverage.md) are the coverage checklist.

Begin with [the generic warband](generic-warband.md); no named faction sources are required to implement its profiles or core engine. Complete generic play uses the owner's generic battle board (2026-11-30, [generic board](generic-warband.md#generic-battle-board)); do not invent further costs or unlimited free actions. Faction sources are required only for later selectable faction content. Additional books/content are separate packs with their own acceptance lists. No undocumented rules shortcuts, manual state edits, or client-authoritative calculations are permitted in the completed game.

## Baseline audit and migration obligations

| Current evidence | Reuse | Required change |
| --- | --- | --- |
| `app/main.py`, `connections.py` | Room transport, presence, validation patterns, existing WS tests | Extract dispatch; stable seats; serial transactions; current active-player blanket check cannot gate reactions |
| `app/rules/types.py`, `registry.py`, `saga_core.py` | Module discovery and passive manifest | Executable runtime, capability/version contracts; classify metadata as provisional |
| `validate_unit_state` and `Unit` | Basic ID/type/owner shape | Separate recruitment from in-game validity; current minimum rejects surviving sub-four units; per-figure geometry |
| Default A/B tokens and ownerless Warlords | Sandbox fixtures | Real roster/deployment and ownership; no seeded demo figures in enforced games |
| 800 x 500 mm board, whole-mm tokens | SVG viewport and drag previews | Scenario-sized table and exact imperial measurement configuration; versioned fixed-point migration |
| d20 initiative, winner chooses order | Sandbox flow only | Clash d6 first player and explicit tie adaptation; no choice of first/second in that scenario |
| Connection-list turn rotation and disconnect auto-pass | Presence notifications | Fixed seat order; pause/rejoin without changing turn; keep games when sockets close |
| `ACTIVATE_TOKEN` counters | Sandbox markers | Activation grant/cost/resolution; separate counters for rest, repetition, consecutive shooting, cancelled actions |
| `ROLL_DICE` count <=20 | RNG service seed implementation | Structured rule rolls, ordinary/SAGA distinction; melee may roll 32 attack dice |
| Terrain manifest `adds_fatigue_on_entry`, generic cover/LOS booleans | Discovery API shape only | Finishing versus crossing; independent height/difficulty/cover/size and geometry queries |
| Manifest `melee-reaction`, `survival_points`, `slaughtering_points` | Existing IDs need compatibility handling | Core keyword is Melee for either role; Clash uses massacre scoring; verify/replace labels with schema migration |
| Timing manifest `repeatable_per_turn` | Timing labels only | Usage limits belong to individual abilities and basic/advanced classification, not a shared timing keyword |
| `make_event` increments seq for private/shared responses | Envelope concept | Durable domain event cursor and state version separate from transport sequencing |
| Token-only undo | Sandbox feature | Transaction-aware safe undo; disable bypass in enforced play |
| `test_integration_smoke.py` | Transport regression suite | Currently tests only a bootstrap turn cycle; add real setup-to-result suite |
| App/Board generated types plus local parsers | Protocol generation and board controls | Remove duplicated shapes incrementally; add runtime validation and browser tests |

No source, schema, or runtime behavior changes in this planning branch. Update `docs/protocol.md` and `docs/data-model.md` when implementing their actual changes, not as though these proposals are already live.

## Milestones and dependency order

| Milestone | Packages | Demonstration |
| --- | --- | --- |
| M0: Reliable substrate | P00-P03 | Versioned source/config, deterministic commands, stable seats, legal roster and exact figure geometry |
| M1: Setup and orders | P04-P07 | Legal terrain/deployment, pregame dice, both Orders reaction windows, persisted choices |
| M2: Full core actions | P08-P11 | Movement/rest, shooting, charges/melee/withdrawal, fatigue and all core equipment/special rules |
| M3: Complete supported game | P12-P13 | Approved generic gameplay content and all core scenario end/chaos/scoring paths; faction packs follow later |
| M4: Release-ready online play | P14-P15 | Durable recovery, full browser game, replay agreement, verified source questions/content |

Dependency graph (an arrow means prerequisite):

```mermaid
flowchart LR
    P00 -->|baseline P00.1| P01 --> P02 --> P03 --> P04
    P01 --> P05
    P02 --> P05
    P05 --> P06
    P04 --> P07
    P06 --> P07
    P03 --> P08
    P04 --> P08
    P05 --> P08
    P06 --> P08
    P08 --> P09 --> P10 --> P11
    P07 --> P12
    P11 --> P12
    P07 --> P13
    P11 --> P13
    P12 --> P13
    P13 --> P14 --> P15
```

This is a safe default execution order, not a request for concurrent work. Specify the generic activation/board model in P00 alongside the source-backed profiles and chosen loadouts; later faction source collection is independent of starting the engine. P01 establishes a storage interface early; P14 supplies production durability. Every package includes narrow UI and snapshot support, so P15 is integration work rather than the first frontend implementation.

## P00 - Source baseline and decisions

**Depends on:** none. **Covers:** provenance for all requirements, especially R01/R33.

1. `P00.1`: Create the machine-readable source/requirement registry from [coverage](rules-coverage.md), pin source hash, and record selected digital conventions. Preserve open questions as unresolved; do not claim official FAQ verification.
2. `P00.2`: Apply recorded owner rulings Q01-Q11 without reopening them, including corrected Q06 for source profiles and Q11 for Clash's declared unit count. Record the explicit source interpretations in coverage, including the p.26 pre-pool cap taking precedence over p.29's example. Start with the seven generic loadouts; record the still-needed generic board/activation specification. Collect named faction sources only for later packs; do not gate generic profile work on them.
3. `P00.3`: Add capability/source support status to module metadata design, confirm pack storage/validation format, and record the geometry/protocol/state decisions as ADRs when implementation begins.

**Touch:** `rules-roadmap/`, the source/requirement registry at `services/api/app/rules/provenance/data/`, `docs/adrs/`; metadata schema only if needed in that slice.

**Status:** `P00.1` complete: the registry indexes sources (CORE-2022 pinned by SHA-256), R01-R34, D01-D15/Q01-Q11, P00-P15 slices, and the selected measurement/tie-break conventions, validated by `services/api/tests/test_rules_provenance.py`. `P00.2` complete: interpretations I01-I02 (p.26 pre-pool cap over the p.29 example; unitless shooting pools), content gates G01-G06 (G01, the generic board/activation economy, blocks P12.1-P12.3), and regression cases RC01-RC16 covering every owner ruling and interpretation (RC17 for interpretation I03 followed with M3). `P00.3` complete: capability/support-status metadata design in `rules-module-design.md`, pack storage at `services/api/app/rules/packs/<pack-id>/<version>/` validated by strict JSON models, and ADRs 0001-0005 in `docs/adrs/` linked from D01-D03, D06-D10, and D12-D14. **P00 is complete**; the geometry tolerance bound is assigned to P03.3 by ADR 0004.

**Exit:** every planned rule has a source and owner package; unresolved questions explicitly gate affected conformance. Do not defer a basic-engine design decision to “decide later” when this plan already selects a default.

## P01 - Command runtime, identity, event ledger

**Depends on:** P00.1. **Covers:** R27-R30/R32 foundation.

1. `P01.1`: Extract dispatch from the WS loop, introduce deterministic reducer and in-memory event-store adapter; preserve sandbox regression behavior. Add explicit sandbox/enforced routing boundary.
2. `P01.2`: Stable seats and private resume credentials; separate presence/spectators; fixed seat order; enforced rooms pause on disconnect and survive empty connections.
3. `P01.3`: Per-room serialized transactions, typed schema validation, dedupe receipts checked inside the transaction, expected versions, domain event cursor, full snapshot/resync, injected RNG interface. Verify both generators preserve the schema constructs introduced, including mixed required/optional fields; generated types alone do not validate incoming JSON.
4. `P01.4`: Block legacy token/roll/undo commands from bypassing enforced rules; protocol-version handshake for changed identity/envelopes.

**Touch:** `app/main.py`, `connections.py`, new `app/engine/`, `app/commands/`, schema/generators, web connection/store, transport tests.

**Status:** `P01.1` complete. Part 1 extracted dispatch and join/leave policy from the websocket handler into `app/commands/` and room state into `app/rooms.py`, with no behavior change, guarded by the golden transcript in `services/api/tests/test_sandbox_transcript.py`. Part 2 added `app/engine/`: the decide/reduce contract, an in-memory event store whose `state_version` counts commits separately from the per-event `position` cursor, and a runtime that commits before replacing live state and rehydrates by replay. Rooms now have an immutable `sandbox`/`enforced` mode. Enforced rooms send every non-transport command to their engine and refuse the bootstrap token, dice, and undo commands; sandbox stays the default and the only mode clients can create. `P01.2` complete for enforced rooms: two fixed seats (`seat-1`, `seat-2`) wrap the rules runtime in `app/engine/table.py`; a connection claims a seat and privately receives a 256-bit resume credential, stored only as a SHA-256 digest; `RESUME_SEAT` rebinds a new connection; several connections may share a seat; spectators cannot issue gameplay commands. A seat losing its last connection pauses an active game and its return resumes it, both as domain events; enforced rooms outlive their connections. Sandbox rooms keep ephemeral identities and today's behavior. `P01.3` complete. Part 1, for enforced rooms: a per-room lock runs each command and sends its events before the next; rules request draws that the engine takes from an injected RNG and records as `RANDOM_DRAWN` facts before `resume`; dedupe receipts are committed with their events and checked before `expected_state_version`; domain events carry `position` and `state_version`, and snapshots carry both. Part 2: every incoming envelope and schema-defined payload is validated against the embedded schema in every room; the Python generator keeps mixed required/optional fields; `RESYNC` replays missed domain events privately and sends a fresh table snapshot. A projection of rules state joins snapshots once a real rules runtime exists (P02). `P01.4` complete: the sandbox-only command refusal from P01.1, a stable `code` on every `ERROR`, and a protocol-version handshake (`?protocol_version=` on the websocket URL, version 2, generated from the schema) that closes mismatched clients with code 4400. **P01 is complete.**

**Exit/tests:** duplicate accepted command has one result and one RNG consumption; malformed/unauthorized/stale intents cannot mutate; retry is recognized before stale-version check; concurrent clients cannot spend the same resource; rejoin preserves ownership/turn; private traffic cannot create false replay gaps. Existing sandbox tests pass. Full durability is still explicitly pending P14.

## P02 - Profiles, warbands, figures, and roster UI

**Depends on:** P01. **Covers:** R02-R03, R20/R24 model.

1. `P02.1`: Implement the four CORE-2022 base profiles and seven chosen generic loadouts first. Store immutable base Armour and rational melee/shooting Aggression, inherited special-rule IDs, and generation thresholds; derive equipment modifiers and the Levy no-ranged-weapon melee exception separately. Register all six Warlord rules and horse/bow policies for full enforcement in P08-P11. Keep Hero class/Warlord role and physical/effective counts distinct. Preserve legacy manifest compatibility through versioning.
2. `P02.2`: Recruitment ledger, point bundles/single exchange, faction validation hooks, unit organization, individual figure/base state, stable owners. Undeployed figures belong to the recruitment pool; original unit identity/count becomes immutable on deployment commitment.
3. `P02.3`: Roster editor/import validation and unit inspection. Ordinary surviving count permits 1..3; destroyed units retain ledger identity and cannot act.

**Touch:** rules/domain state and schema; new roster tests/components; default room fixture construction.

**Status:** `P02.1` complete. The generic pack is at `services/api/app/rules/packs/generic/1/` (draft): four base profiles, Horses and Bows, seven loadouts, and the six Warlord rules, with CORE-2022 citations checked against the registry. `app/rules/packs` derives characteristics (each equipment modifier applied once, with a breakdown; the Levy no-ranged-weapon exception), dice pools, and generation thresholds. It also registers every rule and equipment policy as a capability (`missing` until enforced) and computes readiness: preview-ready, not enforced-ready (unenforced capabilities, open G01). `GET /rules/packs` and `GET /rules/packs/{id}/{version}` expose it. The passive `saga-core` manifest is unchanged. The owner's generic battle board (G01, satisfied 2026-11-30) is stored as `battle_board.json`: face classes for d6 results and the five basic abilities with costs, timings, and effect handler IDs, whose behavior is `missing` until P05-P12. `P02.2` complete: `app/rules/saga/` is the first SAGA rules runtime on the engine (`SagaRules`, `SagaState`, `saga_engine`). Each seat submits `SUBMIT_RECRUITMENT` once: exactly the configured points (4..8, default 6) in whole bundles, the free Warlord, and at most one half-bundle exchange. The pool holds figures with stable IDs per seat (`seat-1/levies/3`), and the game moves to deployment when both seats have recruited. `organize_unit` checks a unit drawn from the pool (loadout legality, Warlord alone, troops 4..12, enough figures); deployment commits it in P07.

**Exit/tests:** no ownerless deployed units; valid and invalid budgets/groupings; exact one Warlord; profile versus equipment legality; subminimum survivors; undeployed recruitment pool can form legal units during scenario steps; committed units cannot be retroactively regrouped. Generic Levies without ranged weapons derive Armour 4 / 4 and melee Aggression 1/2; bow Levies derive Armour 3 / 3 and melee Aggression 1/3, with shooting Aggression 1/2. Mounted Warlord/Hearthguard Armour derives 5 / 4 once from base 5. All six Warlord rule IDs and troop generation thresholds are present; shooting stats do not grant ranged actions. The approved generic roster is available for preview/configuration; enforced play stays gated on complete pack/scenario capabilities in P12/P13. Synthetic fixtures remain internal to conformance tests.

## P03 - Exact geometry and formation

**MVP progress (2026-12-01):** M2 implements exact q circle queries, Method A deployment regions, VS deployment connectivity, final S/M reference checks, and ghost/drag individual-base placement UI with editable batches until explicit finish. P03.1-P03.4 remain `in_progress`: nonround shapes, general measurement arithmetic, movement corridors, LOS, and deterministic contact/withdrawal feasibility are still required. See [MVP limits](mvp-plan.md#m2-status).

**Depends on:** P02. **Covers:** R01/R04 and queries for R05/R14-R19.

1. `P03.1`: Fixed-point conversion, C-to-S distance normalization, and band/inch measurements, circular/nonround bases, within/entirely-within predicates, board bounds. Version coordinates once; render all measurements from the same config.
2. `P03.2`: Connected formation graph, reference validation, ordered placements with distinct ordinary-move/charge/deployment neighbor checks, obstacles/inter-figure barriers, swept corridors and end rotation.
3. `P03.3`: LOS segment/terrain queries, deployment-region helpers, bounded deterministic contact/withdrawal feasibility approach with documented numerical tolerance and adversarial tests.
4. `P03.4`: Board renders individual bases and selection/group previews; add read-only ruler/range/formation diagnostics and non-drag placement inputs.

**Touch:** new `app/geometry/`, policy adapters in rules, `Board.tsx`, geometry fixtures/tests.

**Exit/tests:** threshold equality/one quantum either side for exact imperial bands and inch distances; rotations cannot create movement; no path tunneling; disjoint clusters fail; source/target edge sight; deterministic placements. P03.3 must demonstrate feasibility checking, not label a heuristic failure “impossible.” No aggregate-unit-footprint shortcut for enforced play.

## P04 - Terrain engine and catalog

**Depends on:** P03. **Covers:** R05, terrain portion R06.

1. `P04.1`: Independent traits and curated footprints; all seven Clash presets; impassable primitives; size/count restrictions using the owner-confirmed S minimum small-terrain width (Q01).
2. `P04.2`: Path-wide unit restrictions, partial/full containment, high-terrain sight queries, terrain fatigue hooks and horse-specific contribution.
3. `P04.3`: Terrain placement preview, authoritative rejection reasons, trait/cover overlay, setup locks.

**MVP progress (2026-12-25):** M4 implements the seven Clash presets with independent traits, circular small/large footprints with the size limits, setup placement/move/final offer with exact S spacing and M moves, whole-unit S slowing, dangerous and horse terrain fatigue, open-terrain manoeuvres, and the setup/board UI. Shaped footprints, impassable terrain, sight, and cover effects remain, so P04.1-P04.3 and P07.2 stay `in_progress`.

**Touch:** rules terrain policies/catalog, geometry tests, schema, board terrain UI.

**Exit/tests:** crossing versus finishing; one figure slows whole unit; no cover from partial containment; hill blocks through-sight without slowing; rocky ground slows/protects without height; large-only/count rules; dangerous and uneven remain distinct traits.

## P05 - Resolutions, choices, and ability primitives

**Depends on:** P01-P02. **Covers:** R08/R10-R12/R31 infrastructure.

1. `P05.1`: Serializable resolution stack, choice lifecycle, actor/role permissions, parent resumption, two-pass alternating window, empty-window progression.
2. `P05.2`: Typed ability costs, trigger IDs, restrictions, effect order/dependencies, captured/deferred values, durations, explicit overrides; deterministic RNG continuations. Carry the combat rule coupling ability prohibitions to fatigue use, with the explicit mercenary exception; distinguish it from having no allocated ability dice.
3. `P05.3`: Generic pending-choice/priority panel, effect ordering UI, read-only opponent state, resync during nested choice.

**Touch:** engine resolutions, rules effects/timings, schema, choice UI, unit/integration tests.

**Exit/tests:** nonactive player can respond only to owned choice; duplicate/stale/wrong-trigger responses fail; pass/act/pass/pass works; one Activation/Reaction per occurrence; effects use correct priority and duration; no callback/closure in snapshot. Core runtime does not inspect faction names.

## P06 - Turn and Orders/SAGA dice

**Depends on:** P05 and P02. **Covers:** R08-R10, R01 dice arithmetic.

1. `P06.1`: Turn IDs/counters and explicit Orders substates, generation query, exactly-eight inventory, retained allocation reclaim, initial symbol roll.
2. `P06.2`: Allocation cost groups, Orders effects/extra rolls, two opponent reaction windows, basic/advanced placement and trigger limits.
3. `P06.3`: End-Orders cleanup, retained allocations, turn expiry/reset, board/dice tray and phase controls. Expose scenario turn-start/end hooks; P13 supplies complete termination.

**MVP progress (2026-12-09):** M3 implements turn IDs and steps, generation, the eight-die inventory with take-back before rolling, single-die allocation, Activation Pool, end-of-Orders cleanup, persistent placed dice, and the board/dice UI. Orders/Reaction windows, multi-die costs, advanced-ability limits, and scenario turn hooks remain, so P06.1-P06.3 stay `in_progress`.

**Touch:** rules turns/dice/abilities, schema/events, board panel/phase UI.

**Exit/tests:** threshold changes after casualties; no ninth die; reclaim all of multi-cost; carry-over/reallocate/trigger counters; independent ordinary/SAGA rerolls; active effects and fatigue survive appropriate boundaries; cannot activate during Orders.

## P07 - Complete setup flow

**Depends on:** P04 and P06. **Covers:** R03/R06-R07, R26 setup.

1. `P07.1`: Game configuration and both-player option agreement, recruitment totals with unassigned troops, correct table/edges, Clash first-player procedure with coin-toss tie-break.
2. `P07.2`: Alternating terrain placement, legal reposition after three, opponent final offer, immutable terrain lock.
3. `P07.3`: Deployment die/adjustment and A/B/C zones; scenario-defined quotas and order. For Clash, record the first player's declared final N including Warlord, require ceil(N/2) in the first batch including Warlord, then opponent-all and floor(N/2) remainder (Q11). Form units and select equipment at each opportunity; validate every figure and feasibility of the remaining pool/count. Do not impose this sequence/count declaration on other scenarios or freeze future unit groupings.
4. `P07.4`: Second-player three-die pregame allocation, chaos setup hooks, readiness/start barrier. Provide full setup wizard and step back only before its committed/revealed boundary.

**MVP progress (2026-12-09):** M3 adds the Clash pregame (second player rolls and places three dice, no triggers) and the transition into turn one; P07.4 is `in_progress` (chaos hooks and a start agreement remain). M2 (2026-12-01) implements the recorded d6/coin first-player procedure and Clash declaration/quotas, dynamic pool-to-unit drafts, explicit finish/handoff with geometry/feasibility checks and batch locking, Method A zones, and drag deployment UI. P07.1/P07.3 remain `in_progress` for option agreement and deployment-method selection/Methods B/C. Pregame dice and the start barrier are still pending; `ready` is the current post-deployment checkpoint.

**Touch:** scenario setup module, state/schema, setup wizard, geometry/integration tests.

**Exit/tests:** both edge orientations for each method; odd/even declared count and quota; reject impossible remaining partition; no out-of-zone base sliver; no missing figure; no pregame ability triggering; wrong setup actor rejected. The start transition enters actual Orders when selected capabilities are complete; until then exercise it only with internal fixtures, not a falsely playable generic pack.

## P08 - Movement, rest, manoeuvre, fatigue

**Depends on:** P03-P06. **Covers:** R12-R14; charge declaration skeleton R15.

1. `P08.1`: Validated activation grants, separate all-action/MCS/last-kind histories, cancellation, multi-unit queue, opponent fatigue-cancellation gate before Activation/Reaction. Cancelled attempts consume costs/free use but open no reaction window; Old Grudge entitlement is consumed separately from resolved-action history.
2. `P08.2`: Movement proposals and atomic route/formation commit; terrain/fatigue interactions; manoeuvre; preview/confirm/cancel UI.
3. `P08.3`: Rest, exhaustion/cap, repetition timing, nearby destruction fatigue handler, no-fatigue versus free semantics; fatigue and activation status UI.

**MVP progress (2026-12-09):** M3 implements die-granted move/rest activations, the free manoeuvre, separate all-activation and move/charge/shoot counters, repeated-activation fatigue, rest/exhaustion, straight-ruler movement with crossing, enemy-contact, and gap checks, and the move UI. Fatigue cancellation, reactions, L bends, terrain, and destruction fatigue remain, so P08.1-P08.3 stay `in_progress`.

**Post-MVP progress (2026-12-28):** P08.2 adds the M+M bend of an L move (one turning point per figure after a full M, both legs path-checked, never for S-limited moves or charges), with a two-step drag in the move UI. Ordered per-figure routes, corridors for nonround bases, and own-unit tunnelling checks remain, so P08.2 stays `in_progress`.

**Post-MVP progress (2026-12-26):** P08.1 adds the opponent's fatigue use on activation: a server-offered response window (cancel for two fatigue, limit a move or charge to S for one) that the active seat waits on. A cancelled activation keeps its die spent but leaves the resolved history untouched, and a reduced charge is planned again or cancelled out of reach. Protocol v11, with the response card in the battle UI. Activation/Reaction windows, the multi-unit queue, and Old Grudge entitlements wait for abilities that use them, so P08.1 stays `in_progress`.

**Touch:** activations/fatigue/movement rule handlers, schema, board actions/choice panel.

**Exit/tests:** all R12-R14 cases; rest then move; cancelled grants; two-fatigue cancellation including rest; optional fatigue reduction to S; enemy-turn histories; manoeuvre throughout path; repeat+terrain stacking. Do not expose charge as complete until P10 or shoot until P09.

## P09 - Shooting vertical slice

**Depends on:** P08 (and P03-P06). **Covers:** R16-R17/R20, ranged parts R22.

1. `P09.1`: Weapon/range/LOS eligibility with sight-specific third-party gap policy, single target, reaction revalidation, unitless source shape; show per-figure eligibility.
2. `P09.2`: Initial/bonus pool caps, ability/fatigue window, ordered attack/defence RNG/effects, automatic hits, cover and Armour.
3. `P09.3`: Prevention extension hooks, owned casualty choices/cohesion, loss/destruction ledger, post-shoot fatigue and complete combat summary. Special prevention implementations arrive P11.

**MVP progress (2026-12-25):** M5a implements single-target shooting with range and centre-line sight (bases, third-unit hulls, high terrain), the capped pool, the alternating Combat Bonus/fatigue window, attack/defence rolls with cover and solid-cover Armour, defender-chosen chain-keeping casualties, destruction fatigue, and the combat UI. Base-to-base sight, rerolls/other effects, unitless shooting, and the per-figure loss ledger remain, so P09.1-P09.3 stay `in_progress`.

**Touch:** shooting resolver, dice/effects/casualties, UI target/combat/casualty controls, focused WS tests.

**Exit/tests:** scripted dice make expected losses; stage caps and fractional aggression; no sight after reaction cancels without refund; choose out-of-range casualty; no client-defined hit totals; reconnect in every step; unitless restrictions. A deterministic fixture battle can finish a shot with no manual intervention.

## P10 - Charge, melee, withdrawal vertical slice

**Depends on:** P09 (reuses pool/loss infrastructure). **Covers:** R15/R18-R20.

1. `P10.1`: Charge placement/contact solver, fixed reference, mandatory approach, reaction revalidation and cancellation rollback; apply repetition/terrain fatigue before melee.
2. `P10.2`: Close ranks and solid-cover consequences, both pools with explicit pre-pool figure/natural-dice limits, alternating effects/fatigue, latched exhaustion, simultaneous attack/defence handling, ordered casualty selection and contact preservation.
3. `P10.3`: Outcome calculation, end fatigue, withdrawal obligation and validated blocked-route fallback; complete placement UI and resume at every choice.

**MVP progress (2026-12-26):** M5b implements charge declaration with a server-suggested, player-adjustable placement validated for distance, paths, contact, and formation; melee pools, the alternating Combat Bonus/fatigue step, exhaustion penalty, both sides' attacks and defences with solid cover, ordered contact-keeping casualty choices, outcome, end fatigue, and block withdrawal with an opponent fallback. Close ranks followed on 2026-12-26 (defender step, equipment prohibitions, halved pool, 4+ saves, withdrawal rule; RC10 verified). The full contact/maximal-approach solver, figure-by-figure withdrawal, and the P03.3 tolerance remain, so P10.1-P10.3 stay `in_progress`.

**Touch:** charge/melee/withdrawal policies, geometry solver, ledger, UI, regression fixtures.

**Exit/tests:** each R15/R18/R19 case, including failed last figure, 32 dice, early destruction versus contact break, odd closed-ranks pool, mutual annihilation, protected defender forcing retreat, blocked withdrawal and alternate separation. No completed melee leaves units illegally touching.

## P11 - All core special rules and equipment composition

**Depends on:** P10. **Covers:** R21-R24; completes prevention and profile exceptions.

1. `P11.1`: Determination, We Obey, Presence, Pride; individual counters and explicit count query policies.
2. `P11.2`: Resilience, Bodyguards, Heroic Unit with prevention/redirection/swap choices; apply resolved Q02/Q04, including exchanges reaching exhaustion and Presence limited to SAGA abilities.
3. `P11.3`: Every R22/R23 equipment behavior; consecutive-shot history, horse penalties/overrides, javelin grant. Apply corrected Q05: charge-only timing and no close ranks for Improvised Projectiles, bows/slings, javelins, crossbows, horse mounts, heavy weapons, or Unarmed. Preserve composite bows and other sourced restrictions; eligibility combines definition-level prohibitions rather than a closed equipment list.
4. `P11.4`: Core mercenary/Legendary restrictions and support flags, composition tests against terrain, fatigue, scoring, and abilities; source-less profiles remain test-only.

**Post-MVP progress (2026-12-26):** P11.1 implements Determination and We Obey as free activations (`grant` on `ACTIVATE_UNIT`, once per source and turn, spent even when cancelled; We Obey from a non-exhausted source to another unit within S, I05), and Pride as a charge-target restriction while an enemy Hero can be charged. Presence has no consumer on the generic board yet, and count query policies wait for abilities that count figures, so P11.1 stays `in_progress`. P11.2 implements Resilience (Q02: exchanges may reach exhaustion, never start from it, never cancel nothing) and Bodyguards (friendly Hearthguard figures within S, chain kept, excluded from the melee outcome) as a casualty-step choice on the full incoming count, in shooting and melee. RC14 and RC15 are verified. Heroic Unit waits for packs with escorted Heroes, so P11.2 stays `in_progress`.

**Touch:** rule primitives/definitions, roster validation, choice UI, cross-rule regression tests.

**Exit/tests:** all listed rules work, not just manifests; prevention does not truncate incoming Hero casualties; Bodyguards cannot bounce; cancellation consumes free uses; mounted/weapon combinations validated; mercenary fatigue exception remains usable. No generic transport branch named after a special rule.

## P12 - Generic gameplay content, then faction extensions

**Depends on:** P07/P11; generic profiles start P02 and board specification starts P00. **Covers:** R03/R10/R24/R33.

1. `P12.1`: Complete the generic pack using its approved activation/board specification, with version/hash and capability validation. Profiles alone do not define costs/abilities; report missing specification rather than inventing it. Both players may use this shared pack.
2. `P12.2`: For every ability record source, costs, timing, restrictions, use limits, ordered effects, choices, duration, overrides, and interaction tests. Implement any missing primitive with focused tests before enabling that ability.
3. `P12.3`: All supported recruitment/equipment choices and dice-symbol mappings; complete original ability-panel UI; pack lint and generic-versus-generic conformance fixtures; add faction-specific suites when complete packs become available.

**Touch:** data packs, narrow rule handlers, manifest/schema as necessary, content tests and ability/roster UI.

**Exit:** the approved generic roster and activation/board content are playable for both seats. Every selectable item maps to implementation/tests; no disabled-but-selectable abilities or invented costs. Later faction packs require complete sourced lists/boards and every declared capability; named mercenary/Legendary choices require verified profiles. Missing faction sources do not block the generic milestone.

## P13 - Scenario completion, scoring, chaos

**Depends on:** P07/P11/P12. **Covers:** R25-R26/R34.

1. `P13.1`: Turn-start zero-generation loss and end after six turns each; score ledger calculation, ordinary/mercenary/Legendary bonuses, threshold/draw logic, concession.
2. `P13.2`: All six chaos outcomes, pregame/turn-duration effects and score interactions, mutual opt-in recorded in configuration.
3. `P13.3`: Immutable final result, per-category explanation, final board/history and rematch as a new game; reject gameplay after finish.

**MVP progress (2026-12-26):** M6 implements the loss ledger, turn-start zero-generation defeat, the six-turns-each limit, ordinary massacre points with class-level rounding and the 8-point/2-lead threshold, concession, terminal refusal of play, and the result screen. Chaos, mercenary/Legendary scoring, and rematch remain, so P13.1 and P13.3 stay `in_progress`.

**Touch:** Clash scenario/scoring, turn hooks, UI results/options, scenario tests.

**Exit/tests:** boundary scores 7-0/8-7/8-6; sixth turn of second player completes; final effects before score; zero generated differs from no available dice; Warlord death alone does not finish; Judgement/Slaughter correctly included; simultaneous losses and redirected casualties score once.

## P14 - Durable save/resume, replay, safe undo

**Depends on:** P13; uses P01 contracts. **Covers:** R27-R30/R32/R34.

1. `P14.1`: Postgres event/snapshot/receipt store and migrations; atomically commit game changes; configurable retention independent of sockets; preserve pinned pack versions.
2. `P14.2`: Client reconnect/backoff, stable resume, full resync/gap recovery; pause while opponent disconnected; handle server restart mid-choice and commit-before-broadcast failure.
3. `P14.3`: Replay/export without credentials, deterministic hash checks, read-only spectators; safe deterministic negotiated undo or explicitly disabled committed undo in enforced play until its guarantees pass.

**Touch:** storage adapter/migrations/config, WS/client store, recovery/replay tests, operational docs.

**Exit/tests:** recover in every representative combat/setup/Orders checkpoint; expired/forged resume fails; duplicates across restart preserve rolls; process restart loses no committed game; old content cannot silently substitute; replay equals live final state. A restore-from-backup smoke check proves the configured durable path.

## P15 - Complete-game release verification

**Depends on:** P14 and all source/content gates. **Covers:** R01-R34 integration.

1. `P15.1`: Browser acceptance coverage for both seats: roster/setup, dice/abilities, movement/combat/choices, result, refresh/reconnect. Every required action has a usable non-console control.
2. `P15.2`: Run [release scripts](validation-and-release.md) using the generic pack (and later any added faction packs), all deployment methods, equipment/special-rule cases, each chaos result, score/draw/automatic loss/concession, and interrupted play.
3. `P15.3`: Reconcile coverage registry, source rulings, feature support flags, protocol/model/context docs, and troubleshooting; remove internal-only test data from selectable content. Re-run required CI checks after final fixes.

**Exit:** every release checklist item is satisfied with evidence. Fixture-only, backend-only, manual-score, unspecified-activation-economy, or unrecoverable games do not meet this milestone. Expansion work starts with a new source/coverage plan rather than expanding this release without updating its criteria.

## Status tracking

At planning time P00-P15 are not complete. Existing passive modules/units only reduce some scaffolding work. Record slice status in `services/api/app/rules/provenance/data/work_packages.json` and requirement status/evidence in `requirements.json`. For each slice also record prerequisite versions, changed paths, requirement/test links, manual demonstration, unresolved decisions, and exact next slice. Mark a package complete only when all its exit criteria pass. Use `source_blocked` for the affected behavior without blocking independent engine tasks.
