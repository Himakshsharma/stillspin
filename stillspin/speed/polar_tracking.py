"""Method 3: how far did the picture of the fan turn between two frames?

In a polar strip a turn is a sideways shift, and phase correlation measures
shifts. Unlike the other two methods this one follows the shape of the blades
and never looks for a repeating frequency.
"""

from dataclasses import dataclass

import numpy as np
from numpy.typing import NDArray

from stillspin.speed.reading import SpeedReading, no_reading
from stillspin.speed.signals import LEAST_REPEATS, FanSignals

METHOD = "polar_tracking"
# Finer angular detail than this is lost to motion blur on nearly every clip.
FINEST_DETAIL = 60
MOST_HARMONICS = 12
SHIFT_STEPS = 720
# Average height of the correlation peak, where 1 is a perfect copy of the last
# frame and random strips score about 0.2.
LEAST_LIKENESS = 0.45
CHUNK_FRAMES = 256


@dataclass(frozen=True)
class Turning:
    """The angle that the fan has turned through at each frame, in degrees."""

    frame_times_s: NDArray[np.float64]
    angle_deg: NDArray[np.float64]
    likeness: float


def measure(signals: FanSignals, blades: int) -> SpeedReading:
    pitch_deg = 360 / signals.repeats_per_turn(blades)
    turning = follow(signals, blades)
    if turning is None or turning.likeness < LEAST_LIKENESS:
        return no_reading(METHOD, "blades_not_followed")
    deg_per_s = float(np.polyfit(turning.frame_times_s, turning.angle_deg, 1)[0])
    if abs(deg_per_s) * signals.duration_s < LEAST_REPEATS * pitch_deg:
        return no_reading(METHOD, "too_few_turns")
    # The picture's y axis points down, so a growing angle is a clockwise turn.
    return SpeedReading(METHOD, abs(deg_per_s) / 6, clockwise=deg_per_s > 0)


def follow(signals: FanSignals, blades: int) -> Turning | None:
    repeats = signals.repeats_per_turn(blades)
    waves = np.arange(repeats, FINEST_DETAIL + 1, repeats)[:MOST_HARMONICS]
    parts = angular_parts(signals, waves)
    change = np.sum(parts[1:] * np.conj(parts[:-1]), axis=1)
    strength = float(np.mean(np.sum(np.abs(parts) ** 2, axis=(1, 2))))
    if strength == 0:
        return None

    gaps_s = np.diff(signals.frame_times_s)
    usual_gap_s = float(np.median(gaps_s))
    usual = np.abs(gaps_s - usual_gap_s) < 0.2 * usual_gap_s
    average = change[usual].mean(axis=0)
    # Detail that moves the same way in every pair of frames is blade. Detail
    # that jumps about is noise, and gets little say.
    trust = np.abs(average) / np.mean(np.abs(change), axis=0).clip(1e-12)
    trust = trust * np.sqrt(np.abs(average) / np.abs(average).max())

    half_pitch_deg = 180 / repeats
    shifts_deg = np.linspace(-half_pitch_deg, half_pitch_deg, SHIFT_STEPS, endpoint=False)
    usual_shift_deg = shifts_deg[int(np.argmax(_likeness(average[None], waves, shifts_deg, trust)))]
    expected_deg = usual_shift_deg * gaps_s / usual_gap_s

    # Turn each pair back by the expected shift, then measure what is left over.
    leftover = change * np.exp(1j * np.radians(np.outer(expected_deg, waves)))
    scores = _likeness(leftover, waves, shifts_deg, trust)
    best = np.argmax(scores, axis=1)
    found_deg = (
        expected_deg + shifts_deg[best] + _between(scores, best) * (shifts_deg[1] - shifts_deg[0])
    )
    angle_deg = np.concatenate([[0.0], np.cumsum(found_deg)])
    # Height at the expected shift: jumping to a random blade does not count as likeness.
    steady = scores[:, SHIFT_STEPS // 2 - 20 : SHIFT_STEPS // 2 + 21].max(axis=1)
    return Turning(signals.frame_times_s, angle_deg, float(np.median(steady)))


def angular_parts(signals: FanSignals, waves: NDArray[np.int64]) -> NDArray[np.complex128]:
    """Fourier parts of each strip around the circle: frames x radii x waves."""
    light = signals.room_light / signals.room_light.mean()
    still = signals.strips.mean(axis=0)
    parts = np.empty((len(signals.strips), signals.strips.shape[1], len(waves)), np.complex128)
    for start in range(0, len(signals.strips), CHUNK_FRAMES):
        chunk = slice(start, start + CHUNK_FRAMES)
        # Subtracting the average strip removes the guard, the wall and the motor.
        moving = signals.strips[chunk] / light[chunk, None, None] - still
        parts[chunk] = np.fft.rfft(moving, axis=2)[:, :, waves]
    return parts


def count_blades(signals: FanSignals, most: int = 12) -> int | None:
    """Guess the blade count from how often the pattern repeats around the circle."""
    waves = np.arange(2, most + 1)
    parts = angular_parts(signals, waves)
    power = np.sum(np.abs(parts) ** 2, axis=(0, 1))
    best = int(np.argmax(power))
    # Three equal blades put nothing at 2, 4 or 5. A clear winner means a clear count.
    others = np.delete(power, [i for i, wave in enumerate(waves) if wave % waves[best] == 0])
    if len(others) and power[best] < 4 * others.max():
        return None
    return int(waves[best])


def _likeness(
    change: NDArray[np.complex128],
    waves: NDArray[np.int64],
    shifts_deg: NDArray[np.float64],
    trust: NDArray[np.float64],
) -> NDArray[np.float64]:
    """Phase correlation: keep the phase of each wave, drop its size."""
    phase = change / np.abs(change).clip(1e-12)
    turns = np.exp(1j * np.radians(np.outer(waves, shifts_deg)))
    scores: NDArray[np.float64] = np.real((phase * trust) @ turns) / trust.sum()
    return scores


def _between(scores: NDArray[np.float64], best: NDArray[np.int64]) -> NDArray[np.float64]:
    pairs = np.arange(len(scores))
    left = scores[pairs, best - 1]
    top = scores[pairs, best]
    right = scores[pairs, (best + 1) % scores.shape[1]]
    bend = left - 2 * top + right
    offset: NDArray[np.float64] = np.where(
        bend < 0, 0.5 * (left - right) / np.minimum(bend, -1e-12), 0.0
    )
    return offset
