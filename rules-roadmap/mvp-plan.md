# MVP Track

Owner direction, 2026-11-30: build a playable game with basic rules first, then iterate toward the complete rules in the [implementation plan](implementation-plan.md). Nothing is in production yet, so SAGA games can be created and played during development while capabilities are still `missing`. Readiness (ADR 0005) is still reported accurately, but it does not block game creation until a release decision.

Each MVP slice is a thin vertical cut: server rules, protocol, and a minimal web UI. Each one lists its simplifications. Later P-package slices replace those simplifications with the complete rules, and their tests must keep the MVP game playable.

| Slice | Delivers | Main P-packages touched | Simplifications to replace later |
| --- | --- | --- | --- |
| M1 | Create SAGA games from the web app; claim/resume seats; recruit; see both pools and the setup phase | P01, P02, P15 | No game configuration screen beyond points |
| M2 | Deployment: form units from the pool, place figures in deployment zones following the Clash sequence, unit formation checks | P02.2, P03, P07, P13 | Method A only; fixed round bases; deployment formation only; no terrain yet |
| M3 | Turn loop: first player, Orders (generate and roll SAGA dice, place them on the generic board, Activation Pool), Activation (spend a die to activate, move or rest), fatigue and exhaustion, end turn | P05, P06, P08 | No reactions or cancellation; no Warlord special rules |
| M4 | Terrain: place a small terrain set at setup; movement limits and cover from terrain | P04 | Circular footprints; height and cover recorded for M5 |
| M5 | Combat, in two parts: M5a shooting, M5b charges, melee, and withdrawal, with Aggression, Armour, Combat Bonus, casualties, and combat fatigue | P09, P10 | No close ranks; centre-to-centre sight |
| M6 | End of game: Clash turn limit and scoring, result screen | P13 | Clash only |

After M6 the game is playable end to end with basic rules. Iteration then follows the implementation plan's packages in dependency order: special rules (P11), reactions and cancellation (P05), and full geometry (P03).

## M1 status

Done (2026-11-30):
- `POST /games` with `{"mode": "saga", "points": N}` creates an enforced room running the SAGA rules on the generic pack.
- `TABLE_SNAPSHOT.game` carries the public game state.
- The web app can create a SAGA game, claim or resume a seat (the credential is kept in the browser), submit a recruitment, and show both pools and the phase.

## M2 status

Done (2026-12-01):
- Either seated player requests the server's first-player d6 roll-off. Ties use one recorded coin toss, bound beforehand: heads/1 = seat-1, tails/2 = seat-2. Retries and replay preserve the draws.
- The first player declares the final unit count, including the Warlord. Deployment follows ceil(N/2) including the Warlord, opponent-all, then floor(N/2). Each successful batch finish preserves a feasible partition of the remaining pool and the first player's declared count. Sizes and loadouts remain choices until that batch is finished (Q09/Q11).
- The server assigns owners, unit IDs, figure IDs, and base dimensions. Finish deployment checks whole bases in the zone/table, overlaps, VS connectivity (which supplies an ordered placement traversal), and a real reference figure within S (M for horses). Rejections change nothing; finished batches cannot be regrouped or repositioned.
- Recruitment rejects pools that cannot form legal units, including an exchange leaving only two Hearthguards.
- Owner UX direction, 2026-12-01: no coordinate inputs. Choose loadout/size and **Place unit**, then drop the cursor-following ghost onto the battlefield. **Move units** drags whole formations; **Arrange figures** drags individual bases, with cohesion links/range guides and advisory red/green shadows. Units can return to the pool and be reformed until **Finish deployment** validates and locks the current Clash step. Placing the last unit does not hand over automatically. Draft edits are shared server events and survive credential reconnect/resync; finished earlier batches remain locked. The board has zoom/fit controls, and finish errors appear beside the deployment controls.
- Protocol v3 adds explicit `q` coordinates (0.1 mm, exactly 254 q/inch), a 48 × 36 inch SAGA board, deployment state, and deployed units to `TABLE_SNAPSHOT.game`. Sandbox tokens retain their explicit mm fields.
- Protocol v4 adds editable batch IDs, place/reposition/return events, and explicit finish; rebuild/reload both clients and server and start a fresh development room. Completing the final finish entered `ready` until M3 replaced it with the pregame dice.

Deliberate limits:
- Fix deployment to Method A; defer the deployment-method die/adjustment and Methods B/C to P07.3.
- Use pack defaults of 25 mm round foot bases and 40 mm round mounted bases. Defer player-selected/nonround/Hero footprints and rotation to P03.
- Use open ground. Terrain, inter-figure barrier/corridor checks, movement, contact, and line of sight remain later packages. Formation checks here apply only to deployment.
- Defer pregame SAGA dice, start agreement, and Orders/Activation to M3/P07.4.

Validation: `services/api/tests/test_deployment.py` covers counts 4–7, either first seat, grouping/equipment choices, exact thresholds, invalid drafts and atomic finish refusals, locked earlier batches, stable identities through returns, conservation, ownership, dedupe/stale versions, pause/resume, resync, and rehydration. `pnpm test:web` compares the actual web reducer to a server-produced deployment fixture, including editable drafts, reposition/return, explicit handoff, and replay after a snapshot. `deploymentDraft.test.mjs` verifies ghost formation, whole-unit/individual dragging, bounds and cohesion previews. Regenerate that fixture only for intentional contract changes with `UPDATE_DEPLOYMENT_FIXTURE=1 poetry run pytest tests/test_deployment.py` from `services/api`.

Manual browser check (2026-12-01): a Chrome session against a scripted WebSocket opponent completed deployment. Verified ghost placement, whole-unit dragging, individual-figure rearrangement, refusal to finish with figures still in the pool, no automatic handoff after the last placement, and successful finish/lock through the final `ready` phase.

## M3 status

Done (2026-12-09):
- Completing deployment starts the Clash pregame: the second player rolls three SAGA dice and must place them all; they cannot trigger abilities. Then turns alternate from the first player.
- Each seat owns eight identified dice: available, inactive (rolled this Orders phase), or placed on an ability. Orders: take back any placed dice, roll min(generated, available) dice (Warlord and Hearthguards units 1; Warriors 1 at 4+ figures; Levies 1 at 6+; at most 8), place dice on abilities whose cost they pay, and trigger Activation Pool (its die returns to the available dice, then two available dice are rolled). Ending Orders returns unplaced dice to the available dice. Placed dice persist across turns.
- Activation: spend a die from an Activation ability for the unit's troop class to move or rest, or manoeuvre for free as the unit's first activation while every figure is further than L from every enemy figure. Exhausted units (3 fatigue) can only rest; rest must be the unit's first activation that turn and removes one fatigue. Every move after the unit's first move/charge/shoot activation that turn adds a fatigue. End turn passes to the other seat; activation histories reset for both warbands, fatigue and placed dice persist.
- Movement: each figure moves in a straight line up to M (L mounted), never crossing another unit's figure, touching an enemy, or passing through another unit's gap of at most S (M when that unit is mounted), and never ending in contact with another friendly unit. The final formation must be VS-connected with an S/M reference. Deployment now also rejects figures in another unit's gap (p.18 applies "including when deploying").
- Web: a battle panel with both battle boards, dice chips by face, roll with take-back, place/trigger, activation by die and unit, drag-to-move with allowance rings and cohesion links, fatigue badges, and end turn.
- Protocol v5 replaces `ready` with `pregame`/`battle` and adds `turn`, `dice`, `battle_board`, unit fatigue/activation counters, and the turn commands/events.

Deliberate limits:
- No Orders/Reaction or Activation/Reaction windows and no opponent fatigue use (cancel for two, reduce a move to S for one): the generic board has no reactions; fatigue use comes with P08.1.
- Warlord special rules (Determination, We Obey, and the rest) are not applied yet (P11).
- Activations are move, rest, and manoeuvre. Charge and shoot come with combat (M5); movement may not touch the enemy.
- Each figure moves along one straight ruler (since 2026-12-28 an L move may instead turn once after a full M; see Post-MVP slices). Own-unit figures are checked at final positions only: a final formation that passes both cohesion checks always has a legal move order (reference first, then outward through VS links), so clients do not submit one.
- Open ground only (terrain is M4). No Clash turn limit or turn-start defeat check yet (M6); turns continue.
- Only single-die costs are supported, which covers every generic ability. Combat Bonus can hold dice but has no timing to trigger in until M5.

Fixes after the first M3 review (2026-12-10):
- Formation radius (p.8 and the p.16 diagram; interpretation I03): every base must fit wholly inside a circle of radius S (M mounted) centred on a reference figure. The earlier check measured S base edge to base edge and allowed figures two base radii too far. VS chain gaps stay base edge to base edge. Applies to deployment and movement.
- The Clash unit count is an explicit choice (it previously defaulted silently to the minimum, which fixes every unit size), with an explanation of what the total means. While deploying, sizes and loadouts that would make the declared count (or, for the opponent, a legal split of every remaining figure) impossible are disabled with the reason, the last opening unit must be the Warlord, and the refusal names the figures left and the units they can and must form.
- **Reset formation** restores the default rectangle for a deployment unit (kept inside the zone) or for a unit being moved (kept on the table).

Validation: `services/api/tests/test_turns.py` covers pregame placement and the no-trigger rule, generation thresholds and the eight-die cap, availability-limited rolls and take-back, Activation Pool (spent die rerolled, placed dice untouched), end-of-Orders cleanup, die/troop-class matching, pending moves, exact M/L allowances, repeated-move fatigue to exhaustion, rest-first and rest-then-move, free manoeuvres and the L path limit, gap/crossing/contact/cohesion geometry, seat alternation, dedupe without redrawing, replay, and schema conformance. `apps/web/tests/battle.test.mjs` compares the web reducer to a server-produced battle fixture (regenerate with `UPDATE_DEPLOYMENT_FIXTURE=1 poetry run pytest tests/test_turns.py tests/test_deployment.py`) and checks the face/troop-class and move previews.

## M4 status

Done (2026-12-25):
- Clash terrain setup (p.48) between the first-player roll and the unit-count declaration: the first player places a piece anywhere on the table, then seats alternate, each piece at least S from the others, within the catalog's counts and sizes (at most one large piece per type). Once three pieces are down, a player may move one up to M instead; the opponent then places one final piece or declines, and terrain locks.
- The seven Clash presets with independent traits: Fields or scrubland (low, uneven, light cover), Hill (high, open), Marsh or fen (low, dangerous), Rocky ground (low, uneven, solid cover), Ruins (high, uneven, solid cover), Steep hill (high, uneven), Woods (high, uneven, light cover).
- Movement (pp.18, 35, 39): a unit with any figure in uneven or dangerous terrain at any point of its move moves at most S, mounted units included. Ending a move with any figure in dangerous terrain adds a fatigue; a mounted unit ending in uneven or dangerous terrain adds one more (two in dangerous terrain). Crossing or starting in terrain adds none. A manoeuvre must start and stay in open terrain.
- Web: a terrain setup board (choose type, size, and width; click to place; spacing rings; drag to move; final offer), terrain drawn on the deployment and battle boards, and move hints and allowance rings that drop to S in terrain.
- Protocol v6.

Deliberate limits:
- Every piece is a circle: small 4 to 8 inches across (fits the M+VS square, never narrower than S), large 6 to 12 inches (fits the L square, never narrower than M). Shaped footprints and rotation remain P04.1.
- Height and cover are recorded and shown but have no effect until sight, shooting, and melee (M5).
- No impassable terrain (no Clash preset uses it) and no battlefield chaos options.

Validation: `services/api/tests/test_terrain.py` covers setup alternation, catalog counts and sizes, one large per type, exact S spacing, the three-piece threshold, exact M moves, the final offer and decline, locking, whole-unit S slowing for crossing/starting/ending (hill excluded), horses losing L, manoeuvres in open terrain only, and dangerous/horse fatigue only at the end of a move. The web fixtures include terrain setup; `battle.test.mjs` and `sagaView.test.mjs` check terrain previews and the setup mirror. Browser run (Chrome via Playwright): terrain placement with a refused too-close piece, a move, the final piece, deployment around terrain, and a mounted unit slowed to S in fields.

## M5a status (shooting)

M5 is split in two: M5a shooting (this part) builds the combat pool, Saga ability window, rolls, and casualty choice; M5b adds charges, melee, and withdrawal on the same machinery.

Done (2026-12-25):
- A unit with a ranged weapon (Levies with bows, range L) activates to shoot one enemy unit. Figures with the target within L and in sight shoot: ceil(figures x 1/2), at most 8 dice. Sight is blocked by other bases (including target figures in front), by the space between figures of a third unit at any distance, and by passing through high terrain; seeing into or out of high terrain is fine, low terrain never blocks.
- Saga ability step: alternating from the attacker, either player may use Combat Bonus (+1 die, +2 with a rare die; attack dice capped at twice the pool), the defender may spend one of the shooters' fatigue for +1 Armour, or pass; two passes in a row roll the dice. The defender acts out of turn from the same panel.
- Attack dice hit on the target's shooting Armour or more (solid cover +1, at most 6); one defence die per hit plus bonus dice cancels on 4+, or 3+ with the whole unit in cover (never for horses). The defender chooses casualties, keeping the unit's chain, with a suggestion preselected (furthest from the shooters).
- A destroyed unit leaves the table and every friendly unit within S of its last positions gains a fatigue. Shooting after another move/charge/shoot that turn costs a fatigue afterwards.
- Protocol v7.

Deliberate limits:
- Sight and range use base centres for the line and base edges for range; P09.1 will check base-to-base sight lines.
- The generic board has no rerolls or other combat abilities; only Combat Bonus and fatigue use exist.
- Losses are not yet recorded per figure for scoring (M6).

Validation: `services/api/tests/test_shooting.py` plays a scripted turn: exact-L range, the four-figure pool, Combat Bonus caps, defender Combat Bonus, casualty choice and refusals, a destroyed Warlord tiring nearby Warriors, repeated-shooting fatigue, and fatigue use for +1 Armour, with schema checks and replay. It also covers sight (front figures, third-unit gaps beyond movement's threshold, high versus low terrain, seeing out of woods), cover (whole unit, solid +1, horses none), and chain-keeping casualty suggestions. `apps/web/tests/shooting.test.mjs` mirrors a server-produced shooting fixture. Browser run (Chrome): bows move then shoot, both sides use Combat Bonus, two passes roll, the defender removes suggested casualties.

## M5b status (charges, melee, withdrawal)

Done (2026-12-26):
- Charge: declare one enemy unit; the server suggests a placement (first figure in base contact, the others contacting where possible, otherwise closing in within VS of moved figures and inside the S/M circle around the first). The player can drag it before confirming; the server validates straight paths, the charge distance (M, L mounted, S in difficult terrain), no contact with other enemy units, no crossing other units or their gaps, first-figure contact, and the formation rules. Repeated-activation and terrain fatigue apply before the melee.
- Melee: pools of ceil(figures x melee Aggression), at most 16; the alternating ability step with Combat Bonus for attack or defence dice and enemy fatigue for +1 own or -1 enemy Armour; both sides' attacks (exhausted at the start: -1 per die), defence on 5+ (4+ for a defender wholly in solid cover), casualties chosen by each side (defender first) keeping the chain and contact, the outcome, destruction fatigue, end-of-combat fatigue, and withdrawal.
- Withdrawal moves the whole unit S directly away from the nearest enemy figure, otherwise in another direction or shorter; if blocked, the opponent steps back just enough. The attacker withdraws on a draw or against an un-outnumbered defender in solid cover; nobody withdraws if a unit was destroyed.
- Protocol v8.

Deliberate limits:
- No close ranks.
- Contact uses an interim tolerance (edges at most 0.5 mm apart; ADR 0004 note) until P03.3.
- `CHARGE_UNIT` does not verify that every later figure contacted the target whenever it could; the server's suggestion does so whenever its sampled positions allow.
- Withdrawal translates the unit as a block instead of moving figure by figure.

Validation: `services/api/tests/test_melee.py` plays a charge after a move (repeated fatigue before the melee), refuses an unreachable target and an illegal placement, checks pools and Armour, enemy-fatigue Armour reduction, a defence Combat Bonus, scripted rolls for both sides, the defender's contact-keeping casualty choice, the attacker's choice, the outcome, end-of-combat fatigue, and withdrawal out of contact; a draw sends the attacker back, and a wiped-out defender leaves no withdrawal (with the attacker still choosing its own loss). A 300-melee random simulation matched the expected hit and loss rates and found the empty-enemy suggestion bug fixed here. `apps/web/tests/melee.test.mjs` mirrors a server-produced fixture. Browser runs (Chrome): two moves then a charge, the suggested placement confirmed, both sides passing or using Combat Bonus, casualty choices on both sides, a draw with the attacker withdrawing and a win with the defender withdrawing.

## M6 status (end of game)

Done (2026-12-26). With M6 the MVP is playable end to end with basic rules: recruitment, terrain, deployment, pregame dice, Orders and Activation, movement, shooting, charges, melee, withdrawal, fatigue, and the end of the game.

- A loss ledger records every figure slain and unit destroyed, per seat and profile.
- The game ends after six player turns each, when a warband about to start its turn generates no SAGA dice (its opponent wins; losing the Warlord alone does not end the game), or when either seat concedes (any time, even out of turn).
- Massacre points: 4 per enemy Hero, 1 per Hearthguard, half the Warriors and a third of the Levies (each rounded up on the class total), and 1 per entirely destroyed unit. At the turn limit a side wins with at least 8 points and a lead of 2; anything else is a draw.
- Web: turn count out of 12, the live score, a Concede button with confirmation, and a result screen with each side's points by category above the final board.
- Protocol v9.

Deliberate limits and open points:
- The Warlord counts as a unit for the destroyed-unit bonus, so killing it scores 4 + 1 (p.49; confirmed by the owner on 2026-12-26, interpretation I04).
- No mercenary or Legendary scoring (the generic pack has neither), no battlefield chaos, no rematch.

Validation: `services/api/tests/test_end_of_game.py` covers class-level rounding (five Warriors split across two units score three), own losses never scoring, the 7-0/8-7/8-6 thresholds, the twelve-turn end and refused play afterwards, zero generation (three Warriors on the table) versus a lost Warlord, and concession out of turn; `test_shooting.py` checks the ledger after a shooting turn. `apps/web/tests/end.test.mjs` mirrors a concession and the ledger and checks the live score. Browser runs (Chrome): twelve turns ending in a 0-0 draw on both screens, and a concession through the confirmation dialog.

## After the MVP

Iterate along the implementation plan's packages: close ranks and full combat depth (P09-P10), reactions and fatigue cancellation (P05, P08.1), Warlord and equipment special rules (P11), full geometry and shaped terrain (P03, P04), the remaining setup options (P07), and durable games (P14).

### Post-MVP slices

- Close ranks (P10.2, 2026-12-26): a charged unit may close ranks unless its equipment forbids it (bows and horses in the generic pack, via the equipment's `forbids_close_ranks` flag, Q05). Its attack dice are halved (rounded up, before the cap of 16), it saves on 4+, and it counts as solid cover for the withdrawal rule. Never against shooting. Regression case RC10 is verified (`test_melee.py`, `test_shooting.py`); RC13's wider equipment list waits for packs that carry it.
- Fatigue on activation (P08.1, 2026-12-26): when a unit is activated, its opponent may spend two of its fatigue to cancel the activation, or one to limit a move or charge to S (pp.31-32). The server offers the window only when one is affordable, and the active seat waits. A cancelled activation keeps its die spent but is not counted (no repeat fatigue; a cancelled rest still allows a rest). A charge limited to S is planned again, or cancelled when it can no longer reach. Protocol v11. Tests: `test_activation_response.py` (end to end, replay, schema, web fixture), plus response cases in `test_turns.py`, `test_melee.py`, and `test_shooting.py`; `apps/web/tests/response.test.mjs` mirrors the events and checks the S limit. RC07 waits for Activation/Reaction abilities.
- Warlord free activations and Pride (P11.1, 2026-12-26): Determination gives the Warlord one free activation of any kind per turn. We Obey lets a non-exhausted Warlord give another friendly unit within S one free activation per turn (I05, RC19). Both are spent even when the opponent cancels the activation. Pride refuses a Warlord's charge on a non-Hero while an enemy Hero can be charged. Presence does nothing yet: no generic ability counts figures. Protocol v12. Tests: `test_warlord_rules.py` (and the `warlord.json` web fixture); `apps/web/tests/warlord.test.mjs` checks the mirror and the free-activation options.
- Resilience and Bodyguards (P11.2, 2026-12-26): when the Warlord must remove casualties, its owner may first take fatigue to cancel them one for one (Resilience(1); up to exhaustion, never from it, Q02) and give friendly Hearthguard figures within S instead (Bodyguards; their chain must hold). The incoming count is not cut to the Warlord's single figure first. Hearthguards given this way score for the enemy but do not count for the melee outcome. Protocol v13. Tests: `test_warlord_rules.py` (RC14, RC15, an end-to-end melee writing `prevention.json`, a Hearthguard unit destroyed by Bodyguards) and `test_shooting.py`; `apps/web/tests/prevention.test.mjs`.
- Bent L moves (P08.2, 2026-12-28): a unit that moves L (horses) may split its move into a full M and then up to M more in another direction (p.17). Every path check applies to both legs. A move limited to S (terrain or the opponent's fatigue) stays one straight S, and charges never bend. The web move panel has Turn after M: the first drag sets the direction, the unit snaps a full M that way, and later drags move it on from the turning point, with an M ring there and both legs drawn. Protocol v14 (`MOVE_UNIT.vias`, `UNIT_MOVED.vias`). Tests: `test_turns.py` (geometry and engine) and `apps/web/tests/battle.test.mjs`.
- Battle UX pass 1 (2026-12-28, owner feedback):
  - **Unit card:** clicking any of your units shows its figures, fatigue, and activations this turn; the Activation abilities with dice that can activate it, one choice per ability, preselected; its free grants; and why it cannot manoeuvre. It warns before committing that another move, charge, or shot adds a fatigue (and would exhaust it), and that the opponent may spend its fatigue. Enemy units, and your units off-turn, show a read-only summary.
  - **Concede:** moved out of the header to a small Concede… at the bottom; the dialog needs CONCEDE typed.
  - **Manoeuvres:** they may now come to exactly L during the move (p.19: start further than L, stay at least L away), and the move preview warns while dragging.
  - No protocol change. Tests: `test_turns.py` (boundary) and `apps/web/tests/battle.test.mjs` (`usableDice`, `manoeuvreBlock`, manoeuvre hints).
- Drag-and-drop dice placement (2026-12-28, owner request): in Orders and in the pregame, rolled dice are dragged onto abilities their face can pay for (or clicked, then the ability). They can be moved between abilities or back to the rolled dice as a local draft, drawn dashed, until Confirm placement sends `PLACE_SAGA_DICE` (all or nothing). End Orders and triggering an Orders ability wait until the draft is confirmed or cleared. During your Orders the battle boards sit above the battlefield, next to the controls. Protocol v15. Tests: `test_turns.py` (atomic batch, refusals) and `apps/web/tests/diceDraft.test.mjs`.
