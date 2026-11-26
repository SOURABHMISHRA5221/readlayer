"""Intervals and agreement for the finals numbers. Pure: no I/O."""

import math
from collections.abc import Sequence
from dataclasses import dataclass

Z95 = 1.959963984540054  # two-sided 95%


def wilson(k: int, n: int, z: float = Z95) -> tuple[float, float]:
    """Wilson score interval for k successes in n trials; (0, 1) when n is 0."""
    if n < 0 or k < 0 or k > n:
        raise ValueError(f"impossible count {k}/{n}")
    if n == 0:
        return 0.0, 1.0
    p = k / n
    denom = 1 + z * z / n
    centre = (p + z * z / (2 * n)) / denom
    half = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / denom
    return max(0.0, centre - half), min(1.0, centre + half)


def pct(k: int, n: int) -> str:
    """k/n as a whole percent, or one decimal when rounding would show 0% or 100% for a rate that
    isn't exactly 0 or 1 (199/200 is '99.5%', never '100%')."""
    p = 100 * k / n
    if 0 < k < n and round(p) in (0, 100):
        return f"{p:.1f}%"
    return f"{p:.0f}%"


def rate(k: int, n: int) -> str:
    """'24/25 (96%; 95% CI 80–99%)'."""
    if n == 0:
        return "0/0 (–)"
    lo, hi = wilson(k, n)
    return f"{k}/{n} ({pct(k, n)}; 95% CI {100 * lo:.0f}–{100 * hi:.0f}%)"


@dataclass(frozen=True)
class Agreement:
    """A 2x2 table of two yes/no raters over the same items ("yes" = accepted / grounded)."""

    both_yes: int
    ours_only: int
    theirs_only: int
    both_no: int

    @classmethod
    def of(cls, ours: Sequence[bool], theirs: Sequence[bool]) -> "Agreement":
        if len(ours) != len(theirs):
            raise ValueError("both raters must rate the same items")
        pairs = list(zip(ours, theirs, strict=True))
        return cls(
            both_yes=sum(a and b for a, b in pairs),
            ours_only=sum(a and not b for a, b in pairs),
            theirs_only=sum(b and not a for a, b in pairs),
            both_no=sum(not a and not b for a, b in pairs),
        )

    @property
    def n(self) -> int:
        return self.both_yes + self.ours_only + self.theirs_only + self.both_no

    @property
    def agree(self) -> int:
        return self.both_yes + self.both_no

    def kappa(self) -> float | None:
        """Cohen's kappa; None when chance agreement is 1 (a rater that never varies), where
        kappa is undefined and raw agreement is the only honest figure."""
        n = self.n
        if n == 0:
            return None
        po = self.agree / n
        ours_yes = (self.both_yes + self.ours_only) / n
        theirs_yes = (self.both_yes + self.theirs_only) / n
        pe = ours_yes * theirs_yes + (1 - ours_yes) * (1 - theirs_yes)
        if math.isclose(pe, 1.0) or ours_yes in (0.0, 1.0) or theirs_yes in (0.0, 1.0):
            return None
        return (po - pe) / (1 - pe)
