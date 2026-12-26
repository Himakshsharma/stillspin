"""The freeze check: turn each frame back by the measured angle.

With the right speed the blades stand still. The browser does the turning, so
the control reacts at once. This module picks the frames, and has the same
arithmetic in Python for tests and for the still picture on the job card.
"""

import math
from collections.abc import Iterable, Iterator
from dataclasses import dataclass, field

import cv2
import numpy as np
from numpy.typing import NDArray

from stillspin.region import Disc
from stillspin.video import ClipInfo, Frame, Image

PREVIEW_FRAMES = 90
PREVIEW_SIDE_PX = 340
# Over four seconds an error of 1 RPM turns the blades 24 degrees, which is easy to see.
PREVIEW_SPAN_S = 4.0
# Some wall around the fan gives the eye a fixed reference.
SURROUND = 1.3
JPEG_QUALITY = 72


@dataclass
class PreviewRecorder:
    """Keep a few small pictures while the frames pass by to the speed methods."""

    disc: Disc
    step: int
    times_s: list[float] = field(default_factory=list)
    pictures: list[bytes] = field(default_factory=list)
    preview_disc: Disc | None = None
    size: tuple[int, int] = (0, 0)
    """Width and height of each picture."""

    @classmethod
    def for_clip(cls, disc: Disc, info: ClipInfo, capture_fps: float) -> "PreviewRecorder":
        wanted = min(info.frame_count, round(PREVIEW_SPAN_S * capture_fps))
        return cls(disc, math.ceil(wanted / PREVIEW_FRAMES))

    def watch(self, frames: Iterable[Frame]) -> Iterator[Frame]:
        for index, frame in enumerate(frames):
            if index % self.step == 0 and len(self.pictures) < PREVIEW_FRAMES:
                self._keep(frame)
            yield frame

    def _keep(self, frame: Frame) -> None:
        picture, self.preview_disc = crop_to_fan(frame.image, self.disc)
        self.size = (picture.shape[1], picture.shape[0])
        done, jpeg = cv2.imencode(".jpg", picture, [cv2.IMWRITE_JPEG_QUALITY, JPEG_QUALITY])
        if done:
            self.times_s.append(frame.time_s)
            self.pictures.append(jpeg.tobytes())


def crop_to_fan(image: Image, disc: Disc) -> tuple[Image, Disc]:
    height, width = image.shape[:2]
    reach = disc.radius * SURROUND
    left, right = max(0, int(disc.cx - reach)), min(width, int(disc.cx + reach))
    top, bottom = max(0, int(disc.cy - reach)), min(height, int(disc.cy + reach))
    crop = image[top:bottom, left:right]
    moved = Disc(disc.cx - left, disc.cy - top, disc.radius, disc.squash, disc.tilt_deg)
    scale = min(1.0, PREVIEW_SIDE_PX / max(crop.shape[:2]))
    if scale < 1:
        size = (round(crop.shape[1] * scale), round(crop.shape[0] * scale))
        crop = cv2.resize(crop, size, interpolation=cv2.INTER_AREA).astype(np.uint8)
    return crop, moved.scaled(scale)


def turn_back(image: Image, disc: Disc, angle_deg: float) -> Image:
    """Turn the fan by `-angle_deg` in its own plane and leave the rest alone."""
    turned = cv2.warpAffine(
        image,
        back_matrix(disc, angle_deg),
        (image.shape[1], image.shape[0]),
        flags=cv2.INTER_LINEAR,
        borderMode=cv2.BORDER_REPLICATE,
    )
    rows, columns = np.mgrid[0 : image.shape[0], 0 : image.shape[1]].astype(np.float64)
    inside = disc.contains(columns, rows)
    result = image.copy()
    result[inside] = turned[inside]
    return result


def back_matrix(disc: Disc, angle_deg: float) -> NDArray[np.float64]:
    """Undo the ellipse, turn, and put the ellipse back. Works for a tilted view too."""
    angle = np.radians(-angle_deg)
    turn = np.array([[np.cos(angle), -np.sin(angle)], [np.sin(angle), np.cos(angle)]])
    flat = disc.flatten()
    centre = np.array([disc.cx, disc.cy])
    linear = flat @ turn @ np.linalg.inv(flat)
    return np.column_stack([linear, centre - linear @ centre])


def stacked(frames: Iterable[Frame], disc: Disc, rpm: float, clockwise: bool = True) -> Image:
    """Average of all turned-back frames. Sharp blades mean that the speed is right."""
    deg_per_s = rpm * 6 * (1 if clockwise else -1)
    total: NDArray[np.float64] | None = None
    count = 0
    for frame in frames:
        turned = turn_back(frame.image, disc, deg_per_s * frame.time_s)
        total = turned.astype(np.float64) if total is None else total + turned
        count += 1
    if total is None:
        raise ValueError("no frames to stack")
    return (total / count).round().astype(np.uint8)
