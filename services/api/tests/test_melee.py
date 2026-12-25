"""MVP M5b: charges, melee, casualties, outcome, and withdrawal (R15, R18-R20)."""

from __future__ import annotations

import math
from typing import Any

from test_deployment import play, refused
from test_shooting import deploy, grid
from test_shooting import check_web_fixture as write_fixture
from test_turns import DiceRng, moved

from app.commands.validation import PROTOCOL_SCHEMA, schema_error
from app.engine import Accepted, Command, InMemoryEventStore
from app.geometry import Circle
from app.rules.saga import GameConfig, project, saga_engine
from app.rules.saga.deployment import BANDS
from app.rules.saga.melee import _apply_roll, charge_problem, touching
from test_deployment import place_terrain

BUNDLES = [{"profile_id": "hearthguards", "points": 2}, {"profile_id": "warriors", "points": 2}]
FRONT_1, FRONT_2 = 3048 - 125, 6096 + 125


def melee_engine(store: InMemoryEventStore | None = None) -> tuple[Any, DiceRng]:
    """Seat-1 Hearthguards face seat-2 Warriors 12 inches apart, column for column."""
    rng = DiceRng(6, 2)
    engine = saga_engine("melee", GameConfig(points=4), rng=rng, store=store)
    for seat in ("seat-1", "seat-2"):
        engine.execute(Command("CLAIM_SEAT", "connection", {"seat_id": seat}))
    for seat in ("seat-1", "seat-2"):
        play(engine, "SUBMIT_RECRUITMENT", {"bundles": BUNDLES, "exchange": None}, seat)
    play(engine, "ROLL_FIRST_PLAYER")
    place_terrain(engine)
    play(engine, "DECLARE_UNIT_COUNT", {"units": 4})
    deploy(engine, "seat-1", "warlord-foot", [{"x_q": 800, "y_q": 1500}])
    deploy(engine, "seat-1", "hearthguards-foot", grid(4000, FRONT_1, 4, 8, -270))
    assert isinstance(play(engine, "FINISH_DEPLOYMENT"), Accepted)
    deploy(engine, "seat-2", "warriors-foot", grid(4000, FRONT_2, 4, 8, 270))
    deploy(engine, "seat-2", "warlord-foot", [{"x_q": 800, "y_q": 7000}])
    deploy(engine, "seat-2", "hearthguards-foot", grid(8000, 6700, 4, 8, 270))
    deploy(engine, "seat-2", "warriors-foot", grid(1600, 7000, 4, 8, 270))
    assert isinstance(play(engine, "FINISH_DEPLOYMENT", {}, "seat-2"), Accepted)
    deploy(engine, "seat-1", "warriors-foot", grid(7000, 1500, 4, 8, 270))
    deploy(engine, "seat-1", "warriors-foot", grid(9500, 1500, 4, 8, 270))
    assert isinstance(play(engine, "FINISH_DEPLOYMENT"), Accepted)
    rng.push(1, 4, 6)  # seat-2 keeps a rare die on Combat Bonus
    play(engine, "ROLL_SAGA_DICE", {"reclaim_die_ids": []}, "seat-2")
    for number, ability in ((1, "activate_warriors"), (2, "activate_levies"), (3, "combat_bonus")):
        play(
            engine,
            "PLACE_SAGA_DIE",
            {"die_id": f"seat-2/die/{number}", "ability_id": ability},
            "seat-2",
        )
    play(engine, "END_ORDERS", {}, "seat-2")
    rng.push(1, 1, 1, 6)  # four dice for seat-1's turn
    play(engine, "ROLL_SAGA_DICE", {"reclaim_die_ids": []})
    for number, ability in (
        (1, "activate_hero_or_hearthguards"),
        (2, "activate_hero_or_hearthguards"),
        (3, "activate_hero_or_hearthguards"),
        (4, "combat_bonus"),
    ):
        play(engine, "PLACE_SAGA_DIE", {"die_id": f"seat-1/die/{number}", "ability_id": ability})
    play(engine, "END_ORDERS")
    return engine, rng


def unit(engine: Any, seat: str, profile: str, x: int = 4000) -> dict[str, Any]:
    return next(
        u
        for u in engine.state.rules.units
        if u["seat_id"] == seat
        and u["profile_id"] == profile
        and min(f["x_q"] for f in u["figures"]) == x
    )


def advance(engine: Any) -> dict[str, Any]:
    """Move the Hearthguards M forward: now exactly M from the Warriors, edge to edge."""
    hg = unit(engine, "seat-1", "hearthguards")
    play(engine, "ACTIVATE_UNIT", {"unit_id": hg["id"], "action": "move", "die_id": "seat-1/die/1"})
    assert isinstance(
        play(engine, "MOVE_UNIT", {"figures": moved(hg["figures"], dy=BANDS["M"])}), Accepted
    )
    return unit(engine, "seat-1", "hearthguards")


def circles(u: dict[str, Any]) -> list[Circle]:
    return [Circle(f["x_q"], f["y_q"], f["radius_q"]) for f in u["figures"]]


def test_charge_into_melee_casualties_outcome_and_withdrawal() -> None:
    store = InMemoryEventStore()
    engine, rng = melee_engine(store)
    start, initial_game = engine.head, project(engine.state.rules)
    hg = advance(engine)
    warriors = unit(engine, "seat-2", "warriors")
    far = unit(engine, "seat-2", "hearthguards", 8000)
    refused(
        engine,
        "ACTIVATE_UNIT",
        {
            "unit_id": hg["id"],
            "action": "charge",
            "die_id": "seat-1/die/2",
            "target_unit_id": far["id"],
        },
        "charge_impossible",
    )
    charge = {
        "unit_id": hg["id"],
        "action": "charge",
        "die_id": "seat-1/die/2",
        "target_unit_id": warriors["id"],
    }
    assert isinstance(play(engine, "ACTIVATE_UNIT", charge), Accepted)
    pending = project(engine.state.rules)["turn"]["pending_activation"]
    assert pending["action"] == "charge" and pending["target_unit_id"] == warriors["id"]
    suggestion = pending["suggested_figures"]
    ends = {p["id"]: Circle(p["x_q"], p["y_q"], 125) for p in suggestion}
    assert touching(ends[suggestion[0]["id"]], circles(warriors)[0]) or any(
        touching(ends[suggestion[0]["id"]], c) for c in circles(warriors)
    )
    # The whole front rank reaches contact; the back rank closes in behind it.
    assert sum(any(touching(e, c) for c in circles(warriors)) for e in ends.values()) == 4
    refused(engine, "MOVE_UNIT", {"figures": moved(hg["figures"])}, "charge_pending")
    stay = [{"id": f["id"], "x_q": f["x_q"], "y_q": f["y_q"]} for f in hg["figures"]]
    refused(engine, "CHARGE_UNIT", {"figures": stay}, "invalid_charge")
    assert isinstance(play(engine, "CHARGE_UNIT", {"figures": suggestion}), Accepted)
    # Charging as the unit's second move/charge activation costs a fatigue before the melee.
    assert unit(engine, "seat-1", "hearthguards")["fatigue"] == 1
    c = engine.state.rules.combat
    assert c["kind"] == "melee" and c["step"] == "abilities"
    a, d = c["attacker"], c["defender"]
    assert (a["starting_pool"], a["armour"], d["starting_pool"], d["armour"], d["save_on"]) == (
        16,
        5,
        8,
        4,
        5,
    )
    refused(engine, "END_TURN", {}, "combat_pending")
    # Combat Bonus can buy defence dice; fatigue can lower the enemy's Armour.
    play(engine, "PASS_COMBAT")
    assert isinstance(
        play(engine, "USE_ENEMY_FATIGUE", {"effect": "lower_armour"}, "seat-2"), Accepted
    )
    assert engine.state.rules.combat["attacker"]["armour"] == 4
    assert unit(engine, "seat-1", "hearthguards")["fatigue"] == 0
    play(engine, "PASS_COMBAT")
    assert isinstance(
        play(
            engine,
            "TRIGGER_COMBAT_ABILITY",
            {"die_id": "seat-2/die/3", "bonus": "defence"},
            "seat-2",
        ),
        Accepted,
    )
    assert engine.state.rules.combat["defender"]["defence_bonus"] == 2
    play(engine, "PASS_COMBAT")
    rng.push(*([4] * 8 + [1] * 8))  # attacker: 8 hits against Armour 4
    rng.push(4, 4, 1, 1, 1, 1, 1, 1)  # defender: 2 hits against Armour 4
    rng.push(5, 1)  # attacker defends 2 hits: 1 saved on 5+
    rng.push(*([5] * 3 + [1] * 7))  # defender defends 8 hits with 2 bonus dice: 3 saved
    assert isinstance(play(engine, "PASS_COMBAT", {}, "seat-2"), Accepted)
    c = engine.state.rules.combat
    assert (
        c["attacker"]["hits"],
        c["defender"]["hits"],
        c["attacker"]["cancelled"],
        c["defender"]["cancelled"],
    ) == (8, 2, 1, 3)
    assert (c["step"], c["next_seat_id"], c["defender"]["casualties"]) == (
        "casualties",
        "seat-2",
        5,
    )
    # The defender chooses first and must keep a figure in contact.
    front = [f["id"] for f in unit(engine, "seat-2", "warriors")["figures"] if f["y_q"] == FRONT_2]
    back = [f["id"] for f in unit(engine, "seat-2", "warriors")["figures"] if f["y_q"] != FRONT_2]
    refused(
        engine,
        "REMOVE_CASUALTIES",
        {"figure_ids": [*front, back[0]]},
        "invalid_casualties",
        "seat-2",
    )
    refused(
        engine,
        "REMOVE_CASUALTIES",
        {"figure_ids": c["defender"]["suggested_casualty_ids"]},
        "not_your_opportunity",
    )
    assert isinstance(
        play(engine, "REMOVE_CASUALTIES", {"figure_ids": [*back, front[0]]}, "seat-2"), Accepted
    )
    c = engine.state.rules.combat
    assert (c["next_seat_id"], c["attacker"]["casualties"]) == ("seat-1", 1)
    loss = c["attacker"]["suggested_casualty_ids"]
    assert isinstance(play(engine, "REMOVE_CASUALTIES", {"figure_ids": loss}), Accepted)
    result = engine.state.rules.last_combat
    assert result["outcome"] == "attacker" and result["withdrawn_unit_id"] == warriors["id"]
    assert engine.state.rules.combat is None
    # End of combat: each non-exhausted unit gains a fatigue; the loser withdrew out of contact.
    assert unit(engine, "seat-1", "hearthguards")["fatigue"] == 1
    survivors = unit(
        engine, "seat-2", "warriors", min(f["x_q"] for f in unit_figures(engine, warriors["id"]))
    )
    assert survivors["fatigue"] == 1 and len(survivors["figures"]) == 3
    attackers = circles(unit(engine, "seat-1", "hearthguards"))
    assert not any(
        math.dist((s.x, s.y), (a.x, a.y)) <= s.r + a.r + 5
        for s in circles(survivors)
        for a in attackers
    )
    assert unit(engine, "seat-1", "hearthguards")["move_charge_shoot_this_turn"] == 2
    for stored in engine.store_events():
        assert (
            schema_error(
                dict(stored.event.payload),
                PROTOCOL_SCHEMA["events"][stored.event.type]["payload"],
                stored.event.type,
            )
            is None
        )
    assert (
        schema_error(
            project(engine.state.rules), PROTOCOL_SCHEMA["definitions"]["SagaGame"], "game"
        )
        is None
    )
    rebuilt = saga_engine("melee", GameConfig(points=4), store=store, rng=DiceRng())
    assert project(rebuilt.state.rules) == project(engine.state.rules)
    write_fixture(engine, start, initial_game, "melee.json")


def unit_figures(engine: Any, unit_id: str) -> list[dict[str, Any]]:
    return next(u for u in engine.state.rules.units if u["id"] == unit_id)["figures"]


def test_a_draw_sends_the_attacker_back_and_destruction_ends_without_withdrawal() -> None:
    engine, rng = melee_engine()
    hg = advance(engine)
    warriors = unit(engine, "seat-2", "warriors")
    play(
        engine,
        "ACTIVATE_UNIT",
        {
            "unit_id": hg["id"],
            "action": "charge",
            "die_id": "seat-1/die/2",
            "target_unit_id": warriors["id"],
        },
    )
    play(
        engine,
        "CHARGE_UNIT",
        {"figures": project(engine.state.rules)["turn"]["pending_activation"]["suggested_figures"]},
    )
    play(engine, "PASS_COMBAT")
    rng.push(*([1] * 16), *([1] * 8))  # nobody hits
    play(engine, "PASS_COMBAT", {}, "seat-2")
    result = engine.state.rules.last_combat
    assert result["outcome"] == "draw" and result["withdrawn_unit_id"] == hg["id"]
    moved_hg = circles(unit(engine, "seat-1", "hearthguards"))
    assert not any(
        math.dist((a.x, a.y), (b.x, b.y)) <= a.r + b.r + 5
        for a in moved_hg
        for b in circles(unit(engine, "seat-2", "warriors"))
    )
    # Second charge: the Warriors are wiped out; no withdrawal, and nearby friends tire.
    hg = unit(engine, "seat-1", "hearthguards")
    play(
        engine,
        "ACTIVATE_UNIT",
        {
            "unit_id": hg["id"],
            "action": "charge",
            "die_id": "seat-1/die/3",
            "target_unit_id": warriors["id"],
        },
    )
    play(
        engine,
        "CHARGE_UNIT",
        {"figures": project(engine.state.rules)["turn"]["pending_activation"]["suggested_figures"]},
    )
    play(engine, "PASS_COMBAT")
    # 16 hits and one back; the attacker's defence fails, the Warriors save nothing.
    rng.push(*([6] * 16), 6, *([1] * 7), 1, *([1] * 16))
    play(engine, "PASS_COMBAT", {}, "seat-2")
    # The Warriors are wiped out first; the attacker still chooses its loss, with nobody left to touch.
    c = engine.state.rules.combat
    assert (c["step"], c["next_seat_id"], c["attacker"]["casualties"]) == (
        "casualties",
        "seat-1",
        1,
    )
    assert isinstance(
        play(engine, "REMOVE_CASUALTIES", {"figure_ids": c["attacker"]["suggested_casualty_ids"]}),
        Accepted,
    )
    result = engine.state.rules.last_combat
    assert result["outcome"] == "attacker" and result["withdrawn_unit_id"] is None
    assert result["destroyed_unit_ids"] == [warriors["id"]]
    assert all(u["id"] != warriors["id"] for u in engine.state.rules.units)


def test_charge_rules_and_exhausted_attacks() -> None:
    target = [Circle(3000, 3000, 125)]
    start = [Circle(3000, 3000 - 250 - BANDS["M"], 125)]
    touch = [Circle(3000, 3000 - 250, 125)]
    assert charge_problem(start, touch, False, target, [], ()) is None
    short = [Circle(3000, 3000 - 250 - 10, 125)]
    assert "base contact" in str(charge_problem(start, short, False, target, [], ()))
    beyond = [Circle(3000, 3000 - 250 - BANDS["M"] - 1, 125)]
    assert "further than M" in str(charge_problem(beyond, touch, False, target, [], ()))
    melee: Any = {
        "attacker": {"exhausted": True, "attack_rolls": [], "hits": None, "armour": 4},
        "defender": {"exhausted": False, "armour": 4, "hits": None},
    }
    # Exhausted at the start of the melee: -1 to every attack die, so 4s miss Armour 4.
    assert _apply_roll(melee, "attacker", "attack", [4, 4, 5, 6])["attacker"]["hits"] == 2
