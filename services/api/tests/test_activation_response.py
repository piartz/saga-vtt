"""P08.1: the opponent spends an activated unit's fatigue (rulebook pp.31-32), end to end."""

from __future__ import annotations

from typing import Any

from test_deployment import play
from test_shooting import check_web_fixture
from test_turns import (
    DiceRng,
    activation_turn,
    battle_engine,
    finish_pregame,
    moved,
    placed_on,
    unit,
)

from app.commands.validation import PROTOCOL_SCHEMA, schema_error
from app.engine import Accepted, InMemoryEventStore
from app.rules.saga import GameConfig, project, saga_engine
from app.rules.saga.deployment import BANDS


def test_reduce_accept_and_cancel_replay_and_feed_the_web_fixture() -> None:
    store = InMemoryEventStore()
    engine, rng = battle_engine(store=store)

    def ok(kind: str, payload: Any, seat: str = "seat-1") -> None:
        assert isinstance(play(engine, kind, payload, seat), Accepted), (kind, payload)

    def move(dy: int, response: str | None = None) -> None:
        warlord = unit(engine, "seat-1", "warlord")
        hero_die = placed_on(engine, "seat-1", "activate_hero_or_hearthguards")
        ok("ACTIVATE_UNIT", {"unit_id": warlord["id"], "action": "move", "die_id": hero_die})
        assert (engine.state.rules.pending_response is not None) == (response is not None)
        if response is not None:
            ok("RESPOND_TO_ACTIVATION", {"response": response}, "seat-2")
        if response != "cancel":
            ok("MOVE_UNIT", {"figures": moved(warlord["figures"], dy=dy)})

    finish_pregame(engine, rng)
    activation_turn(engine, rng, (1, 1, 1, 1), ["activate_hero_or_hearthguards"] * 4)
    start, initial_game = engine.head, project(engine.state.rules)
    move(100)
    move(100)  # the second move inflicts a fatigue
    move(BANDS["S"], "reduce")  # one fatigue spent: S at most, then the repeat fatigue
    move(BANDS["M"], "accept")
    assert unit(engine, "seat-1", "warlord")["fatigue"] == 2
    ok("END_TURN", {})
    activation_turn(engine, rng, (2, 2, 2, 2), [])
    ok("END_TURN", {}, "seat-2")
    activation_turn(engine, rng, (1, 1, 1, 1), ["activate_hero_or_hearthguards"] * 4)
    move(0, "cancel")
    warlord = unit(engine, "seat-1", "warlord")
    assert (warlord["fatigue"], warlord["activations_this_turn"]) == (0, 0)

    kinds = [e.event.type for e in engine.store_events(start.position)]
    assert kinds.count("ACTIVATION_RESPONSE_OFFERED") == 3
    for kind in ("ACTIVATION_REDUCED", "ACTIVATION_ACCEPTED", "ACTIVATION_CANCELLED"):
        assert kinds.count(kind) == 1
    for stored in engine.store_events():
        schema = PROTOCOL_SCHEMA["events"][stored.event.type]["payload"]
        assert schema_error(dict(stored.event.payload), schema, stored.event.type) is None
    game = project(engine.state.rules)
    assert schema_error(game, PROTOCOL_SCHEMA["definitions"]["SagaGame"], "game") is None
    rebuilt = saga_engine("turns", GameConfig(points=4), store=store, rng=DiceRng())
    assert project(rebuilt.state.rules) == game
    check_web_fixture(engine, start, initial_game, "response.json")
