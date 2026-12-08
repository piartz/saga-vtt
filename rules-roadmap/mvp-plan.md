# MVP Track

Owner direction, 2026-11-30: build a playable game with basic rules first, then iterate toward the complete rules in the [implementation plan](implementation-plan.md). Nothing is in production yet, so SAGA games can be created and played during development while capabilities are still `missing`. Readiness (ADR 0005) is still reported accurately, but it does not block game creation until a release decision.

Each MVP slice is a thin vertical cut: server rules, protocol, and a minimal web UI. Each one lists its simplifications. Later P-package slices replace those simplifications with the complete rules, and their tests must keep the MVP game playable.

| Slice | Delivers | Main P-packages touched | Simplifications to replace later |
| --- | --- | --- | --- |
| M1 | Create SAGA games from the web app; claim/resume seats; recruit; see both pools and the setup phase | P01, P02, P15 | No game configuration screen beyond points |
| M2 | Deployment: form units from the pool, place figures in deployment zones following the Clash sequence, unit formation checks | P02.2, P03, P07, P13 | Method A only; fixed round bases; deployment formation only; no terrain yet |
| M3 | Turn loop: first player, Orders (generate and roll SAGA dice, place them on the generic board, Activation Pool), Activation (spend a die to activate, move or rest), fatigue and exhaustion, end turn | P05, P06, P08 | No reactions or cancellation; no Warlord special rules |
| M4 | Terrain: place a small terrain set at setup; movement limits and cover from terrain | P04 | Few presets; simplified footprints |
| M5 | Combat: charge into contact, melee and shooting with Aggression, Armour, Combat Bonus, casualties, and combat fatigue | P09, P10 | No close ranks; simplified casualty selection |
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
- Protocol v4 adds editable batch IDs, place/reposition/return events, and explicit finish; rebuild/reload both clients and server and start a fresh development room. Completing the final finish enters `ready`; the turn loop is M3.

Deliberate limits:
- Fix deployment to Method A; defer the deployment-method die/adjustment and Methods B/C to P07.3.
- Use pack defaults of 25 mm round foot bases and 40 mm round mounted bases. Defer player-selected/nonround/Hero footprints and rotation to P03.
- Use open ground. Terrain, inter-figure barrier/corridor checks, movement, contact, and line of sight remain later packages. Formation checks here apply only to deployment.
- Defer pregame SAGA dice, start agreement, and Orders/Activation to M3/P07.4.

Validation: `services/api/tests/test_deployment.py` covers counts 4–7, either first seat, grouping/equipment choices, exact thresholds, invalid drafts and atomic finish refusals, locked earlier batches, stable identities through returns, conservation, ownership, dedupe/stale versions, pause/resume, resync, and rehydration. `pnpm test:web` compares the actual web reducer to a server-produced deployment fixture, including editable drafts, reposition/return, explicit handoff, and replay after a snapshot. `deploymentDraft.test.mjs` verifies ghost formation, whole-unit/individual dragging, bounds and cohesion previews. Regenerate that fixture only for intentional contract changes with `UPDATE_DEPLOYMENT_FIXTURE=1 poetry run pytest tests/test_deployment.py` from `services/api`.

Manual browser check (2026-12-01): a Chrome session against a scripted WebSocket opponent completed deployment. Verified ghost placement, whole-unit dragging, individual-figure rearrangement, refusal to finish with figures still in the pool, no automatic handoff after the last placement, and successful finish/lock through the final `ready` phase.
