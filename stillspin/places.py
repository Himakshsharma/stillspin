"""Good places to follow: the hub of the fan, and something that stands still."""

from collections.abc import Callable, Sequence
from dataclasses import dataclass, replace

import cv2
import numpy as np
from numpy.typing import NDArray

from stillspin.region import HUB_ZONE, Area, Disc
from stillspin.video import Image

# All boxes are twice as wide as high, like the ones on the page.
HUB_SIDE = 0.15
STEP_PX = 4
# Two boxes side by side, because the still area is followed as two halves.
STILL_SIDES = (30, 22)
MARGIN_PX = 16
# Slope of the brightness in the small picture, along the plainest direction.
LEAST_DETAIL = 2.0
# A cap looks alike in every picture. The edge of a hub does not, as blades pass over it.
LEAST_LIKENESS = 0.7


@dataclass(frozen=True)
class Places:
    hub: Area
    still: Area | None
    """None in front of a plain ceiling, which gives nothing to follow."""


def find_places(images: Sequence[Image], disc: Disc) -> Places | None:
    hub = hub_area(images, disc)
    return Places(hub, still_area(images, disc)) if hub else None


def hub_area(images: Sequence[Image], disc: Disc) -> Area | None:
    """A patch in the middle of the fan with detail that the blades do not wipe over."""
    side = max(16, round(HUB_SIDE * disc.radius))
    zone = replace(disc, radius=HUB_ZONE * disc.radius)
    return _best(images, 2 * side, side, lambda area: area.is_inside(zone))


def still_area(images: Sequence[Image], disc: Disc) -> Area | None:
    """The patch away from the fan with the most detail."""
    keep_out = replace(disc, radius=1.1 * disc.radius)
    for side in STILL_SIDES:
        best = _best(images, 2 * side, side, lambda area: not area.touches_disc(keep_out))
        if best is not None:
            return best
    return None


def _best(
    images: Sequence[Image], width: int, height: int, allowed: Callable[[Area], bool]
) -> Area | None:
    grey = np.stack([cv2.cvtColor(image, cv2.COLOR_BGR2GRAY) for image in images]).astype(np.uint8)
    change = grey.astype(np.float32).std(axis=0)
    slope_y, slope_x = np.gradient(cv2.GaussianBlur(grey[0].astype(np.float32), (0, 0), 1))
    rows, columns = change.shape
    best, best_score = None, 0.0
    for top in range(MARGIN_PX, rows - height - MARGIN_PX, STEP_PX):
        for left in range(MARGIN_PX, columns - width - MARGIN_PX, STEP_PX):
            area = Area(left, top, width, height)
            if not allowed(area):
                continue
            inside = (slice(top, top + height), slice(left, left + width))
            detail = _detail(slope_x[inside], slope_y[inside])
            score = detail / (1 + float(change[inside].mean()))
            if detail < LEAST_DETAIL or score <= best_score:
                continue
            if _least_likeness(grey[:, *inside]) >= LEAST_LIKENESS:
                best, best_score = area, score
    return best


def _least_likeness(patches: NDArray[np.uint8]) -> float:
    """Correlation with the first picture, in the picture that is least like it."""
    flat = patches.reshape(len(patches), -1).astype(np.float64)
    flat -= flat.mean(axis=1, keepdims=True)
    sizes = np.linalg.norm(flat, axis=1).clip(1e-9)
    return float((flat @ flat[0] / (sizes * sizes[0])).min())


def _detail(slope_x: NDArray[np.float32], slope_y: NDArray[np.float32]) -> float:
    """The weaker half decides, since each half of the still area is followed alone."""
    half = slope_x.shape[1] // 2
    halves = ((slope_x[:, :half], slope_y[:, :half]), (slope_x[:, half:], slope_y[:, half:]))
    levels = []
    for across, down in halves:
        slopes = np.stack([across.ravel(), down.ravel()])
        levels.append(np.sqrt(max(np.linalg.eigvalsh(slopes @ slopes.T)[0], 0) / across.size))
    return float(min(levels))
