# MVP Track

Owner direction, 2026-11-30: build a playable game with basic rules first, then iterate toward the complete rules in the [implementation plan](implementation-plan.md). Nothing is in production yet, so SAGA games can be created and played during development while capabilities are still `missing`. Readiness (ADR 0005) is still reported accurately, but it does not block game creation until a release decision.

Each MVP slice is a thin vertical cut: server rules, protocol, and a minimal web UI. Each one lists its simplifications. Later P-package slices replace those simplifications with the complete rules, and their tests must keep the MVP game playable.

| Slice | Delivers | Main P-packages touched | Simplifications to replace later |
| --- | --- | --- | --- |
| M1 | Create SAGA games from the web app; claim/resume seats; recruit; see both pools and the setup phase | P01, P02, P15 | No game configuration screen beyond points |
| M2 | Deployment: form units from the pool, place figures in deployment zones following the Clash sequence, unit formation checks | P02.2, P03, P07, P13 | Round bases only; simplified formation rule; no terrain yet |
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
