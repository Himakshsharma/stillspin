"""Let the hub settle what the blades cannot.

Blades look alike, so a fan that is too fast for the camera fits several speeds.
But no fan is perfectly balanced: its hub moves a little, once per turn. That is
slower than the blades by the blade count, so the same camera can still see it.
"""

import numpy as np

from stillspin.speed.aliasing import PossibleSpeed
from stillspin.vibration import VibrationReading

# The peak must stand this far above the noise floor, which is already four times the noise.
CLEARLY_THERE = 1.5
WOBBLES = (1, 2, 3)


def that_fit_the_wobble(
    possible: list[PossibleSpeed], reading: VibrationReading
) -> list[PossibleSpeed]:
    """The speeds whose once-per-turn movement is there. All of them if that is unclear."""
    fps = 1 / float(np.median(np.diff(reading.times_s)))
    # The width of a peak after the Hann window.
    apart_hz = 2 / float(reading.times_s[-1])
    seen = [_strength(reading, _folded(speed.rpm / 60, fps), apart_hz / 2) for speed in possible]
    fitting = [
        speed for speed, strength in zip(possible, seen, strict=True) if strength >= CLEARLY_THERE
    ]
    others = [speed for speed in possible if speed not in fitting]
    if not fitting or not others:
        return possible
    if any(strength >= 1 for strength in seen if strength < CLEARLY_THERE):
        return possible
    # A faster wobble of a speed that seems ruled out could be mistaken for this one.
    for speed in fitting:
        for other in others:
            for times in WOBBLES[1:]:
                gap_hz = _folded(times * other.rpm / 60, fps) - _folded(speed.rpm / 60, fps)
                if abs(gap_hz) < apart_hz:
                    return possible
    return fitting


def _strength(reading: VibrationReading, freq_hz: float, reach_hz: float) -> float:
    near = np.abs(reading.freqs_hz - freq_hz) <= reach_hz
    if not near.any():
        return 0.0
    return float((reading.amplitude_px[near] / reading.floor_px[near]).max())


def _folded(freq_hz: float, fps: float) -> float:
    """Where a frequency appears at this frame rate."""
    return abs(freq_hz - fps * round(freq_hz / fps))
