"""Speeds that look the same to a camera."""

from dataclasses import dataclass

# Without a stated top speed, stop listing here. Few fans or mains motors go faster.
HIGHEST_LISTED_RPM = 3600.0
MOST_LISTED = 6
# Two clips of the same machine, taken minutes apart, can differ by a little.
SAME_SPEED_SHARE = 0.03
# Near half the frame rate, forwards and backwards look alike.
TOO_NEAR_LIMIT = 0.94
# What phones offer.
USUAL_FRAME_RATES = (30, 60, 120, 240, 480, 960)


@dataclass(frozen=True)
class PossibleSpeed:
    rpm: float
    clockwise: bool | None


def speed_limit_rpm(fps: float, repeats_per_turn: int) -> float:
    """The fastest speed the clip can measure: half the frame rate, per repeat."""
    return 60 * (fps / 2) / repeats_per_turn


def needed_fps(top_rpm: float, repeats_per_turn: int) -> int:
    """The lowest usual frame rate at which every speed up to `top_rpm` is clear."""
    least = 2 * top_rpm / 60 * repeats_per_turn / TOO_NEAR_LIMIT
    return next((rate for rate in USUAL_FRAME_RATES if rate >= least), USUAL_FRAME_RATES[-1])


def possible_speeds(
    rpm: float, clockwise: bool | None, fps: float, repeats_per_turn: int, top_rpm: float | None
) -> list[PossibleSpeed]:
    """Every speed up to `top_rpm` that would give this same video.

    Between two frames a blade may have moved on by any whole number of blade
    gaps, which adds `fps / repeats` turns per second each time. Counting the
    other way gives the speeds that seem to run backwards.
    """
    step_rpm = 60 * fps / repeats_per_turn
    highest = top_rpm or HIGHEST_LISTED_RPM
    found = []
    for extra_steps in range(int(highest // step_rpm) + 2):
        found.append(PossibleSpeed(rpm + extra_steps * step_rpm, clockwise))
        if extra_steps:
            backwards = None if clockwise is None else not clockwise
            found.append(PossibleSpeed(extra_steps * step_rpm - rpm, backwards))
    found = [speed for speed in found if speed.rpm <= highest or speed.rpm == rpm]
    found.sort(key=lambda speed: speed.rpm)
    # With a top speed the list must be complete, or the true speed could be missing.
    return found if top_rpm else found[:MOST_LISTED]


def in_both(first: list[PossibleSpeed], second: list[PossibleSpeed]) -> list[PossibleSpeed]:
    """Speeds that explain two clips taken at different frame rates."""
    return [speed for speed in first if any(_same(speed, other) for other in second)]


def _same(one: PossibleSpeed, other: PossibleSpeed) -> bool:
    if None not in (one.clockwise, other.clockwise) and one.clockwise != other.clockwise:
        return False
    return abs(one.rpm - other.rpm) <= SAME_SPEED_SHARE * one.rpm


def as_the_real_speed(
    seen_rpm: float, chosen_rpm: float, usual_seen_rpm: float, fps: float, repeats_per_turn: int
) -> float:
    """What one method read, moved to the speed that was chosen from the list.

    A camera at 30 fps shows a 3-blade fan at 391 RPM as 209. If one method read
    210 there, that stands for 390.
    """
    step_rpm = 60 * fps / repeats_per_turn
    forwards = round((chosen_rpm - usual_seen_rpm) / step_rpm) * step_rpm + seen_rpm
    backwards = round((chosen_rpm + usual_seen_rpm) / step_rpm) * step_rpm - seen_rpm
    return min(forwards, backwards, key=lambda rpm: abs(rpm - chosen_rpm))
