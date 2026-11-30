"""Content packs and derived characteristics (ADR 0005, P02.1).

``load_pack`` reads ``<pack-id>/<version>/`` JSON into strict models and checks its citations
against the provenance registry. ``derive_loadout`` computes a loadout's characteristics from
the unchanged base profile, applying each equipment modifier once and recording why.

``CAPABILITIES`` records what the rules module actually enforces. Readiness is computed from
it: a pack is preview-ready when its definitions validate, and enforced-ready only when every
capability it requires is ``enforced`` and no open content gate blocks it.
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from fractions import Fraction
from functools import lru_cache
from math import ceil
from pathlib import Path
from typing import Any, Literal

from app.rules.packs.models import Pack, Profile, loadout_problem
from app.rules.provenance import load_registry

PACKS_DIR = Path(__file__).parent
CapabilityStatus = Literal["missing", "preview", "enforced"]

CAPABILITIES: dict[str, CapabilityStatus] = {
    "profiles.base": "preview",
    "loadouts.derived": "preview",
    "recruitment.points": "missing",
    "rule.determination": "missing",
    "rule.we_obey": "missing",
    "rule.presence": "missing",
    "rule.bodyguards": "missing",
    "rule.pride": "missing",
    "rule.resilience": "missing",
    "equipment.horse": "missing",
    "equipment.bow": "missing",
    "dice.saga": "missing",
    "board.activation": "missing",
    "board.combat_bonus": "missing",
    "board.activation_pool": "missing",
}
# Registry content gates that block enforced play of every pack while open.
BLOCKING_GATES = ("G01",)


def read_pack(path: Path) -> Pack:
    parts = {
        "manifest": "pack.json",
        "profiles": "profiles.json",
        "equipment": "equipment.json",
        "loadouts": "loadouts.json",
        "special_rules": "special_rules.json",
        "battle_board": "battle_board.json",
    }
    document = (
        "{"
        + ",".join(f"{json.dumps(key)}:{(path / name).read_text()}" for key, name in parts.items())
        + "}"
    )
    pack = Pack.model_validate_json(document)
    _check_citations(pack)
    return pack


def _check_citations(pack: Pack) -> None:
    sources = {s.id: s for s in load_registry().sources}
    citations = [
        *(p.source for p in pack.profiles),
        *(e.source for e in pack.equipment),
        *(r.source for r in pack.special_rules),
        *pack.battle_board.sources,
    ]
    if pack.manifest.source_id not in sources:
        raise ValueError(f"unknown pack source {pack.manifest.source_id}")
    for citation in citations:
        source = sources.get(citation.source_id)
        if source is None:
            raise ValueError(f"unknown source {citation.source_id}")
        if source.page_count is not None:
            if not citation.pages:
                raise ValueError(f"{citation.source_id} citations need pages")
            if citation.pages[-1] > source.page_count:
                raise ValueError(f"{citation.source_id} has no page {citation.pages[-1]}")
        if source.status in ("missing", "unverified"):
            raise ValueError(f"{citation.source_id} is {source.status}")
    for capability in [
        *pack.manifest.required_capabilities,
        *(e.capability for e in pack.equipment),
        *(r.capability for r in pack.special_rules),
        *(a.capability for a in pack.battle_board.abilities),
    ]:
        if capability not in CAPABILITIES:
            raise ValueError(f"unknown capability {capability}")


@lru_cache(maxsize=None)
def load_pack(pack_id: str, version: str) -> Pack:
    path = PACKS_DIR / pack_id / version
    if not (path / "pack.json").is_file():
        raise KeyError(f"Unknown pack {pack_id}/{version}.")
    return read_pack(path)


def available_packs() -> list[tuple[str, str]]:
    return sorted(
        (manifest.parent.parent.name, manifest.parent.name)
        for manifest in PACKS_DIR.glob("*/*/pack.json")
    )


@dataclass(frozen=True)
class DerivedLoadout:
    loadout_id: str
    profile_id: str
    melee_armour: int
    shooting_armour: int
    melee_aggression: Fraction
    shooting_aggression: Fraction
    ranged_range: str | None
    equipment_ids: tuple[str, ...]
    special_rule_ids: tuple[str, ...]
    breakdown: tuple[str, ...]


def derive_loadout(pack: Pack, loadout_id: str) -> DerivedLoadout:
    loadout = next((x for x in pack.loadouts if x.id == loadout_id), None)
    if loadout is None:
        raise KeyError(f"Unknown loadout {loadout_id}.")
    profile = next(p for p in pack.profiles if p.id == loadout.profile_id)
    return derive(pack, profile, loadout.equipment_ids, loadout_id)


def derive(
    pack: Pack, profile: Profile, equipment_ids: tuple[str, ...], loadout_id: str = ""
) -> DerivedLoadout:
    """Characteristics for ``profile`` carrying ``equipment_ids``, before fatigue or abilities."""
    by_id = {e.id: e for e in pack.equipment}
    items = [by_id.get(e) for e in equipment_ids]
    problem = loadout_problem(profile, items)
    if problem is not None:
        raise ValueError(problem)
    chosen = [item for item in items if item is not None]

    melee_armour = shooting_armour = profile.base_armour
    breakdown = [f"base Armour {profile.base_armour} ({profile.name})"]
    for item in chosen:
        if item.melee_armour_modifier:
            melee_armour += item.melee_armour_modifier
            breakdown.append(f"melee Armour {item.melee_armour_modifier:+d} ({item.name})")
        if item.shooting_armour_modifier:
            shooting_armour += item.shooting_armour_modifier
            breakdown.append(f"shooting Armour {item.shooting_armour_modifier:+d} ({item.name})")

    melee = profile.fraction("melee")
    has_ranged = any(item.kind == "ranged_weapon" for item in chosen)
    if profile.melee_aggression_without_ranged_weapon is not None and not has_ranged:
        melee = Fraction(profile.melee_aggression_without_ranged_weapon)
        breakdown.append(f"melee Aggression {melee} without ranged weapons ({profile.name})")
    ranged = next((item.ranged_range for item in chosen if item.ranged_range), None)
    return DerivedLoadout(
        loadout_id=loadout_id,
        profile_id=profile.id,
        melee_armour=melee_armour,
        shooting_armour=shooting_armour,
        melee_aggression=melee,
        shooting_aggression=profile.fraction("shooting"),
        ranged_range=ranged,
        equipment_ids=tuple(item.id for item in chosen),
        special_rule_ids=profile.special_rule_ids,
        breakdown=tuple(breakdown),
    )


def attack_dice(figures: int, aggression: Fraction) -> int:
    """Dice a unit of ``figures`` contributes before bonuses: figures x Aggression, rounded up."""
    if figures < 0:
        raise ValueError("figures cannot be negative")
    return ceil(figures * aggression)


def saga_dice(profile: Profile, surviving_figures: int) -> int:
    generation = profile.saga_dice
    return generation.dice if surviving_figures >= generation.min_figures else 0


def readiness(pack: Pack) -> dict[str, Any]:
    unenforced = [c for c in pack.manifest.required_capabilities if CAPABILITIES[c] != "enforced"]
    open_gates = [
        g.id for g in load_registry().content_gates if g.id in BLOCKING_GATES and g.status == "open"
    ]
    return {
        "preview_ready": True,
        "enforced_ready": not unenforced and not open_gates,
        "unenforced_capabilities": unenforced,
        "open_content_gates": open_gates,
    }


def pack_snapshot(pack: Pack) -> dict[str, Any]:
    """A JSON view of a pack with its derived loadouts, for clients previewing rosters."""

    def fraction(value: Fraction) -> str:
        return str(value)

    loadouts = []
    for loadout in pack.loadouts:
        derived = derive_loadout(pack, loadout.id)
        loadouts.append(
            {
                "id": loadout.id,
                "name": loadout.name,
                "profile_id": derived.profile_id,
                "equipment_ids": list(derived.equipment_ids),
                "melee_armour": derived.melee_armour,
                "shooting_armour": derived.shooting_armour,
                "melee_aggression": fraction(derived.melee_aggression),
                "shooting_aggression": fraction(derived.shooting_aggression),
                "ranged_range": derived.ranged_range,
                "special_rule_ids": list(derived.special_rule_ids),
                "breakdown": list(derived.breakdown),
            }
        )
    return {
        "pack": pack.manifest.model_dump(mode="json"),
        "profiles": [p.model_dump(mode="json") for p in pack.profiles],
        "equipment": [e.model_dump(mode="json") for e in pack.equipment],
        "special_rules": [r.model_dump(mode="json") for r in pack.special_rules],
        "battle_board": pack.battle_board.model_dump(mode="json"),
        "loadouts": loadouts,
        "capabilities": {c: CAPABILITIES[c] for c in pack.manifest.required_capabilities},
        "readiness": readiness(pack),
    }
