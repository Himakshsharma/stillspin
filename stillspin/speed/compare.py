"""Ask all three methods and decide whether the answer can be trusted."""

from dataclasses import dataclass, field
from enum import StrEnum
from itertools import pairwise
from types import ModuleType

import numpy as np

from stillspin.problems import Reason
from stillspin.speed import autocorrelation, brightness_fft, optical_flow, polar_tracking
from stillspin.speed.aliasing import (
    TOO_NEAR_LIMIT,
    PossibleSpeed,
    possible_speeds,
    speed_limit_rpm,
)
from stillspin.speed.reading import SpeedReading
from stillspin.speed.signals import FanSignals

METHODS: tuple[ModuleType, ...] = (brightness_fft, autocorrelation, polar_tracking)

# The methods must land within 2 percent of each other, or 1.5 RPM on slow fans.
AGREEMENT_SHARE = 0.02
AGREEMENT_RPM = 1.5
# Above this the machine changed speed during the clip, or the method was guessing.
LARGEST_UNCERTAINTY_SHARE = 0.05
# Start, middle and end of the clip, each half as long as the whole.
CLIP_PARTS = ((0.0, 0.5), (0.25, 0.75), (0.5, 1.0))


class Verdict(StrEnum):
    AGREED = "agreed"
    SEVERAL_POSSIBLE = "several_possible"
    NOT_SURE = "not_sure"


@dataclass(frozen=True)
class SpeedResult:
    verdict: Verdict
    readings: list[SpeedReading]
    fps: float
    limit_rpm: float
    rpm: float | None = None
    uncertainty_rpm: float | None = None
    clockwise: bool | None = None
    possible: list[PossibleSpeed] = field(default_factory=list)
    reasons: list[Reason] = field(default_factory=list)
    blades_seen: int | None = None
    guess_rpm: float | None = None
    """The best that can be said when the checks fail. Never counted as an answer."""
    wobble_hz: float | None = None
    """How often the hub moves, if that ruled out speeds that the blades allow."""
    compared: SpeedReading | None = None
    """Optical flow, shown beside the others. It has no say in the verdict."""


def measure_speed(
    signals: FanSignals, blades: int, top_rpm: float | None, turns_clockwise: bool | None = None
) -> SpeedResult:
    """Measure the speed. `top_rpm` is the fastest this machine could plausibly turn.

    A clip alone can never rule out a faster speed that looks the same. Only
    knowledge about the machine can, so without `top_rpm` the result lists every
    possibility instead of choosing one. The direction, if the user saw it,
    removes about half of them: a speed that is too fast often seems to run backwards.
    """
    repeats = signals.repeats_per_turn(blades)
    limit_rpm = speed_limit_rpm(signals.fps, repeats)
    readings = [method.measure(signals, blades) for method in METHODS]
    compared = optical_flow.measure(signals, blades)
    blades_seen = None if signals.marker_mode else polar_tracking.count_blades(signals)

    def not_sure(*reasons: Reason, guess_rpm: float | None = None) -> SpeedResult:
        return SpeedResult(
            Verdict.NOT_SURE,
            readings,
            signals.fps,
            limit_rpm,
            reasons=list(reasons),
            guess_rpm=guess_rpm,
            blades_seen=blades_seen,
            compared=compared,
        )

    failed = [reading.reason for reading in readings if reading.reason is not None]
    # One method alone is not enough to say that anything turns.
    if len(failed) > 1:
        return not_sure(Reason("no_movement", {"step_rpm": 2 * limit_rpm}))
    # A wrong blade count upsets everything after it, so mention it first. A fan that
    # hardly turned has not shown its blades well enough to count them.
    too_slow = any(reason.key == "too_few_turns" for reason in failed)
    if blades_seen is not None and blades_seen != blades and not too_slow:
        return not_sure(Reason("blade_count", {"entered": blades, "seen": blades_seen}))
    if failed:
        return not_sure(*failed, guess_rpm=_closest_pair(readings))

    speeds = np.array([reading.rpm for reading in readings], dtype=np.float64)
    rpm = float(np.median(speeds))
    if rpm > TOO_NEAR_LIMIT * limit_rpm:
        return not_sure(Reason("too_near_limit", {"limit_rpm": limit_rpm}), guess_rpm=rpm)
    spread = float(np.ptp(speeds))
    if spread > max(AGREEMENT_SHARE * rpm, AGREEMENT_RPM):
        guess_rpm = _closest_pair(readings)
        return not_sure(Reason("methods_disagree", {"spread_rpm": spread}), guess_rpm=guess_rpm)

    uncertainty_rpm = max(spread / 2, _change_between_parts(signals, blades, rpm))
    if uncertainty_rpm > max(LARGEST_UNCERTAINTY_SHARE * rpm, AGREEMENT_RPM):
        return not_sure(Reason("speed_changed", {"change_rpm": uncertainty_rpm}), guess_rpm=rpm)

    clockwise = readings[-1].clockwise
    possible = possible_speeds(rpm, clockwise, signals.fps, repeats, top_rpm)
    if turns_clockwise is not None:
        possible = [speed for speed in possible if speed.clockwise == turns_clockwise]
        if not possible:
            return not_sure(Reason("direction_does_not_fit"))
        rpm, clockwise = possible[0].rpm, possible[0].clockwise
    return SpeedResult(
        Verdict.AGREED if len(possible) == 1 else Verdict.SEVERAL_POSSIBLE,
        readings,
        signals.fps,
        limit_rpm,
        rpm,
        uncertainty_rpm,
        clockwise,
        possible,
        blades_seen=blades_seen,
        compared=compared,
    )


def _closest_pair(readings: list[SpeedReading]) -> float | None:
    """The speed that two methods share, if any two are close enough."""
    speeds = sorted(reading.rpm for reading in readings if reading.rpm is not None)
    pairs = [(high - low, (high + low) / 2) for low, high in pairwise(speeds)]
    if not pairs:
        return None
    gap, middle = min(pairs)
    return middle if gap <= max(AGREEMENT_SHARE * middle, AGREEMENT_RPM) else None


def _change_between_parts(signals: FanSignals, blades: int, rpm: float) -> float:
    """Largest gap between the whole-clip speed and the speed of any part of it.

    For each part the methods vote by median, so one method slipping to a
    harmonic on a short piece does not count as a change of speed.
    """
    largest = 0.0
    for start, stop in CLIP_PARTS:
        part = signals.part(start, stop)
        speeds = [
            reading.rpm
            for reading in (method.measure(part, blades) for method in METHODS)
            if reading.rpm is not None
        ]
        if speeds:
            largest = max(largest, abs(float(np.median(speeds)) - rpm))
    return largest
