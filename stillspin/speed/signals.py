"""Turn frames into the small signals that the speed methods read.

Each frame becomes a polar strip: one row per radius, one column per angle.
A turning fan slides sideways along the strip.
"""

from collections.abc import Iterable
from dataclasses import dataclass, replace

import cv2
import numpy as np
from numpy.typing import NDArray

from stillspin.problems import ClipProblem
from stillspin.region import Area, Disc, light_area, polar_grid
from stillspin.video import MIN_FRAMES, Frame, Image

ANGLES = 360
RADII = 18
RADIUS_BANDS = 3
# One reading point every 15 degrees. Points closer than this repeat each other.
POINT_SPACING_DEG = 15
# A blade must pass at least this often before "it repeats" means anything.
LEAST_REPEATS = 4

# Directions in the a-b colour plane of CIELAB for common tape colours.
MARKER_COLOURS: dict[str, tuple[float, float]] = {
    "red": (0.77, 0.64),
    "yellow": (-0.10, 0.99),
    "green": (-0.75, 0.66),
    "blue": (0.35, -0.94),
}


@dataclass(frozen=True)
class FanSignals:
    frame_times_s: NDArray[np.float64]
    strips: NDArray[np.uint8]
    """Frames x radii x angles."""
    room_light: NDArray[np.float64]
    """Mean brightness of a still background patch in each frame."""
    marker_mode: bool = False

    @property
    def fps(self) -> float:
        return 1.0 / float(np.median(np.diff(self.frame_times_s)))

    @property
    def duration_s(self) -> float:
        return float(self.frame_times_s[-1] - self.frame_times_s[0])

    @property
    def slowest_hz(self) -> float:
        """Below this a repeat happens too few times in the clip to trust."""
        return LEAST_REPEATS / self.duration_s

    def repeats_per_turn(self, blades: int) -> int:
        return 1 if self.marker_mode else blades

    def part(self, start: float, stop: float) -> "FanSignals":
        """A slice of the clip, given as fractions of its length."""
        count = len(self.frame_times_s)
        chosen = slice(round(start * count), round(stop * count))
        return replace(
            self,
            frame_times_s=self.frame_times_s[chosen],
            strips=self.strips[chosen],
            room_light=self.room_light[chosen],
        )


def collect(frames: Iterable[Frame], disc: Disc, marker_colour: str | None = None) -> FanSignals:
    """Read the clip once and keep only the strips and the background brightness."""
    grid_x, grid_y = polar_grid(disc, RADII, ANGLES)
    lamp_area: Area | None = None
    times_s: list[float] = []
    strips: list[Image] = []
    room_light: list[float] = []
    for frame in frames:
        grey = cv2.cvtColor(frame.image, cv2.COLOR_BGR2GRAY).astype(np.uint8)
        if not times_s:
            lamp_area = light_area(frame.image, disc)
        source = _marker_strength(frame.image, marker_colour) if marker_colour else grey
        strip = cv2.remap(source, grid_x, grid_y, cv2.INTER_LINEAR, borderMode=cv2.BORDER_REPLICATE)
        times_s.append(frame.time_s)
        strips.append(strip.astype(np.uint8))
        room_light.append(_mean_level(grey, lamp_area))
    # A black picture has no light to divide by.
    room_light = [max(level, 1.0) for level in room_light]
    if len(times_s) < MIN_FRAMES:
        raise ClipProblem("clip_too_short", frames=len(times_s), least=MIN_FRAMES)
    return FanSignals(
        np.array(times_s), np.stack(strips), np.array(room_light), marker_colour is not None
    )


def point_signals(
    signals: FanSignals, blades: int
) -> tuple[NDArray[np.float64], NDArray[np.float64], float]:
    """Relative brightness at points around the circle, on an even time grid.

    Returns the points (time x point), the room light on the same grid, and the
    frame rate of the grid. Both signals are divided by their mean level, so a
    value of 0.1 is a 10 percent change and the two can be compared.

    Each point is an arc half as long as the gap between two blades. A sharp
    blade edge holds frequencies above half the frame rate, which would fold
    down to wrong places. Averaging along the arc removes most of them before
    the camera's sampling can fold them. Nothing done later in time could.
    """
    arc = ANGLES // (2 * signals.repeats_per_turn(blades))
    bands = np.array_split(signals.strips, RADIUS_BANDS, axis=1)
    points = np.concatenate(
        [_arc_means(band.mean(axis=1), arc)[:, ::POINT_SPACING_DEG] for band in bands], axis=1
    )
    even_times_s, fps = even_grid(signals.frame_times_s)
    points = resample(signals.frame_times_s, points, even_times_s)
    light = resample(signals.frame_times_s, signals.room_light[:, None], even_times_s)
    # The floor of one grey level only matters for a marker that is hardly ever in view.
    return (
        points / max(float(points.mean()), 1.0) - 1,
        light / max(float(light.mean()), 1.0) - 1,
        fps,
    )


def _arc_means(ring: NDArray[np.float64], arc: int) -> NDArray[np.float64]:
    """Mean of each angle and the `arc - 1` angles after it, around the circle."""
    wrapped = np.concatenate([ring, ring[:, : arc - 1]], axis=1)
    totals = np.cumsum(np.pad(wrapped, ((0, 0), (1, 0))), axis=1)
    means: NDArray[np.float64] = (totals[:, arc:] - totals[:, :-arc]) / arc
    return means


def resample(
    times_s: NDArray[np.float64], values: NDArray[np.float64], wanted_s: NDArray[np.float64]
) -> NDArray[np.float64]:
    """Straight-line interpolation of each column at the wanted times."""
    columns = [np.interp(wanted_s, times_s, column) for column in values.T]
    return np.stack(columns, axis=1)


def even_grid(times_s: NDArray[np.float64]) -> tuple[NDArray[np.float64], float]:
    gap_s = float(np.median(np.diff(times_s)))
    steps = max(1, round((times_s[-1] - times_s[0]) / gap_s))
    even_times_s = np.linspace(times_s[0], times_s[-1], steps + 1)
    return even_times_s, steps / float(times_s[-1] - times_s[0])


def _marker_strength(image: Image, colour: str) -> Image:
    """How strongly each pixel leans towards the tape colour. Grey gives zero."""
    lab = cv2.cvtColor(image, cv2.COLOR_BGR2LAB).astype(np.float32) - 128
    a_part, b_part = MARKER_COLOURS[colour]
    strength = lab[..., 1] * a_part + lab[..., 2] * b_part
    return (2 * strength).clip(0, 255).astype(np.uint8)


def _mean_level(grey: Image, area: Area | None) -> float:
    if area is None:
        return 1.0
    left, top = int(area.x), int(area.y)
    return float(grey[top : top + int(area.height), left : left + int(area.width)].mean())
