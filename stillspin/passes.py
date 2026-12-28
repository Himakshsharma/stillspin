"""The blade circle unrolled over time.

One row for each frame, one column for each degree around the fan. A blade that
turns leaves a slanting stripe, and the slope of the stripe is its speed.
"""

from collections.abc import Sequence
from dataclasses import dataclass

import cv2
import numpy as np

from stillspin.speed import FanSignals, SpeedResult
from stillspin.speed.polar_tracking import LEAST_CHANGE_LEVELS

# Enough stripes to see the slope, few enough to tell them apart.
SHOWN_PASSES = 24
# Shown when no speed was found that would say how long this should be.
USUAL_SPAN_S = 2.5
# Rings from the middle of the blades. The tips are blurred and the hub is plain.
RINGS = slice(5, 13)
SMOOTH_ROWS = 360
# Three times the usual change of a place becomes full black or full white.
FULL_CONTRAST = 3.0


@dataclass(frozen=True)
class PassPicture:
    png: bytes
    start_s: float
    end_s: float


def draw_passes(
    signals: FanSignals,
    result: SpeedResult,
    repeats: int,
    course: Sequence[tuple[float, float]],
) -> PassPicture:
    start_s, end_s = _shown_span(signals, result, repeats, course)
    times_s = signals.frame_times_s
    inside = (times_s >= start_s) & (times_s <= end_s)
    light = signals.room_light[inside] / signals.room_light[inside].mean()
    rows = signals.strips[inside][:, RINGS].mean(axis=1) / light[:, None]
    # Without the average, everything that stands still disappears.
    moving = (rows - rows.mean(axis=0)) / (rows.std(axis=0) + LEAST_CHANGE_LEVELS)
    grey = (127.5 * (1 + moving / FULL_CONTRAST)).clip(0, 255).astype(np.uint8)
    if len(grey) < SMOOTH_ROWS:
        size = (grey.shape[1], SMOOTH_ROWS)
        grey = cv2.resize(grey, size, interpolation=cv2.INTER_CUBIC).astype(np.uint8)
    _, png = cv2.imencode(".png", grey)
    return PassPicture(png.tobytes(), float(times_s[inside][0]), float(times_s[inside][-1]))


def _shown_span(
    signals: FanSignals,
    result: SpeedResult,
    repeats: int,
    course: Sequence[tuple[float, float]],
) -> tuple[float, float]:
    first_s, last_s = float(signals.frame_times_s[0]), float(signals.frame_times_s[-1])
    if course and result.rpm is None:
        # A changing speed bends the stripes, and that shows best in the whole clip.
        return first_s, last_s
    start_s, last_s = result.steady_part_s or (first_s, last_s)
    seen_rpm = next((one.rpm for one in result.readings if one.rpm), None)
    span_s = SHOWN_PASSES * 60 / seen_rpm / repeats if seen_rpm else USUAL_SPAN_S
    return start_s, min(last_s, start_s + span_s)
