"""MVP M4: Clash terrain setup and terrain effects on movement and fatigue (R05, R06, R14)."""

from __future__ import annotations

from typing import Any

import pytest
from test_deployment import EDGE_TERRAIN, answer, play, refused, setup
from test_turns import activation_turn, battle_engine, finish_pregame, moved, placed_on, unit

from app.engine import Accepted
from app.geometry import INCH, Circle
from app.rules.saga.deployment import BANDS
from app.rules.saga.movement import manoeuvre_problem, movement_problem
from app.rules.saga.terrain import end_fatigue, placement_problem

FOOT, HORSE = 125, 200


def piece(type_id: str, x: int, y: int, size: str = "small", inches: int = 6) -> dict[str, Any]:
    return {"type_id": type_id, "size": size, "diameter_q": inches * INCH, "x_q": x, "y_q": y}


def placed(type_id: str, x: int, y: int, inches: int = 6, size: str = "small") -> Any:
    return {
        "id": f"t-{x}-{y}",
        "type_id": type_id,
        "size": size,
        "x_q": x,
        "y_q": y,
        "radius_q": inches * INCH // 2,
    }


def test_terrain_setup_alternates_from_the_first_player_within_the_catalog() -> None:
    engine, _ = setup()
    play(engine, "ROLL_FIRST_PLAYER")  # seat-1 rolls 6 against 2
    state = engine.state.rules
    assert (state.deployment_stage, state.deployment_actor()) == ("terrain", "seat-1")
    refused(engine, "PLACE_TERRAIN", piece("woods", 6096, 4572), "not_deploying", "seat-2")
    refused(engine, "DECLINE_TERRAIN", {}, "no_final_offer")
    for bad, words in (
        (piece("castle", 6096, 4572), "not part of this scenario"),
        (piece("hill", 6096, 4572), "large pieces only"),
        (piece("woods", 6096, 4572, inches=9), "4 to 8 inches"),
        (piece("woods", 6096, 4572, "large", 13), "6 to 12 inches"),
        (piece("woods", 500, 4572), "wholly on the table"),
    ):
        result = play(engine, "PLACE_TERRAIN", bad)
        assert result.code == "invalid_terrain" and words in result.message, (bad, result)
    # The first piece may go anywhere on the table.
    big = piece("woods", 6096, 4572, "large", 12)
    assert isinstance(play(engine, "PLACE_TERRAIN", big), Accepted)
    assert engine.state.rules.deployment_actor() == "seat-2"
    refused(
        engine,
        "MOVE_TERRAIN",
        {"piece_id": "terrain/1", "x_q": 6096, "y_q": 4572},
        "too_little_terrain",
        "seat-2",
    )
    # Edge to edge at least S: exactly S is allowed, one quantum closer is not.
    gap = BANDS["S"] + 6 * INCH + 3 * INCH
    close = play(engine, "PLACE_TERRAIN", piece("woods", 6096 + gap - 1, 4572), "seat-2")
    assert close.code == "invalid_terrain" and "at least S" in close.message
    assert isinstance(
        play(engine, "PLACE_TERRAIN", piece("woods", 6096 + gap, 4572), "seat-2"), Accepted
    )
    second_large = play(engine, "PLACE_TERRAIN", piece("woods", 2000, 1600, "large", 8), "seat-1")
    assert "Only one large" in second_large.message
    assert isinstance(play(engine, "PLACE_TERRAIN", piece("woods", 1600, 1600), "seat-1"), Accepted)
    too_many = play(engine, "PLACE_TERRAIN", piece("woods", 1600, 7500), "seat-2")
    assert "maximum of 3 Woods" in too_many.message
    # With three pieces down, seat-2 moves one instead of placing: at most M, still S apart.
    first = engine.state.rules.terrain[2]
    refused(
        engine,
        "MOVE_TERRAIN",
        {"piece_id": first["id"], "x_q": 1600, "y_q": 1600 + BANDS["M"] + 1},
        "invalid_terrain",
        "seat-2",
    )
    assert isinstance(
        play(
            engine,
            "MOVE_TERRAIN",
            {"piece_id": first["id"], "x_q": 1600, "y_q": 1600 + BANDS["M"]},
            "seat-2",
        ),
        Accepted,
    )
    state = engine.state.rules
    assert (state.terrain_final_offer, state.deployment_actor()) == (True, "seat-1")
    refused(
        engine, "MOVE_TERRAIN", {"piece_id": first["id"], "x_q": 1600, "y_q": 1600}, "final_offer"
    )
    # The opponent places one final piece, which ends terrain setup.
    assert isinstance(play(engine, "PLACE_TERRAIN", piece("marsh", 10600, 1600)), Accepted)
    state = engine.state.rules
    assert (state.deployment_stage, state.deployment_actor(), len(state.terrain)) == (
        "declaration",
        "seat-1",
        4,
    )
    refused(engine, "PLACE_TERRAIN", piece("marsh", 10600, 7500), "terrain_locked")
    refused(engine, "DECLINE_TERRAIN", {}, "terrain_locked")


def test_terrain_rules_for_sizes_counts_and_table() -> None:
    hill = placed("hill", 6096, 4572, 12, "large")
    assert placement_problem("hill", "large", 12 * INCH, (6096, 4572), ()) is None
    assert "maximum of 1 Hill" in str(
        placement_problem("hill", "large", 6 * INCH, (1000, 8000), (hill,))
    )
    assert placement_problem("marsh", "small", 4 * INCH, (508, 508), ()) is None
    assert "wholly on the table" in str(
        placement_problem("marsh", "small", 4 * INCH, (507, 508), ())
    )
    assert "4 to 8 inches" in str(
        placement_problem("marsh", "small", 4 * INCH - 1, (2000, 2000), ())
    )


@pytest.mark.parametrize(
    ("type_id", "slowed"), [("fields", True), ("marsh", True), ("hill", False)]
)
def test_any_figure_in_difficult_terrain_slows_the_whole_unit_to_s(
    type_id: str, slowed: bool
) -> None:
    # Two figures side by side; only the left one's path crosses the piece.
    starts = [Circle(3000, 2000, FOOT), Circle(3270, 2000, FOOT)]
    terrain = (placed(type_id, 2300, 2800),)  # radius 762: reaches x = 3062 at y = 2800
    full = [Circle(f.x, f.y + BANDS["M"], FOOT) for f in starts]
    problem = movement_problem(starts, full, False, [], terrain=terrain)
    assert (problem is not None and "further than S" in problem) is slowed
    exact = [Circle(f.x, f.y + BANDS["S"], FOOT) for f in starts]
    assert movement_problem(starts, exact, False, [], terrain=terrain) is None
    # A path that only passes the piece at more than a base's reach is not slowed.
    clear = (placed(type_id, 3000 - 762 - FOOT, 2800),)  # touching, not overlapping
    assert movement_problem(starts, full, False, [], terrain=clear) is None


def test_starting_or_ending_in_uneven_terrain_slows_too_and_horses_lose_l() -> None:
    fields = (placed("fields", 3000, 3000),)
    inside = [Circle(3000, 3000, HORSE)]
    out = [Circle(3000, 3000 + BANDS["S"] + 1, HORSE)]
    assert "further than S" in str(movement_problem(inside, out, True, [], terrain=fields))
    far = [Circle(3000, 3000 - 3000, HORSE)]
    into = [Circle(3000, 3000 - 3000 + BANDS["L"], HORSE)]
    assert "further than S" in str(movement_problem(far, into, True, [], terrain=fields))
    assert movement_problem(far, into, True, [], terrain=()) is None


def test_manoeuvres_need_open_terrain_throughout() -> None:
    woods = (placed("woods", 3000, 4000),)
    start = [Circle(3000, 3000, FOOT)]
    assert "open terrain" in str(manoeuvre_problem([Circle(3000, 3500, FOOT)], [], woods))
    assert manoeuvre_problem(start, [], woods) is None
    through = [Circle(3000, 3000 + BANDS["M"], FOOT)]
    assert "open terrain" in str(
        movement_problem(start, through, False, [], terrain=woods, manoeuvre=True)
    )
    hill = (placed("hill", 3000, 4000, 10, "large"),)
    assert movement_problem(start, through, False, [], terrain=hill, manoeuvre=True) is None


def test_dangerous_and_horse_fatigue_apply_only_when_the_move_ends_in_terrain() -> None:
    marsh = (placed("marsh", 3000, 3000),)
    fields = (placed("fields", 3000, 3000),)
    in_terrain, outside = [Circle(3000, 3000 + 762, FOOT)], [Circle(3000, 3000 + 762 + FOOT, FOOT)]
    assert end_fatigue(in_terrain, False, marsh) == ["dangerous_terrain"]
    assert end_fatigue(outside, False, marsh) == []  # touching the edge is not inside
    assert end_fatigue(in_terrain, False, fields) == []
    assert end_fatigue(in_terrain, True, fields) == ["horse_terrain"]
    assert end_fatigue(in_terrain, True, marsh) == ["dangerous_terrain", "horse_terrain"]


def test_ending_moves_in_terrain_adds_fatigue_in_play() -> None:
    # A marsh ahead of seat-1's Warlord (x = 800, y = 1500) and fields ahead of seat-2's mounted
    # Warlord (x = 800, y = 6700); the edge pieces stay where they are.
    terrain = [("marsh", 800, 3300), *EDGE_TERRAIN[:2], ("fields", 800, 5900)]
    engine, rng = battle_engine(terrain=terrain)
    finish_pregame(engine, rng)
    activation_turn(engine, rng, (1, 1, 1, 1), ["activate_hero_or_hearthguards"] * 4)
    warlord = unit(engine, "seat-1", "warlord")
    die = placed_on(engine, "seat-1", "activate_hero_or_hearthguards")
    play(engine, "ACTIVATE_UNIT", {"unit_id": warlord["id"], "action": "move", "die_id": die})
    refused(
        engine,
        "MOVE_UNIT",
        {"figures": moved(warlord["figures"], dy=BANDS["S"] + 1)},
        "invalid_move",
    )
    assert isinstance(
        play(engine, "MOVE_UNIT", {"figures": moved(warlord["figures"], dy=BANDS["S"])}), Accepted
    )
    fatigue = [e.event.payload for e in engine.store_events() if e.event.type == "FATIGUE_CHANGED"]
    assert fatigue[-1] == {"unit_id": warlord["id"], "fatigue": 1, "reason": "dangerous_terrain"}
    # Leaving the marsh crosses it again but ends outside: only the repeated-move fatigue.
    die = placed_on(engine, "seat-1", "activate_hero_or_hearthguards")
    play(engine, "ACTIVATE_UNIT", {"unit_id": warlord["id"], "action": "move", "die_id": die})
    answer(engine)
    current = unit(engine, "seat-1", "warlord")
    assert isinstance(
        play(engine, "MOVE_UNIT", {"figures": moved(current["figures"], dy=-BANDS["S"])}), Accepted
    )
    reasons = [
        e.event.payload["reason"]
        for e in engine.store_events()
        if e.event.type == "FATIGUE_CHANGED"
    ]
    assert reasons == ["dangerous_terrain", "repeated_activation"]
    assert isinstance(play(engine, "END_TURN"), Accepted)
    activation_turn(engine, rng, (1, 1, 1, 1), ["activate_hero_or_hearthguards"] * 4)
    horse = unit(engine, "seat-2", "warlord")
    die = placed_on(engine, "seat-2", "activate_hero_or_hearthguards")
    play(
        engine, "ACTIVATE_UNIT", {"unit_id": horse["id"], "action": "move", "die_id": die}, "seat-2"
    )
    refused(
        engine,
        "MOVE_UNIT",
        {"figures": moved(horse["figures"], dy=-BANDS["M"])},
        "invalid_move",
        "seat-2",
    )
    assert isinstance(
        play(engine, "MOVE_UNIT", {"figures": moved(horse["figures"], dy=-BANDS["S"])}, "seat-2"),
        Accepted,
    )
    assert unit(engine, "seat-2", "warlord")["fatigue"] == 1
    last = [e.event.payload for e in engine.store_events() if e.event.type == "FATIGUE_CHANGED"][-1]
    assert last["reason"] == "horse_terrain"
