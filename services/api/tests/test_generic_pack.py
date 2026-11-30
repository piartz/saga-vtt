"""The generic warband pack: base profiles, derived loadouts, and readiness (P02.1).

Expected values come from rules-roadmap/generic-warband.md (CORE-2022 pp.44-47, Q06).
"""

from __future__ import annotations

import json
import shutil
from fractions import Fraction
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.rules.packs import (
    PACKS_DIR,
    attack_dice,
    derive,
    derive_loadout,
    load_pack,
    read_pack,
    readiness,
    saga_dice,
)
from app.rules.packs.models import Pack

PACK = load_pack("generic", "1")


def profile(profile_id: str):  # type: ignore[no-untyped-def]
    return next(p for p in PACK.profiles if p.id == profile_id)


BASE = {
    # id: (Armour, melee Aggression, shooting Aggression, SAGA dice min figures)
    "warlord": (5, "8", "4", 1),
    "hearthguards": (5, "2", "1", 1),
    "warriors": (4, "1", "1/2", 4),
    "levies": (4, "1/3", "1/2", 6),
}


@pytest.mark.parametrize(("profile_id", "expected"), BASE.items())
def test_base_profiles(profile_id: str, expected: tuple[int, str, str, int]) -> None:
    p = profile(profile_id)
    assert (p.base_armour, p.melee_aggression, p.shooting_aggression, p.saga_dice.min_figures) == (
        expected
    )


DERIVED = {
    # loadout: (melee Aggression, shooting Aggression, melee Armour, shooting Armour, range)
    "warlord-foot": ("8", "4", 5, 5, None),
    "warlord-horse": ("8", "4", 5, 4, None),
    "hearthguards-foot": ("2", "1", 5, 5, None),
    "hearthguards-horse": ("2", "1", 5, 4, None),
    "warriors-foot": ("1", "1/2", 4, 4, None),
    "levies-foot": ("1/2", "1/2", 4, 4, None),
    "levies-bow": ("1/3", "1/2", 3, 3, "L"),
}


@pytest.mark.parametrize(("loadout_id", "expected"), DERIVED.items())
def test_derived_loadouts(loadout_id: str, expected: tuple[str, str, int, int, str | None]) -> None:
    d = derive_loadout(PACK, loadout_id)
    melee, shooting, melee_armour, shooting_armour, ranged = expected
    assert (d.melee_aggression, d.shooting_aggression) == (Fraction(melee), Fraction(shooting))
    assert (d.melee_armour, d.shooting_armour, d.ranged_range) == (
        melee_armour,
        shooting_armour,
        ranged,
    )


def test_derivation_never_changes_the_base_profile_or_applies_twice() -> None:
    before = profile("warlord").model_dump()
    for _ in range(3):
        assert derive_loadout(PACK, "warlord-horse").shooting_armour == 4
    assert profile("warlord").model_dump() == before
    assert derive_loadout(PACK, "warlord-horse").breakdown == (
        "base Armour 5 (Warlord)",
        "shooting Armour -1 (Horses)",
    )


@pytest.mark.parametrize(
    ("profile_id", "equipment", "problem"),
    [
        ("warriors", ("horse",), "Warriors cannot take Horses"),
        ("levies", ("horse",), "Levies cannot take Horses"),
        ("hearthguards", ("bow",), "Hearthguards cannot take Bows"),
        ("levies", ("bow", "bow"), "at most one"),
        ("warlord", ("sword",), "unknown equipment"),
    ],
)
def test_illegal_equipment_is_rejected(
    profile_id: str, equipment: tuple[str, ...], problem: str
) -> None:
    with pytest.raises(ValueError, match=problem):
        derive(PACK, profile(profile_id), equipment)


def test_dice_pools_round_up() -> None:
    bow, foot = derive_loadout(PACK, "levies-bow"), derive_loadout(PACK, "levies-foot")
    assert attack_dice(5, bow.shooting_aggression) == 3
    assert attack_dice(5, bow.melee_aggression) == 2
    assert attack_dice(5, foot.melee_aggression) == 3
    assert attack_dice(1, derive_loadout(PACK, "warlord-foot").melee_aggression) == 8


@pytest.mark.parametrize(
    ("profile_id", "figures", "dice"),
    [
        ("hearthguards", 1, 1),
        ("warriors", 3, 0),
        ("warriors", 4, 1),
        ("levies", 5, 0),
        ("levies", 6, 1),
    ],
)
def test_saga_dice_generation_thresholds(profile_id: str, figures: int, dice: int) -> None:
    assert saga_dice(profile(profile_id), figures) == dice


def test_warlords_inherit_all_six_rules_and_cannot_shoot_without_a_weapon() -> None:
    rules = ("determination", "we_obey", "presence", "bodyguards", "pride", "resilience")
    for loadout_id in ("warlord-foot", "warlord-horse"):
        derived = derive_loadout(PACK, loadout_id)
        assert derived.special_rule_ids == rules
        assert derived.ranged_range is None  # shooting Aggression 4 alone grants no attack
    resilience = next(r for r in PACK.special_rules if r.id == "resilience")
    assert resilience.parameter == 1


def test_the_pack_is_preview_ready_but_not_enforced_ready() -> None:
    state = readiness(PACK)
    assert state["preview_ready"] is True
    assert state["enforced_ready"] is False
    assert "rule.resilience" in state["unenforced_capabilities"]
    assert state["open_content_gates"] == []  # G01 satisfied by the owner's generic board


BOARD_COSTS = {
    # ability: which single faces pay for it (normal 1-3, uncommon 4-5, rare 6)
    "activate_hero_or_hearthguards": {"normal", "uncommon", "rare"},
    "activate_warriors": {"normal", "rare"},
    "activate_levies": {"uncommon", "rare"},
    "combat_bonus": {"normal", "uncommon", "rare"},
    "activation_pool": {"rare"},
}


def test_generic_battle_board() -> None:
    board = PACK.battle_board
    assert board.dice_count == 8
    assert [board.face(n) for n in range(1, 7)] == ["normal"] * 3 + ["uncommon"] * 2 + ["rare"]
    for ability in board.abilities:
        payable = {f for f in ("normal", "uncommon", "rare") if ability.payable_with((f,))}
        assert payable == BOARD_COSTS[ability.id], ability.id
        assert not ability.payable_with(("normal", "normal"))
    by_id = {a.id: a for a in board.abilities}
    assert by_id["activate_hero_or_hearthguards"].troop_classes == ("hero", "hearthguards")
    assert by_id["activate_warriors"].troop_classes == ("warriors",)
    assert by_id["activate_levies"].troop_classes == ("levies",)
    bonus = by_id["combat_bonus"]
    assert (bonus.timings, bonus.dice, bonus.rare_dice) == (
        ("melee", "shooting", "shooting_reaction"),
        1,
        2,
    )
    pool = by_id["activation_pool"]
    assert (pool.timings, pool.effect, pool.dice) == (("orders",), "roll_available_dice", 2)


@pytest.mark.parametrize(
    ("file", "change", "problem"),
    [
        ("profiles.json", lambda d: d[0].update(unknown=1), "Extra inputs"),
        ("profiles.json", lambda d: d[2].update(melee_aggression="0.5"), "pattern"),
        (
            "profiles.json",
            lambda d: d[0]["special_rule_ids"].append("rage"),
            "unknown special rule",
        ),
        (
            "loadouts.json",
            lambda d: d.append({**d[4], "id": "x", "equipment_ids": ["horse"]}),
            "cannot take",
        ),
        ("equipment.json", lambda d: d[1].update(ranged_range=None), "ranged_range"),
        ("special_rules.json", lambda d: d[0]["source"].update(pages=[999]), "no page"),
        (
            "pack.json",
            lambda d: d["required_capabilities"].append("rule.rage"),
            "unknown capability",
        ),
        ("battle_board.json", lambda d: d["faces"].pop("6"), "faces must map"),
        (
            "battle_board.json",
            lambda d: d["abilities"][0].update(troop_classes=[]),
            "troop classes",
        ),
        ("battle_board.json", lambda d: d["sources"][1].update(pages=[]), "need pages"),
    ],
)
def test_invalid_pack_data_is_refused(tmp_path: Path, file: str, change, problem: str) -> None:  # type: ignore[no-untyped-def]
    copy = tmp_path / "generic" / "1"
    shutil.copytree(PACKS_DIR / "generic" / "1", copy)
    data = json.loads((copy / file).read_text())
    change(data)
    (copy / file).write_text(json.dumps(data))

    with pytest.raises(ValueError, match=problem):
        read_pack(copy)


def test_pack_endpoints(client: TestClient) -> None:
    listed = client.get("/rules/packs").json()["packs"]
    assert {"id": "generic", "version": "1", "name": "Generic warband", "status": "draft"} in listed

    body = client.get("/rules/packs/generic/1").json()
    levies = next(x for x in body["loadouts"] if x["id"] == "levies-bow")
    assert (levies["melee_aggression"], levies["shooting_armour"]) == ("1/3", 3)
    assert body["readiness"]["enforced_ready"] is False
    assert client.get("/rules/packs/generic/9").status_code == 404
    assert isinstance(PACK, Pack)
