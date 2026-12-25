"""MVP M2: exact deployment geometry, Clash quotas, ownership, and replay (Q09-Q11)."""

from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient

from app.commands.validation import PROTOCOL_SCHEMA, schema_error
from app.engine import Accepted, Command, Duplicate, GameEngine, InMemoryEventStore, Rejection
from app.engine.rng import ScriptedRng
from app.engine.table import TableState
from app.geometry import INCH, Circle, connected, overlaps, wholly_inside, within
from app.protocol_generated import PROTOCOL_VERSION
from app.rooms import ROOMS, create_room
from app.rules.packs import load_pack
from app.rules.saga import GameConfig, SagaRules, SagaState, project, saga_engine
from app.rules.saga.deployment import (
    BANDS,
    TABLE_DEPTH,
    TABLE_WIDTH,
    can_form,
    deployment_zone,
    formation_problem,
    placement_problem,
)

PACK = load_pack("generic", "1")
Engine = GameEngine[TableState[SagaState]]
BUNDLES = [{"profile_id": "hearthguards", "points": 2}, {"profile_id": "warriors", "points": 2}]


def play(engine: Engine, kind: str, payload: Any = None, seat: str = "seat-1") -> Any:
    version = engine.head.state_version
    return engine.execute(Command(kind, seat, payload or {}, f"m{version}", version))


def answer(engine: Engine, response: str = "accept") -> None:
    """The opponent answers a pending fatigue response window, if one is open (P08.1)."""
    if engine.state.rules.pending_response is None:
        return
    other = next(s for s in engine.state.seat_ids if s != engine.state.rules.turn_seat_id)
    result = play(engine, "RESPOND_TO_ACTIVATION", {"response": response}, other)
    assert isinstance(result, Accepted), result


def setup(
    draws: list[int] | None = None, store: InMemoryEventStore | None = None
) -> tuple[Engine, ScriptedRng]:
    rng = ScriptedRng([5, 1] if draws is None else draws)
    engine = saga_engine("deployment", GameConfig(points=4), rng=rng, store=store)
    for seat in ("seat-1", "seat-2"):
        assert isinstance(
            engine.execute(Command("CLAIM_SEAT", "connection", {"seat_id": seat})), Accepted
        )
    for seat in ("seat-1", "seat-2"):
        assert isinstance(
            play(engine, "SUBMIT_RECRUITMENT", {"bundles": BUNDLES, "exchange": None}, seat),
            Accepted,
        )
    return engine, rng


# Three small pieces along the right-hand table edge, clear of every test unit and path.
EDGE_TERRAIN = [("rocky_ground", 11430, 1524), ("ruins", 11430, 4572), ("fields", 11430, 7620)]


def place_terrain(engine: Engine, pieces: list[tuple[str, int, int]] | None = None) -> None:
    """Clash terrain setup: alternate placements of small 6-inch pieces from the first player,
    then the next seat moves a piece in place and the other declines a final piece."""
    first = engine.state.rules.first_seat_id
    assert first is not None and engine.state.rules.deployment_stage == "terrain"
    other = "seat-2" if first == "seat-1" else "seat-1"
    seats = [first, other]
    pieces = pieces or EDGE_TERRAIN
    for index, (type_id, x, y) in enumerate(pieces):
        piece = {"type_id": type_id, "size": "small", "diameter_q": 6 * INCH, "x_q": x, "y_q": y}
        assert isinstance(play(engine, "PLACE_TERRAIN", piece, seats[index % 2]), Accepted)
    mover = seats[len(pieces) % 2]
    piece = engine.state.rules.terrain[0]
    stay = {"piece_id": piece["id"], "x_q": piece["x_q"], "y_q": piece["y_q"]}
    assert isinstance(play(engine, "MOVE_TERRAIN", stay, mover), Accepted)
    assert isinstance(play(engine, "DECLINE_TERRAIN", {}, seats[(len(pieces) + 1) % 2]), Accepted)
    assert engine.state.rules.deployment_stage == "declaration"


def declared_engine(
    count: int = 5, draws: list[int] | None = None, store: InMemoryEventStore | None = None
) -> Engine:
    engine, _ = setup(draws, store)
    assert isinstance(play(engine, "ROLL_FIRST_PLAYER"), Accepted)
    place_terrain(engine)
    first = engine.state.rules.first_seat_id
    assert first is not None
    assert isinstance(play(engine, "DECLARE_UNIT_COUNT", {"units": count}, first), Accepted)
    return engine


def positions(size: int, x: int = 1000, y: int = 1500, radius: int = 125) -> list[dict[str, int]]:
    return [
        {"x_q": x + (i % 4) * (2 * radius + 20), "y_q": y + (i // 4) * (2 * radius + 20)}
        for i in range(size)
    ]


def deploy(engine: Engine, loadout: str, size: int, x: int = 1000, seat: str = "seat-1") -> Any:
    return play(
        engine,
        "DEPLOY_UNIT",
        {
            "loadout_id": loadout,
            "figures": positions(
                size, x, 1500 if seat == "seat-1" else 6700, 200 if "horse" in loadout else 125
            ),
        },
        seat,
    )


def refused(engine: Engine, kind: str, payload: Any, code: str, seat: str = "seat-1") -> None:
    before = engine.state, engine.head, engine.store_events()
    result = play(engine, kind, payload, seat)
    assert isinstance(result, Rejection) and result.code == code, result
    assert (engine.state, engine.head, engine.store_events()) == before


@pytest.mark.parametrize("reach", [INCH, *BANDS.values()])
def test_exact_edge_distance_equality_and_one_quantum(reach: int) -> None:
    a = Circle(0, 0, 125)
    assert within(a, Circle(reach + 250 - 1, 0, 125), reach)
    assert within(a, Circle(reach + 250, 0, 125), reach)
    assert not within(a, Circle(reach + 250 + 1, 0, 125), reach)
    # Squared distance, rather than a rounded square root, also governs diagonals.
    assert within(a, Circle(3 * (reach + 250), 4 * (reach + 250), 125), 5 * (reach + 250) - 250)


def test_overlap_and_whole_footprint_bounds_are_exact() -> None:
    a = Circle(125, 125, 125)
    assert not overlaps(a, Circle(375, 125, 125))
    assert overlaps(a, Circle(374, 125, 125))
    assert wholly_inside(a, 0, 0, 250, 250)
    assert not wholly_inside(Circle(124, 125, 125), 0, 0, 250, 250)
    assert placement_problem([a, Circle(375, 125, 125)], (0, 0, 1000, 1000), []) is None


@pytest.mark.parametrize("seat", [0, 1])
@pytest.mark.parametrize("radius", [125, 200])
def test_method_a_tests_whole_bases_at_both_zone_edges(seat: int, radius: int) -> None:
    x0, y0, x1, y1 = deployment_zone(seat)
    assert x0 == 0 and x1 == 48 * INCH
    assert y1 - y0 == 8 * INCH
    for y in (y0 + radius, y1 - radius):
        assert placement_problem([Circle(radius, y, radius)], (x0, y0, x1, y1), []) is None
    for y in (y0 + radius - 1, y1 - radius + 1):
        assert placement_problem([Circle(radius, y, radius)], (x0, y0, x1, y1), [])


def test_deployment_uses_placed_neighbors_and_a_real_reference_figure() -> None:
    assert formation_problem([Circle(0, 0, 125)], False) is None
    line = [Circle(x, 0, 125) for x in (0, 750, 1500)]
    assert connected(line, BANDS["VS"])
    assert formation_problem(line, False) is None  # middle figure, not first, is reference
    assert formation_problem([line[0], line[2], line[1]], False) is not None
    # Each link is legal, but no actual figure's S circle holds the entire foot unit.
    wide = [Circle(x, 0, 125) for x in (0, 600, 1200, 1800, 2400)]
    assert connected(wide, BANDS["VS"])
    assert formation_problem(wide, False) is not None
    assert formation_problem(wide, True) is None
    assert not connected([*line, Circle(5000, 0, 125)], BANDS["VS"])


@pytest.mark.parametrize(("mounted", "radius"), [(False, 125), (True, 200)])
def test_formation_circle_is_centred_on_the_reference_and_holds_whole_bases(
    mounted: bool, radius: int
) -> None:
    """p.8 and the p.16 diagram: a circle of radius S (M) around the reference figure's centre
    must contain every base entirely (I03); measuring base edge to base edge would allow more."""
    reach = BANDS["M"] if mounted else BANDS["S"]
    # A symmetric chain along x: only the middle figure (at 0) can be the reference, and both
    # end figures touch its circle from inside. Every VS gap is legal.
    def chain(end: int) -> list[Circle]:
        xs = sorted({*range(0, end, 2 * radius + 100), end})
        return [Circle(sign * x, 0, radius) for x in xs for sign in (1, -1) if sign == 1 or x]

    exact = chain(reach - radius)
    assert connected(exact, BANDS["VS"])
    assert formation_problem(exact, mounted, ordered=False) is None
    beyond = chain(reach - radius + 1)
    assert connected(beyond, BANDS["VS"])
    assert formation_problem(beyond, mounted, ordered=False) is not None
    # Measuring base edge to base edge would have accepted ends two radii further out.
    edge_measure = chain(reach + radius)
    assert connected(edge_measure, BANDS["VS"])
    assert formation_problem(edge_measure, mounted, ordered=False) is not None


def test_pool_feasibility_includes_warlord_and_every_profile() -> None:
    pool = {"warlord": 1, "hearthguards": 8, "warriors": 16}
    assert not can_form(PACK, pool, 3)
    assert can_form(PACK, pool, 4) and can_form(PACK, pool, 7)
    assert not can_form(PACK, pool, 8)
    assert not can_form(PACK, {"hearthguards": 2}, None)
    assert can_form(PACK, {}, 0) and not can_form(PACK, {}, 1)


@pytest.mark.parametrize(
    ("draws", "first", "coin"),
    [
        ([5, 1], "seat-1", None),
        ([0, 5], "seat-2", None),
        ([2, 2, 0], "seat-1", 1),
        ([5, 5, 1], "seat-2", 2),
    ],
)
def test_first_player_d6_and_bound_coin_tie_replay_without_redrawing(
    draws: list[int], first: str, coin: int | None
) -> None:
    store = InMemoryEventStore()
    engine, rng = setup(draws, store)
    version = engine.head.state_version
    command = Command("ROLL_FIRST_PLAYER", "seat-2", {}, "first", version)
    result = engine.execute(command)
    assert isinstance(result, Accepted)
    assert rng.draws == len(draws)
    assert result.events[-1].event.payload == {
        "first_seat_id": first,
        "rolls": [draws[0] + 1, draws[1] + 1],
        "coin": coin,
    }
    assert project(engine.state.rules)["deployment"]["active_seat_id"] == first
    assert isinstance(engine.execute(command), Duplicate) and rng.draws == len(draws)
    rebuilt = saga_engine("deployment", GameConfig(points=4), store=store, rng=ScriptedRng([]))
    assert rebuilt.state == engine.state
    refused(engine, "ROLL_FIRST_PLAYER", {}, "first_player_set")


@pytest.mark.parametrize(
    ("count", "sizes"),
    [
        (4, [1, 8, 8, 8]),
        (5, [1, 4, 8, 4, 8]),
        (6, [1, 4, 8, 4, 4, 4]),
        (7, [1, 4, 4, 4, 4, 4, 4]),
    ],
)
@pytest.mark.parametrize("first_seat", ["seat-1", "seat-2"])
def test_clash_odd_even_batches_dynamic_grouping_equipment_and_completion(
    count: int, sizes: list[int], first_seat: str
) -> None:
    store = InMemoryEventStore()
    engine = declared_engine(count, [5, 1] if first_seat == "seat-1" else [1, 5], store)
    other = "seat-2" if first_seat == "seat-1" else "seat-1"
    opening = (count + 1) // 2
    for index in range(opening):
        loadout = (
            "warlord-foot" if index == 0 else "hearthguards-foot" if index == 1 else "warriors-foot"
        )
        assert isinstance(
            deploy(engine, loadout, sizes[index], 800 + index * 1700, first_seat), Accepted
        )
    assert engine.state.rules.deployment_stage == "first_batch"
    assert len(engine.state.rules.editable_unit_ids) == opening
    if count == 5 and first_seat == "seat-1":
        # Exercise movement and return/reform in the shared browser fixture as well.
        unit = engine.state.rules.units[-1]
        original = [{"x_q": f["x_q"], "y_q": f["y_q"]} for f in unit["figures"]]
        assert isinstance(
            play(
                engine,
                "REPOSITION_DEPLOYMENT_UNIT",
                {
                    "unit_id": unit["id"],
                    "figures": [{"x_q": f["x_q"] + 100, "y_q": f["y_q"]} for f in original],
                },
            ),
            Accepted,
        )
        assert isinstance(play(engine, "RETURN_DEPLOYMENT_UNIT", {"unit_id": unit["id"]}), Accepted)
        assert isinstance(
            play(engine, "DEPLOY_UNIT", {"loadout_id": unit["loadout_id"], "figures": original}),
            Accepted,
        )
        assert engine.state.rules.units[-1]["id"] != unit["id"]
    assert isinstance(play(engine, "FINISH_DEPLOYMENT", {}, first_seat), Accepted)
    assert engine.state.rules.deployment_stage == "opponent"
    assert engine.state.rules.editable_unit_ids == ()
    assert engine.state.rules.deployment_actor() == other
    # The second seat organizes its entire pool without declaring a count or matching N.
    for index, (loadout, size) in enumerate(
        [
            ("warlord-horse", 1),
            ("hearthguards-horse", 8),
            ("warriors-foot", 12),
            ("warriors-foot", 4),
        ]
    ):
        assert isinstance(deploy(engine, loadout, size, 800 + index * 2400, other), Accepted)
    assert engine.state.rules.deployment_stage == "opponent"
    assert isinstance(play(engine, "FINISH_DEPLOYMENT", {}, other), Accepted)
    assert engine.state.rules.deployment_stage == "remainder"
    for index in range(opening, count):
        loadout = "hearthguards-horse" if count >= 5 and index == opening else "warriors-foot"
        assert isinstance(
            deploy(engine, loadout, sizes[index], 800 + index * 1700, first_seat), Accepted
        )
    assert engine.state.rules.phase == "deployment"
    assert isinstance(play(engine, "FINISH_DEPLOYMENT", {}, first_seat), Accepted)
    state = engine.state.rules
    assert state.phase == "pregame" and state.deployment_stage == "complete"
    assert state.turn_number == 0 and state.turn_seat_id == other and state.dice_to_roll == 3
    assert not any(ids for pool in state.pools.values() for ids in pool.values())
    assert len(state.deployed(first_seat)) == count
    assert len(state.deployed(other)) == 4
    all_ids = [f["id"] for u in state.units for f in u["figures"]]
    assert len(all_ids) == len(set(all_ids)) == 50
    assert all(f["id"].startswith(u["seat_id"] + "/") for u in state.units for f in u["figures"])
    assert all(u["original_count"] == len(u["figures"]) for u in state.units)
    assert schema_error(project(state), PROTOCOL_SCHEMA["definitions"]["SagaGame"], "game") is None
    for stored in engine.store_events():
        schema = PROTOCOL_SCHEMA["events"][stored.event.type]["payload"]
        assert schema_error(dict(stored.event.payload), schema, stored.event.type) is None
    rebuilt = saga_engine("deployment", GameConfig(points=4), store=store, rng=ScriptedRng([]))
    assert project(rebuilt.state.rules) == project(state)
    if count == 5 and first_seat == "seat-1":
        check_web_fixture(engine)
    refused(
        engine,
        "DEPLOY_UNIT",
        {"loadout_id": "warlord-foot", "figures": positions(1)},
        "wrong_phase",
        first_seat,
    )


def check_web_fixture(engine: Engine) -> None:
    """The web reducer's fixture is the API's actual public contract, not a second model."""
    path = Path(__file__).resolve().parents[3] / "apps/web/tests/fixtures/deployment.json"
    initial = project(SagaRules(PACK).initial_state(GameConfig(points=4), ("seat-1", "seat-2")))
    seats = [{"seat_id": s, "claimed": True, "connected": True} for s in ("seat-1", "seat-2")]

    def snapshot(game: Any, position: int, version: int) -> dict[str, Any]:
        return {
            "kind": "EVENT",
            "type": "TABLE_SNAPSHOT",
            "seq": position + 2,
            "payload": {
                "game": game,
                "position": position,
                "state_version": version,
                "status": "active",
                "seats": seats,
                "self_seat_id": "seat-1",
            },
        }

    fixture = {
        "initial": snapshot(initial, 2, 2),
        "events": [
            {
                "kind": "EVENT",
                "type": e.event.type,
                "seq": e.position + 2,
                "position": e.position,
                "state_version": e.state_version,
                "payload": dict(e.event.payload),
            }
            for e in engine.store_events()
            if e.position > 2
        ],
        "final": snapshot(
            project(engine.state.rules), engine.head.position, engine.head.state_version
        ),
    }
    if os.environ.get("UPDATE_DEPLOYMENT_FIXTURE") == "1":
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(fixture, indent=2) + "\n")
    assert json.loads(path.read_text()) == fixture


def test_invalid_counts_and_explicit_handoff_preserve_state() -> None:
    engine, _ = setup()
    refused(
        engine,
        "DEPLOY_UNIT",
        {"loadout_id": "warlord-foot", "figures": positions(1)},
        "not_deploying",
    )
    play(engine, "ROLL_FIRST_PLAYER")
    refused(engine, "DECLARE_UNIT_COUNT", {"units": 5}, "terrain_setup")
    place_terrain(engine)
    refused(engine, "PLACE_TERRAIN", {"type_id": "woods", "size": "small", "diameter_q": 1524,
                                      "x_q": 6000, "y_q": 4572}, "terrain_locked")
    refused(engine, "DECLARE_UNIT_COUNT", {"units": 5}, "not_deploying", "seat-2")
    refused(engine, "DECLARE_UNIT_COUNT", {"units": 3}, "invalid_unit_count")
    refused(engine, "FINISH_DEPLOYMENT", {}, "count_required")
    play(engine, "DECLARE_UNIT_COUNT", {"units": 5})
    refused(engine, "DECLARE_UNIT_COUNT", {"units": 5}, "count_declared")
    refused(engine, "FINISH_DEPLOYMENT", {}, "incomplete_deployment")
    for kind, size, x in [
        ("hearthguards-foot", 4, 1000),
        ("hearthguards-foot", 4, 3000),
        ("warriors-foot", 8, 5000),
    ]:
        assert isinstance(deploy(engine, kind, size, x), Accepted)
    # Placing a full batch never auto-passes, and omitting the Warlord fails at finish.
    refused(engine, "FINISH_DEPLOYMENT", {}, "warlord_required")
    uid = engine.state.rules.units[-1]["id"]
    play(engine, "RETURN_DEPLOYMENT_UNIT", {"unit_id": uid})
    deploy(engine, "warlord-foot", 1, 5000)
    command = Command("FINISH_DEPLOYMENT", "seat-1", {}, "finish", engine.head.state_version)
    assert isinstance(engine.execute(command), Accepted)
    before = engine.head
    assert isinstance(engine.execute(command), Duplicate)
    assert engine.head == before and engine.state.rules.deployment_actor() == "seat-2"
    refused(
        engine,
        "DEPLOY_UNIT",
        {"loadout_id": "warriors-foot", "figures": positions(8)},
        "not_deploying",
    )


def test_legal_pool_partition_still_has_to_match_declared_count_at_finish() -> None:
    engine = declared_engine(7)
    for kind, size, x in [
        ("warlord-foot", 1, 800),
        ("hearthguards-foot", 4, 2500),
        ("hearthguards-foot", 4, 4500),
        ("warriors-foot", 8, 6500),
    ]:
        assert isinstance(deploy(engine, kind, size, x), Accepted)
    refused(engine, "FINISH_DEPLOYMENT", {}, "unusable_remainder")
    message = play(engine, "FINISH_DEPLOYMENT").message
    # Eight Warriors left for three declared units: the refusal says what is left and why.
    assert "8 Warriors" in message and "exactly 3 more units" in message and "1 to 2 units" in message
    uid = engine.state.rules.units[-1]["id"]
    play(engine, "RETURN_DEPLOYMENT_UNIT", {"unit_id": uid})
    deploy(engine, "warriors-foot", 4, 6500)
    assert isinstance(play(engine, "FINISH_DEPLOYMENT"), Accepted)


@pytest.mark.parametrize(
    ("loadout", "figures"),
    [
        ("warriors-horse", positions(4)),
        ("warlord-foot", positions(2)),
        ("hearthguards-foot", positions(12)),
    ],
)
def test_invalid_units_never_consume_the_pool(loadout: str, figures: Any) -> None:
    engine = declared_engine()
    refused(engine, "DEPLOY_UNIT", {"loadout_id": loadout, "figures": figures}, "invalid_unit")


def full_opening() -> Engine:
    engine = declared_engine()
    deploy(engine, "warlord-foot", 1, 6000)
    deploy(engine, "hearthguards-foot", 4, 1000)
    deploy(engine, "warriors-foot", 8, 8500)
    return engine


@pytest.mark.parametrize(
    ("index", "figures"),
    [
        (0, [{"x_q": 6000, "y_q": BANDS["S"]}]),
        (0, [{"x_q": 124, "y_q": 1500}]),
        (0, [{"x_q": TABLE_WIDTH, "y_q": 1500}]),
        (0, [{"x_q": 1000, "y_q": TABLE_DEPTH - 1500}]),
        (0, [{"x_q": 1000, "y_q": 1500}]),  # overlaps another unit
        (1, [{"x_q": x, "y_q": 1500} for x in (1000, 1100, 1500, 1800)]),
        (1, [{"x_q": x, "y_q": 1500} for x in (1000, 1300, 1600, 5000)]),
    ],
)
def test_invalid_draft_geometry_can_be_fixed_before_atomic_finish(index: int, figures: Any) -> None:
    engine = full_opening()
    unit = engine.state.rules.units[index]
    original = [{"x_q": f["x_q"], "y_q": f["y_q"]} for f in unit["figures"]]
    assert isinstance(
        play(engine, "REPOSITION_DEPLOYMENT_UNIT", {"unit_id": unit["id"], "figures": figures}),
        Accepted,
    )
    refused(engine, "FINISH_DEPLOYMENT", {}, "invalid_placement")
    assert engine.state.rules.deployment_stage == "first_batch"
    assert isinstance(
        play(engine, "REPOSITION_DEPLOYMENT_UNIT", {"unit_id": unit["id"], "figures": original}),
        Accepted,
    )
    assert isinstance(play(engine, "FINISH_DEPLOYMENT"), Accepted)


def test_rearrangement_checks_cohesion_without_freezing_the_original_placement_order() -> None:
    engine = full_opening()
    unit = engine.state.rules.units[1]
    reordered = [{"x_q": x, "y_q": 1500} for x in (1000, 1900, 1300, 1600)]
    assert formation_problem([Circle(f["x_q"], f["y_q"], 125) for f in reordered], False)
    assert isinstance(
        play(engine, "REPOSITION_DEPLOYMENT_UNIT", {"unit_id": unit["id"], "figures": reordered}),
        Accepted,
    )
    assert isinstance(play(engine, "FINISH_DEPLOYMENT"), Accepted)


def test_only_current_batch_is_editable_and_figure_identity_never_changes() -> None:
    engine = full_opening()
    unit = engine.state.rules.units[1]
    refused(
        engine,
        "REPOSITION_DEPLOYMENT_UNIT",
        {"unit_id": unit["id"], "figures": positions(1)},
        "invalid_unit",
    )
    moved = positions(4, 2500)
    command = Command(
        "REPOSITION_DEPLOYMENT_UNIT",
        "seat-1",
        {"unit_id": unit["id"], "figures": moved},
        "drag",
        engine.head.state_version,
    )
    assert isinstance(engine.execute(command), Accepted)
    assert isinstance(engine.execute(command), Duplicate)
    after = engine.state.rules.units[1]
    assert [f["id"] for f in after["figures"]] == [f["id"] for f in unit["figures"]]
    assert [f["radius_q"] for f in after["figures"]] == [125] * 4
    stale = engine.execute(
        Command(
            "RETURN_DEPLOYMENT_UNIT",
            "seat-1",
            {"unit_id": unit["id"]},
            "stale",
            command.expected_state_version,
        )
    )
    assert isinstance(stale, Rejection) and stale.code == "stale_version"
    assert isinstance(play(engine, "FINISH_DEPLOYMENT"), Accepted)
    refused(
        engine,
        "REPOSITION_DEPLOYMENT_UNIT",
        {"unit_id": unit["id"], "figures": moved},
        "not_deploying",
    )
    refused(engine, "RETURN_DEPLOYMENT_UNIT", {"unit_id": unit["id"]}, "unit_locked", "seat-2")
    for kind, size, x in [
        ("warlord-foot", 1, 800),
        ("hearthguards-foot", 8, 2500),
        ("warriors-foot", 8, 5000),
        ("warriors-foot", 8, 7500),
    ]:
        assert isinstance(deploy(engine, kind, size, x, "seat-2"), Accepted)
    assert isinstance(play(engine, "FINISH_DEPLOYMENT", {}, "seat-2"), Accepted)
    refused(engine, "RETURN_DEPLOYMENT_UNIT", {"unit_id": unit["id"]}, "unit_locked")
    refused(
        engine,
        "REPOSITION_DEPLOYMENT_UNIT",
        {"unit_id": unit["id"], "figures": moved},
        "unit_locked",
    )
    refused(engine, "FINISH_DEPLOYMENT", {}, "incomplete_deployment")


def test_returning_a_unit_restores_all_pool_identities_and_never_reuses_unit_ids() -> None:
    engine = declared_engine()
    before = engine.state.rules.pools
    deploy(engine, "hearthguards-horse", 4, 1000)
    original = engine.state.rules.units[0]
    command = Command(
        "RETURN_DEPLOYMENT_UNIT",
        "seat-1",
        {"unit_id": original["id"]},
        "return",
        engine.head.state_version,
    )
    assert isinstance(engine.execute(command), Accepted)
    assert isinstance(engine.execute(command), Duplicate)
    assert engine.state.rules.pools == before and engine.state.rules.units == ()
    deploy(engine, "hearthguards-foot", 4, 1000)
    after = engine.state.rules.units[0]
    assert after["id"] != original["id"]
    assert [f["id"] for f in after["figures"]] == [f["id"] for f in original["figures"]]


def receive_until(ws: Any, event_type: str) -> dict[str, Any]:
    for _ in range(20):
        event = ws.receive_json()
        if event["type"] == event_type:
            return event
        assert event["type"] != "ERROR", event
    raise AssertionError(f"Did not receive {event_type}")


def test_websockets_broadcast_deployment_pause_resume_and_resync(client: TestClient) -> None:
    engine = declared_engine()
    room = create_room(engine.game_id, mode="enforced", engine=engine)
    credentials = {s: room.seat_credentials.issue(s) for s in ("seat-1", "seat-2")}
    url = f"/games/{room.game_id}/ws?protocol_version={PROTOCOL_VERSION}"
    try:
        with client.websocket_connect(url) as player, client.websocket_connect(url) as second:
            initial = receive_until(player, "TABLE_SNAPSHOT")
            assert initial["payload"]["game"] == project(engine.state.rules)
            receive_until(second, "TABLE_SNAPSHOT")
            payload = {"loadout_id": "warlord-horse", "figures": positions(1)}
            second.send_json(
                {
                    "kind": "COMMAND",
                    "type": "DEPLOY_UNIT",
                    "payload": payload,
                    "client_msg_id": "spectator",
                    "expected_state_version": engine.head.state_version,
                }
            )
            assert second.receive_json()["payload"]["code"] == "spectator"
            for ws, seat in ((player, "seat-1"), (second, "seat-2")):
                ws.send_json(
                    {
                        "kind": "COMMAND",
                        "type": "RESUME_SEAT",
                        "payload": {"resume_credential": credentials[seat]},
                    }
                )
                receive_until(ws, "SEAT_RESUMED")
                receive_until(ws, "GAME_PAUSED" if seat == "seat-1" else "GAME_RESUMED")
            receive_until(player, "GAME_RESUMED")
            version = engine.head.state_version
            player.send_json(
                {
                    "kind": "COMMAND",
                    "type": "DEPLOY_UNIT",
                    "payload": payload,
                    "client_msg_id": "ws-unit",
                    "expected_state_version": version,
                }
            )
            event = receive_until(player, "UNIT_PLACED")
            assert receive_until(second, "UNIT_PLACED") == event
            assert player.receive_json()["type"] == "COMMAND_RECEIPT"
            second.send_json(
                {
                    "kind": "COMMAND",
                    "type": "RESYNC",
                    "payload": {"after_position": engine.head.position},
                }
            )
            snapshot = second.receive_json()["payload"]
            assert snapshot["self_seat_id"] == "seat-2"
            assert snapshot["game"] == project(engine.state.rules)
            before = project(engine.state.rules)
            player.close(1000)
            receive_until(second, "GAME_PAUSED")
            with client.websocket_connect(url) as resumed:
                snapshot = receive_until(resumed, "TABLE_SNAPSHOT")["payload"]
                assert snapshot["game"] == before and snapshot["status"] == "paused"
                resumed.send_json(
                    {
                        "kind": "COMMAND",
                        "type": "RESUME_SEAT",
                        "payload": {"resume_credential": credentials["seat-1"]},
                    }
                )
                receive_until(resumed, "GAME_RESUMED")
                receive_until(second, "GAME_RESUMED")
                assert project(engine.state.rules) == before
                resumed.close(1000)
                receive_until(second, "GAME_PAUSED")
    finally:
        ROOMS.pop(room.game_id, None)


def test_deployment_never_places_a_figure_in_another_units_gap() -> None:
    """The space between two figures of a unit at most S apart is impassable, even when deploying."""
    engine = declared_engine(4)
    rows = [{"x_q": x, "y_q": y} for y in (1500, 2200) for x in (1000, 1270, 1540, 1810)]
    assert isinstance(
        play(engine, "DEPLOY_UNIT", {"loadout_id": "hearthguards-foot", "figures": rows}), Accepted
    )
    warlord = {"loadout_id": "warlord-foot", "figures": [{"x_q": 1405, "y_q": 1850}]}
    assert isinstance(play(engine, "DEPLOY_UNIT", warlord), Accepted)
    before = engine.state, engine.head
    result = play(engine, "FINISH_DEPLOYMENT", {})
    assert isinstance(result, Rejection) and "gap" in result.message, result
    assert (engine.state, engine.head) == before
    uid = engine.state.rules.units[-1]["id"]
    clear = {"unit_id": uid, "figures": [{"x_q": 3000, "y_q": 1500}]}
    assert isinstance(play(engine, "REPOSITION_DEPLOYMENT_UNIT", clear), Accepted)
    assert isinstance(play(engine, "FINISH_DEPLOYMENT", {}), Accepted)
