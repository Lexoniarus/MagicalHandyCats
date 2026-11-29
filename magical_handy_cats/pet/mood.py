"""Need and Moodlet mood composition and timed response, without feedback loops."""

from __future__ import annotations

import math
from dataclasses import dataclass

from .balance import BALANCE
from .friendship_history import NEED_NAMES
from .moodlets import MoodletContributions
from .value_rules import clamp_need_value


@dataclass(frozen=True, slots=True)
class NeedMoodAnchor:
    threshold: float
    deduction: float
    target_limit: float
    decline_points_per_minute: float


@dataclass(frozen=True, slots=True)
class MoodBalance:
    need_weight: float = BALANCE.number("mood", "need_weight")
    recovery_points_per_minute: float = BALANCE.number(
        "mood",
        "recovery_points_per_minute",
    )
    anchors: tuple[NeedMoodAnchor, ...] = tuple(
        NeedMoodAnchor(
            BALANCE.number("mood", f"{name}_need_threshold"),
            BALANCE.number("mood", f"{name}_need_deduction"),
            BALANCE.number("mood", f"{name}_need_target_limit"),
            BALANCE.number("mood", f"{name}_decline_points_per_minute"),
        )
        for name in ("zero", "critical", "low", "healthy")
    )


MOOD_BALANCE = MoodBalance()


@dataclass(frozen=True, slots=True)
class NeedMoodFactors:
    """Only actual needs contribute; relationship and hardware are separate."""

    satiety: float
    energy: float
    fun: float
    social: float
    affection: float
    hygiene: float = BALANCE.number("initial", "hygiene")
    hydration: float = BALANCE.number("initial", "hydration")

    @property
    def needs(self) -> tuple[float, ...]:
        return tuple(
            clamp_need_value(value)
            for value in (
                self.satiety,
                self.energy,
                self.fun,
                self.social,
                self.affection,
                self.hygiene,
                self.hydration,
            )
        )


def need_mood_factors(value: float) -> NeedMoodAnchor:
    """Interpolate shortage impact continuously between the JSON anchors."""
    value = clamp_need_value(value)
    anchors = MOOD_BALANCE.anchors
    if value <= anchors[0].threshold:
        return anchors[0]
    for low, high in zip(anchors, anchors[1:]):
        if value <= high.threshold:
            progress = (value - low.threshold) / (high.threshold - low.threshold)
            return NeedMoodAnchor(
                value,
                low.deduction + progress * (high.deduction - low.deduction),
                low.target_limit + progress * (high.target_limit - low.target_limit),
                low.decline_points_per_minute
                + progress
                * (high.decline_points_per_minute - low.decline_points_per_minute),
            )
    return anchors[-1]


def calculate_need_mood_target(
    factors: NeedMoodFactors, *, hydration_active: bool = True
) -> float:
    """Calculate the need-only target under the strongest deficit limit."""
    needs = factors.needs if hydration_active else factors.needs[:-1]
    impacts = tuple(need_mood_factors(value) for value in needs)
    target = sum(needs) * MOOD_BALANCE.need_weight * (
        len(NEED_NAMES) / len(needs)
    ) - sum(impact.deduction for impact in impacts)
    return max(0.0, min(target, *(impact.target_limit for impact in impacts)))


def calculate_mood_target(
    factors: NeedMoodFactors,
    contributions: MoodletContributions = MoodletContributions(),
    *,
    hydration_active: bool = True,
) -> float:
    """Compose capped emotional effects, retaining the final need-deficit ceiling."""
    target = calculate_need_mood_target(factors, hydration_active=hydration_active)
    if contributions.positive_points == 0 and contributions.negative_points == 0:
        return target
    target += contributions.positive_points + contributions.negative_points
    needs = factors.needs if hydration_active else factors.needs[:-1]
    return max(0, min(100, target, *(need_mood_factors(v).target_limit for v in needs)))


def advance_mood(
    current_mood: float,
    target_mood: float,
    hours: float,
    *,
    lowest_need: float,
) -> float:
    """Approach a constant target at bounded points/minute, without overshoot.

    The need policy subdivides changing needs chronologically. No care action,
    sleep flag or hardware sample causes an independent instant mood change.
    """
    current = clamp_need_value(current_mood)
    target = clamp_need_value(target_mood)
    if not math.isfinite(hours) or hours <= 0:
        return current
    if target >= current:
        return min(
            target,
            current + hours * 60 * MOOD_BALANCE.recovery_points_per_minute,
        )
    rate = need_mood_factors(lowest_need).decline_points_per_minute
    return max(target, current - hours * 60 * rate)
