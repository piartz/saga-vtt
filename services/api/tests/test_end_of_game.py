"""MVP M6: Clash end of game, massacre points, and concession (R25)."""

from __future__ import annotations

from dataclasses import replace
from typing import Any

import pytest
from test_deployment import PACK, play, refused
from test_shooting import check_web_fixture
from test_turns import activation_turn, battle_engine, finish_pregame

from app.commands.validation import PROTOCOL_SCHEMA, schema_error
from app.engine import Accepted
from app.rules.saga import project
from app.rules.saga.scoring import massacre_winner, record_loss, score
from app.rules.saga.turns import next_turn


def ledger(*entries: tuple[str, str, int, int]) -> Any:
    out: Any = ()
    for seat, profile, figures, units in entries:
        out = record_loss(out, seat, profile, figures, units)
    return out


def test_massacre_points_round_up_per_class_and_count_destroyed_units() -> None:
    # Five Warriors slain across two units score three points, not five rounded halves.
    split = ledger(("seat-2", "warriors", 3, 0), ("seat-2", "warriors", 2, 1))
    assert score(PACK, split, "seat-1") == {
        "seat_id": "seat-1",
        "points": 4,
        "heroes": 0,
        "hearthguards": 0,
        "warriors": 3,
        "levies": 0,
        "destroyed_units": 1,
    }
    assert score(PACK, split, "seat-2")["points"] == 0  # own losses never score
    losses = ledger(
        ("seat-2", "warlord", 1, 1), ("seat-2", "hearthguards", 3, 0), ("seat-2", "levies", 4, 0)
    )
    s = score(PACK, losses, "seat-1")
    assert (s["heroes"], s["hearthguards"], s["levies"], s["destroyed_units"], s["points"]) == (
        4,
        3,
        2,
        1,
        10,
    )


@pytest.mark.parametrize(
    ("a", "b", "winner"),
    [(7, 0, None), (8, 7, None), (8, 6, "seat-1"), (6, 9, "seat-2"), (0, 0, None)],
)
def test_a_win_needs_eight_points_and_a_lead_of_two(a: int, b: int, winner: str | None) -> None:
    scores: Any = [{"seat_id": "seat-1", "points": a}, {"seat_id": "seat-2", "points": b}]
    assert massacre_winner(scores) == winner


def test_the_game_ends_after_six_turns_each_and_then_refuses_play() -> None:
    engine, rng = battle_engine()
    finish_pregame(engine, rng)
    for number in range(1, 13):
        seat = engine.state.rules.turn_seat_id
        assert engine.state.rules.turn_number == number
        activation_turn(engine, rng, (2, 2, 2, 2), [])
        assert isinstance(play(engine, "END_TURN", {}, seat), Accepted)
    state = engine.state.rules
    assert state.phase == "ended" and state.result is not None
    assert (
        state.result["reason"],
        state.result["winner_seat_id"],
        state.result["turns_played"],
    ) == ("turn_limit", None, 12)
    assert [s["points"] for s in state.result["scores"]] == [0, 0]
    refused(engine, "ROLL_SAGA_DICE", {"reclaim_die_ids": []}, "game_over")
    refused(engine, "CONCEDE", {}, "game_over")
    game = project(state)
    assert schema_error(game, PROTOCOL_SCHEMA["definitions"]["SagaGame"], "game") is None
    for stored in engine.store_events():
        schema = PROTOCOL_SCHEMA["events"][stored.event.type]["payload"]
        assert schema_error(dict(stored.event.payload), schema, stored.event.type) is None


def test_zero_generated_dice_at_turn_start_ends_the_game_but_losing_the_warlord_does_not() -> None:
    engine, rng = battle_engine()
    finish_pregame(engine, rng)
    state = engine.state.rules
    seat2 = [u for u in state.units if u["seat_id"] == "seat-2"]
    # Without its Warlord, seat-2 still generates dice from its other units and plays on.
    no_warlord = replace(
        state,
        units=tuple(
            u for u in state.units if u["profile_id"] != "warlord" or u["seat_id"] == "seat-1"
        ),
    )
    assert [e.type for e in next_turn(PACK, no_warlord, 2, "seat-2")] == ["TURN_STARTED"]
    # Only three Warriors left: units on the table, but no SAGA dice generated. Seat-1 wins.
    tiny = {**seat2[2], "figures": seat2[2]["figures"][:3]}
    beaten = replace(state, units=(*[u for u in state.units if u["seat_id"] == "seat-1"], tiny))
    events = next_turn(PACK, beaten, 2, "seat-2")
    assert [e.type for e in events] == ["PHASE_CHANGED", "GAME_ENDED"]
    result = events[1].payload["result"]
    assert (result["reason"], result["winner_seat_id"], result["turns_played"]) == (
        "no_saga_dice",
        "seat-1",
        1,
    )


def test_either_seat_may_concede_even_out_of_turn() -> None:
    engine, rng = battle_engine()
    start, initial_game = engine.head, project(engine.state.rules)
    finish_pregame(engine, rng)
    assert engine.state.rules.turn_seat_id == "seat-1"
    assert isinstance(play(engine, "CONCEDE", {}, "seat-2"), Accepted)
    check_web_fixture(engine, start, initial_game, "end.json")
    result = engine.state.rules.result
    assert result is not None and (result["reason"], result["winner_seat_id"]) == (
        "concession",
        "seat-1",
    )
    refused(engine, "END_TURN", {}, "game_over")
