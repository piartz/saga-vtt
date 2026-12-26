"""MVP M5b: charges, melee, casualties, outcome, and withdrawal (R15, R18-R20)."""

from __future__ import annotations

import math
from dataclasses import replace
from typing import Any

from test_deployment import answer, play, refused
from test_shooting import deploy, grid
from test_shooting import check_web_fixture as write_fixture
from test_turns import DiceRng, moved

from app.commands.validation import PROTOCOL_SCHEMA, schema_error
from app.engine import Accepted, Command, InMemoryEventStore, Rejection
from app.geometry import Circle
from app.rules.saga import GameConfig, project, saga_engine
from app.rules.saga.deployment import BANDS
from app.rules.saga import SagaRules
from app.rules.saga.melee import (
    _apply_roll,
    _end,
    can_close_ranks,
    charge_problem,
    decide_melee,
    start_melee,
    touching,
)
from test_deployment import PACK, place_terrain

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
    assert c["kind"] == "melee" and (c["step"], c["next_seat_id"]) == ("close_ranks", "seat-2")
    refused(engine, "PASS_COMBAT", {}, "wrong_step")
    refused(engine, "CLOSE_RANKS", {"close": True}, "defender_only")
    assert isinstance(play(engine, "CLOSE_RANKS", {"close": False}, "seat-2"), Accepted)
    c = engine.state.rules.combat
    assert (c["step"], c["next_seat_id"], c["closed_ranks"]) == ("abilities", "seat-1", False)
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
    play(engine, "CLOSE_RANKS", {"close": False}, "seat-2")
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
    answer(engine)
    play(
        engine,
        "CHARGE_UNIT",
        {"figures": project(engine.state.rules)["turn"]["pending_activation"]["suggested_figures"]},
    )
    play(engine, "CLOSE_RANKS", {"close": False}, "seat-2")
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


def test_closing_ranks_halves_the_dice_and_saves_on_four() -> None:
    engine, rng = melee_engine()
    hg = advance(engine)
    warriors = unit(engine, "seat-2", "warriors")
    charge = {
        "unit_id": hg["id"],
        "action": "charge",
        "die_id": "seat-1/die/2",
        "target_unit_id": warriors["id"],
    }
    play(engine, "ACTIVATE_UNIT", charge)
    suggestion = project(engine.state.rules)["turn"]["pending_activation"]["suggested_figures"]
    play(engine, "CHARGE_UNIT", {"figures": suggestion})
    assert isinstance(play(engine, "CLOSE_RANKS", {"close": True}, "seat-2"), Accepted)
    d = engine.state.rules.combat["defender"]
    # Eight Warriors: 8 dice, half discarded (rounded up) leaves 4; hits are cancelled on 4+.
    assert (d["starting_pool"], d["attack_dice"], d["save_on"]) == (4, 4, 4)
    assert engine.state.rules.combat["closed_ranks"] is True
    play(engine, "PASS_COMBAT")
    rng.push(*([4] * 4 + [1] * 12), 1, 1, 1, 1)  # four hits; none back
    rng.push(4, 4, 3, 3)  # two 4s cancel two hits
    play(engine, "PASS_COMBAT", {}, "seat-2")
    c = engine.state.rules.combat
    assert (c["defender"]["cancelled"], c["defender"]["casualties"]) == (2, 2)


def test_who_may_close_ranks_and_its_withdrawal_rule() -> None:
    def kit(name: str) -> Any:
        return {"loadout_id": name}

    assert can_close_ranks(PACK, kit("warriors-foot"))
    assert can_close_ranks(PACK, kit("warlord-foot"))
    assert not can_close_ranks(PACK, kit("levies-bow"))  # bows forbid it (Q05)
    assert not can_close_ranks(PACK, kit("hearthguards-horse"))  # so do horses
    # A defender that closed ranks and is not outnumbered sends even a winning attacker back.
    engine, _ = melee_engine()
    state = engine.state.rules
    attacker = next(
        u for u in state.units if u["seat_id"] == "seat-1" and u["profile_id"] == "warlord"
    )
    defender = unit(engine, "seat-2", "warriors")
    side: Any = {
        "attack_rolls": [],
        "hits": 0,
        "defence_rolls": [],
        "cancelled": 0,
        "resilience_cancelled": 0,
        "bodyguard_ids": [],
    }
    combat: Any = {
        "kind": "melee",
        "attacker_unit_id": attacker["id"],
        "target_unit_id": defender["id"],
        "attacker_seat_id": "seat-1",
        "defender_seat_id": "seat-2",
        "step": "abilities",
        "next_seat_id": None,
        "passes": 2,
        "defender_cover": "none",
        "closed_ranks": True,
        "attacker": {**side, "removed_ids": []},
        "defender": {**side, "removed_ids": ["seat-2/warriors/1"]},
    }
    events = _end(PACK, replace(state, combat=combat), {})
    result = next(e for e in events if e.type == "COMBAT_ENDED").payload["result"]
    assert result["outcome"] == "attacker" and result["withdrawn_unit_id"] == attacker["id"]


def test_a_five_die_pool_closes_to_two_and_never_exceeds_four() -> None:
    """RC10: ceil(5/2) = 3 dice are discarded; later bonuses stop at twice the halved pool."""
    engine, _ = melee_engine()
    state = engine.state.rules
    rules = SagaRules(PACK)
    attacker = unit(engine, "seat-1", "hearthguards")
    five = {
        **unit(engine, "seat-2", "warriors"),
        "figures": unit(engine, "seat-2", "warriors")["figures"][:5],
    }
    extra = {
        "id": "seat-2/die/4",
        "seat_id": "seat-2",
        "state": "placed",
        "value": 1,
        "ability_id": "combat_bonus",
    }
    state = replace(
        state,
        units=tuple(five if u["id"] == five["id"] else u for u in state.units),
        dice=tuple(extra if d["id"] == extra["id"] else d for d in state.dice),
        combat=start_melee(PACK, attacker, 0, five, state.terrain),
    )

    def act(kind: str, seat: str, payload: Any) -> None:
        nonlocal state
        plan = decide_melee(PACK, state, Command(kind, seat, payload))
        assert not isinstance(plan, Rejection), plan
        for event in plan.events:
            state = rules.reduce(state, event)

    act("CLOSE_RANKS", "seat-2", {"close": True})
    assert (state.combat["defender"]["starting_pool"], state.combat["defender"]["attack_dice"]) == (
        2,
        2,
    )
    act("PASS_COMBAT", "seat-1", {})
    act(
        "TRIGGER_COMBAT_ABILITY", "seat-2", {"die_id": "seat-2/die/3", "bonus": "attack"}
    )  # rare: +2
    assert state.combat["defender"]["attack_dice"] == 4
    act("PASS_COMBAT", "seat-1", {})
    act(
        "TRIGGER_COMBAT_ABILITY", "seat-2", {"die_id": "seat-2/die/4", "bonus": "attack"}
    )  # +1, lost
    assert state.combat["defender"]["attack_dice"] == 4


def fatigued_charge(engine: Any, second_move: int) -> tuple[dict[str, Any], dict[str, Any]]:
    """Two moves leave the Hearthguards with one fatigue, then they declare a charge."""
    hg = unit(engine, "seat-1", "hearthguards")
    for number, dy in ((1, BANDS["M"]), (2, second_move)):
        play(
            engine,
            "ACTIVATE_UNIT",
            {"unit_id": hg["id"], "action": "move", "die_id": f"seat-1/die/{number}"},
        )
        play(engine, "MOVE_UNIT", {"figures": moved(hg["figures"], dy=dy)})
        hg = next(u for u in engine.state.rules.units if u["id"] == hg["id"])
    assert hg["fatigue"] == 1
    warriors = unit(engine, "seat-2", "warriors")
    charge = {
        "unit_id": hg["id"],
        "action": "charge",
        "die_id": "seat-1/die/3",
        "target_unit_id": warriors["id"],
    }
    assert isinstance(play(engine, "ACTIVATE_UNIT", charge), Accepted)
    response = engine.state.rules.pending_response
    assert response is not None
    assert (response["action"], response["target_unit_id"]) == ("charge", warriors["id"])
    assert (response["can_cancel"], response["can_reduce"]) == (False, True)
    return hg, warriors


def test_a_charge_limited_to_s_is_re_planned_within_s() -> None:
    engine, _ = melee_engine()
    hg, warriors = fatigued_charge(engine, BANDS["S"] // 2)  # now exactly S from the Warriors
    refused(engine, "CHARGE_UNIT", {"figures": moved(hg["figures"])}, "awaiting_response")
    before = engine.head.position
    play(engine, "RESPOND_TO_ACTIVATION", {"response": "reduce"}, "seat-2")
    kinds = [e.event.type for e in engine.store_events(before)]
    assert kinds == ["FATIGUE_CHANGED", "ACTIVATION_REDUCED", "CHARGE_DECLARED"]
    pending = project(engine.state.rules)["turn"]["pending_activation"]
    assert pending["reduced"] is True and pending["target_unit_id"] == warriors["id"]
    start = {f["id"]: f for f in hg["figures"]}
    for p in pending["suggested_figures"]:
        travelled = math.dist((p["x_q"], p["y_q"]), (start[p["id"]]["x_q"], start[p["id"]]["y_q"]))
        assert travelled <= BANDS["S"]
    figures = [
        {"id": p["id"], "x_q": p["x_q"], "y_q": p["y_q"]} for p in pending["suggested_figures"]
    ]
    assert isinstance(play(engine, "CHARGE_UNIT", {"figures": figures}), Accepted)
    assert engine.state.rules.combat is not None
    assert not engine.state.rules.pending_reduced


def test_a_charge_limited_to_s_that_cannot_reach_is_cancelled() -> None:
    engine, _ = melee_engine()
    hg, _ = fatigued_charge(engine, 100)  # now beyond S but within M of the Warriors
    before = engine.head.position
    play(engine, "RESPOND_TO_ACTIVATION", {"response": "reduce"}, "seat-2")
    kinds = [e.event.type for e in engine.store_events(before)]
    assert kinds == ["FATIGUE_CHANGED", "ACTIVATION_REDUCED", "ACTIVATION_CANCELLED"]
    assert engine.store_events(before)[-1].event.payload["reason"] == "out_of_reach"
    rules = engine.state.rules
    assert rules.pending_charge is None and rules.pending_activation is None
    assert not rules.pending_reduced and rules.combat is None
    after = next(u for u in rules.units if u["id"] == hg["id"])
    assert (after["fatigue"], after["activations_this_turn"]) == (0, 2)
    assert isinstance(play(engine, "END_TURN"), Accepted)
