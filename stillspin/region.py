"""Where the fan is, and the still areas around it."""

from collections.abc import Sequence
from dataclasses import dataclass, replace

import cv2
import numpy as np
from numpy.typing import NDArray

from stillspin.video import Image

# The hub barely changes as it turns, and the blade tips are often cut off by the guard.
INNER_RADIUS = 0.35
OUTER_RADIUS = 0.92
# The cap under a ceiling fan hangs nearer to the camera than the blades, so from the
# side it is seen away from the middle of the circle.
HUB_ZONE = 0.55
# Moving pixels are those above this share of the strongest movement in the frame.
MOVEMENT_SHARE = 0.35
# A fan smaller than this share of the frame gives blades only a few pixels wide.
SMALLEST_FAN_SHARE = 0.01
# Brightness changes below this many grey levels are camera noise, not blades.
LEAST_MOVEMENT_LEVELS = 4.0
# An ellipse rounder than this is within the error of the fit, so call it a circle.
ROUND_ENOUGH = 0.93


@dataclass(frozen=True)
class Disc:
    """The circle swept by the blades. Seen from the side it becomes an ellipse.

    `squash` is the short axis divided by the long axis, and `tilt_deg` is the
    direction of the long axis.
    """

    cx: float
    cy: float
    radius: float
    squash: float = 1.0
    tilt_deg: float = 0.0

    def scaled(self, factor: float) -> "Disc":
        return replace(self, cx=self.cx * factor, cy=self.cy * factor, radius=self.radius * factor)

    def flatten(self) -> NDArray[np.float64]:
        """2x2 matrix from a circle facing the camera to the ellipse in the picture."""
        tilt = np.radians(self.tilt_deg)
        turn = np.array([[np.cos(tilt), -np.sin(tilt)], [np.sin(tilt), np.cos(tilt)]])
        flat: NDArray[np.float64] = turn @ np.diag([1.0, self.squash]) @ turn.T
        return flat

    def contains(self, x: NDArray[np.float64], y: NDArray[np.float64]) -> NDArray[np.bool_]:
        back = np.linalg.inv(self.flatten())
        dx, dy = x - self.cx, y - self.cy
        u = back[0, 0] * dx + back[0, 1] * dy
        v = back[1, 0] * dx + back[1, 1] * dy
        inside: NDArray[np.bool_] = u**2 + v**2 <= self.radius**2
        return inside


@dataclass(frozen=True)
class Area:
    """A rectangle, in pixels, given by its top left corner."""

    x: float
    y: float
    width: float
    height: float

    def scaled(self, factor: float) -> "Area":
        return Area(self.x * factor, self.y * factor, self.width * factor, self.height * factor)

    def fits(self, image_width: float, image_height: float) -> bool:
        return (
            self.x >= 0
            and self.y >= 0
            and self.x + self.width <= image_width
            and self.y + self.height <= image_height
        )

    def touches_disc(self, disc: Disc) -> bool:
        xs, ys = np.meshgrid(
            np.linspace(self.x, self.x + self.width, 9),
            np.linspace(self.y, self.y + self.height, 9),
        )
        return bool(disc.contains(xs, ys).any())

    def is_inside(self, disc: Disc) -> bool:
        xs = np.array([self.x, self.x + self.width, self.x, self.x + self.width])
        ys = np.array([self.y, self.y, self.y + self.height, self.y + self.height])
        return bool(disc.contains(xs, ys).all())

    def overlaps(self, other: "Area") -> bool:
        return (
            self.x < other.x + other.width
            and other.x < self.x + self.width
            and self.y < other.y + other.height
            and other.y < self.y + self.height
        )


def suggest_disc(images: Sequence[Image]) -> Disc | None:
    """Find the round patch where brightness keeps changing. None if there is none."""
    grey = np.stack([cv2.cvtColor(image, cv2.COLOR_BGR2GRAY) for image in images])
    # Dividing by the frame's own brightness stops lamp flicker looking like movement.
    levels = np.median(grey, axis=(1, 2)).clip(1)
    steady = grey.astype(np.float32) * (levels.mean() / levels)[:, None, None].astype(np.float32)
    movement = cv2.GaussianBlur(steady.std(axis=0), (0, 0), 2)
    strongest = float(np.percentile(movement, 98))
    if strongest < LEAST_MOVEMENT_LEVELS:
        return None

    moving = (movement > MOVEMENT_SHARE * strongest).astype(np.uint8)
    # Camera shake makes thin moving outlines. Opening removes them, closing fills the hub.
    side = max(5, round(min(moving.shape) * 0.03)) | 1
    brush = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (side, side))
    moving = cv2.morphologyEx(moving, cv2.MORPH_OPEN, brush)
    moving = cv2.morphologyEx(moving, cv2.MORPH_CLOSE, brush)

    outlines, _ = cv2.findContours(moving, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_NONE)
    if not outlines:
        return None
    hull = cv2.convexHull(max(outlines, key=cv2.contourArea))
    if len(hull) < 5 or cv2.contourArea(hull) < SMALLEST_FAN_SHARE * moving.size:
        return None
    (cx, cy), (axis_a, axis_b), angle_deg = cv2.fitEllipse(hull)
    long_axis, short_axis = max(axis_a, axis_b), min(axis_a, axis_b)
    tilt_deg = angle_deg if axis_a >= axis_b else angle_deg + 90
    squash = short_axis / long_axis
    if squash > ROUND_ENOUGH:
        return Disc(cx, cy, (long_axis + short_axis) / 4)
    return Disc(cx, cy, long_axis / 2, squash, tilt_deg % 180)


def polar_grid(
    disc: Disc, radii: int, angles: int
) -> tuple[NDArray[np.float32], NDArray[np.float32]]:
    """Picture positions to read so that each row is a radius and each column an angle."""
    r = np.linspace(INNER_RADIUS, OUTER_RADIUS, radii)[:, None] * disc.radius
    theta = np.arange(angles)[None, :] * (2 * np.pi / angles)
    flat = disc.flatten()
    u, v = r * np.cos(theta), r * np.sin(theta)
    x = disc.cx + flat[0, 0] * u + flat[0, 1] * v
    y = disc.cy + flat[1, 0] * u + flat[1, 1] * v
    return x.astype(np.float32), y.astype(np.float32)


def light_area(image: Image, disc: Disc) -> Area | None:
    """A patch outside the fan that shows the room light, for the flicker check.

    The brightest patch that is not blown out carries the flicker most clearly.
    """
    grey = cv2.cvtColor(image, cv2.COLOR_BGR2GRAY)
    height, width = grey.shape
    side = max(12, min(height, width) // 10)
    keep_out = replace(disc, radius=disc.radius * 1.15)
    best: tuple[float, Area] | None = None
    for top in range(0, height - side + 1, side):
        for left in range(0, width - side + 1, side):
            area = Area(left, top, side, side)
            level = float(grey[top : top + side, left : left + side].mean())
            if level > 245 or area.touches_disc(keep_out):
                continue
            if best is None or level > best[0]:
                best = (level, area)
    return best[1] if best else None
