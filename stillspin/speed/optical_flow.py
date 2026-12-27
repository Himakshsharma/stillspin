"""For comparison only: dense optical flow (Farneback) on the polar strips.

Optical flow asks where each patch of the picture went. It is the usual first
idea for this problem, so it is measured next to the other methods. It does not
take part in the decision: it reads a few percent low, and it loses the blades
when they turn more than about 40 degrees between two frames.
"""

import cv2
import numpy as np
from numpy.typing import NDArray

from stillspin.speed.reading import SpeedReading, no_reading
from stillspin.speed.signals import LEAST_REPEATS, FanSignals

METHOD = "optical_flow"
# One picture column for each 5 degrees. At full detail the flow sees nothing move
# further than about 5 degrees, and a fan easily turns 20 between two frames.
DEG_PER_COLUMN = 5
# Copy a part of the other end, so that a blade can cross the seam at 0 degrees.
SEAM_COLUMNS = 120 // DEG_PER_COLUMN
WINDOW_COLUMNS = 15
# The edges of the blades carry the information. Flat areas have no visible motion.
EDGE_PERCENTILE = 80
# Below this the strip holds camera noise and nothing else.
LEAST_EDGE_LEVELS = 1.5


def measure(signals: FanSignals, blades: int) -> SpeedReading:
    light = signals.room_light / signals.room_light.mean()
    still = signals.strips.mean(axis=0)
    turned_deg = [0.0]
    before = _prepare(signals.strips[0] / light[0] - still)
    for strip, level in zip(signals.strips[1:], light[1:], strict=True):
        now = _prepare(strip / level - still)
        shift_deg = _shift_deg(before, now)
        if shift_deg is None:
            return no_reading(METHOD, "no_clear_repeat")
        turned_deg.append(turned_deg[-1] + shift_deg)
        before = now

    deg_per_s = float(np.polyfit(signals.frame_times_s, turned_deg, 1)[0])
    pitch_deg = 360 / signals.repeats_per_turn(blades)
    if abs(deg_per_s) * signals.duration_s < LEAST_REPEATS * pitch_deg:
        return no_reading(METHOD, "too_few_turns")
    return SpeedReading(METHOD, abs(deg_per_s) / 6, clockwise=deg_per_s > 0)


def _prepare(moving: NDArray[np.float64]) -> NDArray[np.uint8]:
    centred = (moving + 128).clip(0, 255).astype(np.uint8)
    size = (centred.shape[1] // DEG_PER_COLUMN, centred.shape[0])
    small = cv2.resize(centred, size, interpolation=cv2.INTER_AREA).astype(np.uint8)
    return np.concatenate([small[:, -SEAM_COLUMNS:], small, small[:, :SEAM_COLUMNS]], axis=1)


def _shift_deg(before: NDArray[np.uint8], now: NDArray[np.uint8]) -> float | None:
    """The usual sideways flow at the blade edges, in degrees."""
    inside = slice(SEAM_COLUMNS, -SEAM_COLUMNS)
    edges = np.abs(cv2.Sobel(before, cv2.CV_32F, 1, 0, ksize=3))[:, inside] / 8
    limit = float(np.percentile(edges, EDGE_PERCENTILE))
    if limit < LEAST_EDGE_LEVELS:
        return None
    start = np.zeros((*before.shape, 2), np.float32)
    flow = cv2.calcOpticalFlowFarneback(before, now, start, 0.5, 1, WINDOW_COLUMNS, 3, 5, 1.1, 0)
    return float(np.median(flow[:, inside, 0][edges >= limit])) * DEG_PER_COLUMN
