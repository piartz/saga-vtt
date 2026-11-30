"""Strict models for content packs (ADR 0005). Numbers, IDs, canonical names, and citations only."""

from __future__ import annotations

from fractions import Fraction
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

FRACTION = r"^[1-9][0-9]*(/[1-9][0-9]*)?$"
DistanceBand = Literal["VS", "S", "M", "L"]


class _Record(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True, strict=True)


class Citation(_Record):
    source_id: str = Field(pattern=r"^[A-Z][A-Z0-9-]*$")
    pages: tuple[int, ...] = Field(min_length=1)

    @model_validator(mode="after")
    def _sorted(self) -> Citation:
        if self.pages[0] < 1 or list(self.pages) != sorted(set(self.pages)):
            raise ValueError(f"{self.source_id} pages must be positive, unique, and sorted")
        return self


class SagaDiceGeneration(_Record):
    dice: int = Field(ge=0, le=2)
    min_figures: int = Field(ge=1)


class FigureRange(_Record):
    min: int = Field(ge=1)
    max: int = Field(ge=1)

    @model_validator(mode="after")
    def _ordered(self) -> FigureRange:
        if self.min > self.max:
            raise ValueError("unit_figures min cannot exceed max")
        return self


class Profile(_Record):
    """An immutable base profile. Equipment never changes these values; derivation does."""

    id: str = Field(pattern=r"^[a-z][a-z0-9_-]*$")
    name: str = Field(min_length=1)
    troop_class: Literal["hero", "hearthguards", "warriors", "levies"]
    role: Literal["warlord"] | None
    base_armour: int = Field(ge=1, le=6)
    melee_aggression: str = Field(pattern=FRACTION)
    shooting_aggression: str = Field(pattern=FRACTION)
    melee_aggression_without_ranged_weapon: str | None = Field(pattern=FRACTION)
    saga_dice: SagaDiceGeneration
    unit_figures: FigureRange
    figures_per_point: int | None = Field(ge=1)
    special_rule_ids: tuple[str, ...]
    allowed_equipment_ids: tuple[str, ...]
    source: Citation

    def fraction(self, field: Literal["melee", "shooting"]) -> Fraction:
        return Fraction(self.melee_aggression if field == "melee" else self.shooting_aggression)


class Equipment(_Record):
    id: str = Field(pattern=r"^[a-z][a-z0-9_-]*$")
    name: str = Field(min_length=1)
    kind: Literal["mount", "ranged_weapon"]
    melee_armour_modifier: int = Field(ge=-3, le=3)
    shooting_armour_modifier: int = Field(ge=-3, le=3)
    ranged_range: DistanceBand | None
    foot_only: bool
    capability: str = Field(pattern=r"^[a-z]+(\.[a-z_]+)+$")
    source: Citation

    @model_validator(mode="after")
    def _ranged(self) -> Equipment:
        if (self.kind == "ranged_weapon") != (self.ranged_range is not None):
            raise ValueError(f"{self.id}: exactly the ranged weapons need a ranged_range")
        return self


class Loadout(_Record):
    id: str = Field(pattern=r"^[a-z][a-z0-9_-]*$")
    name: str = Field(min_length=1)
    profile_id: str
    equipment_ids: tuple[str, ...]


class SpecialRule(_Record):
    id: str = Field(pattern=r"^[a-z][a-z0-9_]*$")
    name: str = Field(min_length=1)
    parameter: int | None = Field(ge=1)
    capability: str = Field(pattern=r"^[a-z]+(\.[a-z_]+)+$")
    source: Citation


class Recruitment(_Record):
    default_points: int = Field(ge=1)
    min_points: int = Field(ge=1)
    max_points: int = Field(ge=1)
    half_bundle_exchanges: int = Field(ge=0)

    @model_validator(mode="after")
    def _range(self) -> Recruitment:
        if not self.min_points <= self.default_points <= self.max_points:
            raise ValueError("default_points must lie within min_points..max_points")
        return self


class PackManifest(_Record):
    id: str = Field(pattern=r"^[a-z][a-z0-9-]*$")
    version: str = Field(pattern=r"^[1-9][0-9]*$")
    name: str = Field(min_length=1)
    status: Literal["draft", "released"]
    source_id: str
    recruitment: Recruitment
    required_capabilities: tuple[str, ...]


class Pack(_Record):
    manifest: PackManifest
    profiles: tuple[Profile, ...]
    equipment: tuple[Equipment, ...]
    loadouts: tuple[Loadout, ...]
    special_rules: tuple[SpecialRule, ...]

    @model_validator(mode="after")
    def _references(self) -> Pack:
        for kind, records in (
            ("profile", self.profiles),
            ("equipment", self.equipment),
            ("loadout", self.loadouts),
            ("special rule", self.special_rules),
        ):
            ids = [r.id for r in records]
            if len(ids) != len(set(ids)):
                raise ValueError(f"duplicate {kind} ids")
        profiles = {p.id: p for p in self.profiles}
        equipment = {e.id: e for e in self.equipment}
        rules = {r.id for r in self.special_rules}
        for profile in self.profiles:
            for rule_id in profile.special_rule_ids:
                if rule_id not in rules:
                    raise ValueError(f"{profile.id}: unknown special rule {rule_id}")
            for equipment_id in profile.allowed_equipment_ids:
                if equipment_id not in equipment:
                    raise ValueError(f"{profile.id}: unknown equipment {equipment_id}")
            if (profile.role == "warlord") != (profile.figures_per_point is None):
                raise ValueError(f"{profile.id}: only the free Warlord has no figures_per_point")
        for loadout in self.loadouts:
            owner = profiles.get(loadout.profile_id)
            if owner is None:
                raise ValueError(f"{loadout.id}: unknown profile {loadout.profile_id}")
            problem = loadout_problem(owner, [equipment.get(e) for e in loadout.equipment_ids])
            if problem is not None:
                raise ValueError(f"{loadout.id}: {problem}")
        return self


def loadout_problem(profile: Profile, items: list[Equipment | None]) -> str | None:
    """Why a profile cannot carry this equipment, or None if it can."""
    if any(item is None for item in items):
        return "unknown equipment"
    chosen = [item for item in items if item is not None]
    for item in chosen:
        if item.id not in profile.allowed_equipment_ids:
            return f"{profile.name} cannot take {item.name}"
    kinds = [item.kind for item in chosen]
    if len(kinds) != len(set(kinds)):
        return "at most one mount and one ranged weapon"
    if "mount" in kinds and any(item.foot_only for item in chosen):
        return "foot-only equipment cannot be mounted"
    return None
