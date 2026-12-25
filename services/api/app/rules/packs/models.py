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
    """A registry source and pages. Paged sources need pages; owner content has none."""

    source_id: str = Field(pattern=r"^[A-Z][A-Z0-9-]*$")
    pages: tuple[int, ...]

    @model_validator(mode="after")
    def _sorted(self) -> Citation:
        if self.pages and self.pages[0] < 1 or list(self.pages) != sorted(set(self.pages)):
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
    # Equipment that prevents its unit from closing ranks when charged (Q05).
    forbids_close_ranks: bool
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


Face = Literal["normal", "uncommon", "rare"]
Timing = Literal["orders", "activation", "melee", "shooting", "shooting_reaction"]


class BoardAbility(_Record):
    """A basic battle-board ability: which die faces pay for it, when, and its effect handler.

    ``costs`` lists alternatives; each alternative is the faces of the dice placed together.
    """

    id: str = Field(pattern=r"^[a-z][a-z0-9_]*$")
    name: str = Field(min_length=1)
    timings: tuple[Timing, ...] = Field(min_length=1)
    costs: tuple[tuple[Face, ...], ...] = Field(min_length=1)
    effect: Literal["activate_unit", "combat_dice", "roll_available_dice"]
    troop_classes: tuple[Literal["hero", "hearthguards", "warriors", "levies"], ...]
    dice: int | None = Field(ge=1)
    rare_dice: int | None = Field(ge=1)
    capability: str = Field(pattern=r"^[a-z]+(\.[a-z_]+)+$")

    @model_validator(mode="after")
    def _effect_parameters(self) -> BoardAbility:
        if any(not alternative for alternative in self.costs):
            raise ValueError(f"{self.id}: a cost alternative needs at least one die")
        if (self.effect == "activate_unit") != bool(self.troop_classes):
            raise ValueError(f"{self.id}: exactly activate_unit abilities name troop classes")
        if (self.effect == "activate_unit") != (self.dice is None):
            raise ValueError(f"{self.id}: only dice-granting effects set dice")
        if self.rare_dice is not None and self.effect != "combat_dice":
            raise ValueError(f"{self.id}: only combat_dice sets rare_dice")
        return self

    def payable_with(self, faces: tuple[Face, ...]) -> bool:
        return sorted(faces) in [sorted(alternative) for alternative in self.costs]


class BattleBoard(_Record):
    dice_count: int = Field(ge=1, le=12)
    faces: dict[str, Face]
    abilities: tuple[BoardAbility, ...] = Field(min_length=1)
    sources: tuple[Citation, ...] = Field(min_length=1)

    @model_validator(mode="after")
    def _faces(self) -> BattleBoard:
        if sorted(self.faces) != [str(n) for n in range(1, 7)]:
            raise ValueError("faces must map each d6 result 1..6")
        ids = [a.id for a in self.abilities]
        if len(ids) != len(set(ids)):
            raise ValueError("duplicate board ability ids")
        return self

    def face(self, roll: int) -> Face:
        return self.faces[str(roll)]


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


class BaseSizes(_Record):
    """Round base diameters in mm (MVP: round bases only; CORE-2022 p.8 bounds)."""

    foot_mm: int = Field(ge=20, le=30)
    mounted_mm: int = Field(ge=40, le=50)


class PackManifest(_Record):
    id: str = Field(pattern=r"^[a-z][a-z0-9-]*$")
    version: str = Field(pattern=r"^[1-9][0-9]*$")
    name: str = Field(min_length=1)
    status: Literal["draft", "released"]
    source_id: str
    recruitment: Recruitment
    bases: BaseSizes
    required_capabilities: tuple[str, ...]


class Pack(_Record):
    manifest: PackManifest
    profiles: tuple[Profile, ...]
    equipment: tuple[Equipment, ...]
    loadouts: tuple[Loadout, ...]
    special_rules: tuple[SpecialRule, ...]
    battle_board: BattleBoard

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
