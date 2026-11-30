"""Randomness the engine injects into rules resolution (ADR 0002).

Production draws from the operating system's cryptographic source. Tests script exact values.
Only the engine draws; the rules ask for draws in their plans and read the recorded facts.
"""

from __future__ import annotations

import secrets
from collections.abc import Iterable
from typing import Protocol


class Rng(Protocol):
    def randbelow(self, n: int) -> int:
        """Return a uniform integer in ``0 .. n - 1``."""
        ...


class SystemRng:
    def randbelow(self, n: int) -> int:
        return secrets.randbelow(n)


class ScriptedRng:
    """Returns the given values in order and counts how many were drawn."""

    def __init__(self, values: Iterable[int]) -> None:
        self._values = list(values)
        self.draws = 0

    def randbelow(self, n: int) -> int:
        if self.draws >= len(self._values):
            raise AssertionError("ScriptedRng ran out of values.")
        value = self._values[self.draws]
        if not 0 <= value < n:
            raise AssertionError(f"Scripted value {value} is outside 0..{n - 1}.")
        self.draws += 1
        return value
