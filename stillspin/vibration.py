"""How much the machine body shakes, with the camera's own movement taken out."""

from collections.abc import Iterable
from dataclasses import dataclass, replace

import cv2
import numpy as np
from numpy.typing import NDArray
from scipy import ndimage
from scipy import signal as dsp

from stillspin.problems import ClipProblem
from stillspin.region import HUB_ZONE, Area, Disc
from stillspin.speed.signals import even_grid, resample
from stillspin.video import MIN_FRAMES, Frame, Image

# Smaller patches hold too little texture to place within a tenth of a pixel.
SMALLEST_AREA_PX = 16
# How far a patch may jump between two frames.
SEARCH_PX = 16
# Room around the patch so that blurring and sub-pixel reads never touch an edge.
BORDER_PX = 4
# Below this similarity the tracker is looking at something else.
LEAST_SIMILARITY = 0.6
# Average brightness slope, in grey levels per pixel, along the plainest direction.
LEAST_TEXTURE = 1.0
# Past this share of the picture width, perspective makes near and far parts of
# the scene move by different amounts and the subtraction stops being fair. A slow
# drift within this is harmless, because slow movement is left out of the spectrum.
MOST_CAMERA_MOVEMENT = 0.1
# Random error rarely passes four times its own median: about 1 time in 65,000
# for each frequency.
CLEAR_OF_FLOOR = 4.0
# Compression leaves faint copies of a real movement at its multiples. They stay
# below this size, and nothing smaller is worth reporting from a phone video.
LEAST_FLOOR_PX = 0.02
MULTIPLES = (1, 2, 3)
ZERO_PADDING = 4
FLOOR_WINDOW_HZ = 4.0


@dataclass(frozen=True)
class MovementLine:
    """Movement at one multiple of the rotation frequency, zero to peak."""

    multiple: int
    freq_hz: float
    amplitude_px: float
    floor_px: float

    @property
    def measurable(self) -> bool:
        return self.amplitude_px > self.floor_px


@dataclass(frozen=True)
class VibrationReading:
    times_s: NDArray[np.float64]
    shift_px: NDArray[np.float64]
    """Sideways and vertical movement of the body against the background."""
    freqs_hz: NDArray[np.float64]
    amplitude_px: NDArray[np.float64]
    floor_px: NDArray[np.float64]
    """Smallest movement that counts as real, at each frequency."""
    lines: list[MovementLine]
    camera_range_px: float
    has_background: bool = True
    """Without one, slow movement may be the hand. Only the lines can be trusted."""

    @property
    def strongest(self) -> tuple[float, float]:
        """Frequency and size of the tallest peak that clears the floor by the most."""
        best = int(np.argmax(self.amplitude_px / self.floor_px))
        return float(self.freqs_hz[best]), float(self.amplitude_px[best])

    @property
    def anything_measurable(self) -> bool:
        return bool(np.any(self.amplitude_px > self.floor_px))


class PatchTracker:
    """Follow one textured patch to a small fraction of a pixel.

    A template search finds the nearest whole pixel. A few Lucas-Kanade steps
    then slide the patch until the brightness difference is as small as possible.
    """

    def __init__(self, image: Image, area: Area, name: str) -> None:
        self.name = name
        self.left, self.top = round(area.x), round(area.y)
        self.width, self.height = round(area.width), round(area.height)
        patch = _soften(image)[
            self.top : self.top + self.height, self.left : self.left + self.width
        ]
        self.patch = patch
        slope_y, slope_x = np.gradient(patch)
        self.slopes = np.stack([slope_x.ravel(), slope_y.ravel()])
        spread = self.slopes @ self.slopes.T
        if np.sqrt(np.linalg.eigvalsh(spread)[0] / patch.size) < LEAST_TEXTURE:
            raise ClipProblem(f"{name}_too_plain")
        self.solve = np.linalg.inv(spread) @ self.slopes
        self.shift: NDArray[np.float64] = np.zeros(2)

    def locate(self, image: Image) -> NDArray[np.float64]:
        near_x, near_y = np.round(self.shift).astype(int)
        reach = SEARCH_PX + BORDER_PX
        left, top = self.left + near_x - reach, self.top + near_y - reach
        right, bottom = left + self.width + 2 * reach, top + self.height + 2 * reach
        if left < 0 or top < 0 or right > image.shape[1] or bottom > image.shape[0]:
            raise ClipProblem(f"{self.name}_near_edge")
        around = _soften(image[top:bottom, left:right])

        likeness = cv2.matchTemplate(around, self.patch, cv2.TM_CCOEFF_NORMED)
        _, best, _, (column, row) = cv2.minMaxLoc(likeness)
        if best < LEAST_SIMILARITY:
            raise ClipProblem(f"{self.name}_lost")

        place = np.array([column, row], dtype=np.float64)
        middle = np.array([(self.width - 1) / 2, (self.height - 1) / 2])
        for _ in range(4):
            centre = (float(place[0] + middle[0]), float(place[1] + middle[1]))
            seen = cv2.getRectSubPix(around, (self.width, self.height), centre)
            # Match brightness and contrast first, or lamp flicker looks like movement.
            gain = self.patch.std() / max(float(seen.std()), 1e-6)
            difference = self.patch - ((seen - seen.mean()) * gain + self.patch.mean())
            place += self.solve @ difference.ravel()
        self.shift = place - reach + (near_x, near_y)
        return self.shift.copy()


def measure_vibration(
    frames: Iterable[Frame], body: Area, still: Area | None, disc: Disc, rpm: float | None
) -> VibrationReading:
    """Track the body and the background through full-size grey frames.

    The still area is tracked as two halves. Their average is the camera shake.
    Their difference should be zero, so what remains is the tracking error, and
    that sets the noise floor.

    Most ceilings are too plain to follow. Then there is no still area, and the
    movement of the hand stays in. A hand does not move exactly once per turn of the
    fan, so a line at that frequency that stands clear of its neighbours still
    belongs to the fan.
    """
    _check_areas(body, still, disc)
    areas = [("body", body)]
    if still is not None:
        half = still.width / 2
        areas += [("still", replace(still, x=still.x + side * half, width=half)) for side in (0, 1)]

    times_s: list[float] = []
    shifts: list[NDArray[np.float64]] = []
    trackers: list[PatchTracker] = []
    picture_width = 0
    for frame in frames:
        if not trackers:
            picture_width = frame.image.shape[1]
            trackers = [PatchTracker(frame.image, area, name) for name, area in areas]
        times_s.append(frame.time_s)
        shifts.append(np.stack([tracker.locate(frame.image) for tracker in trackers]))
    if len(times_s) < MIN_FRAMES:
        raise ClipProblem("clip_too_short", frames=len(times_s), least=MIN_FRAMES)

    tracks = np.stack(shifts)
    if still is None:
        nothing = np.zeros_like(tracks)
        tracks = np.concatenate([tracks, nothing, nothing], axis=1)
    camera = tracks[:, 1:].mean(axis=1)
    camera_range_px = float(np.ptp(camera, axis=0).max())
    if camera_range_px > MOST_CAMERA_MOVEMENT * picture_width:
        raise ClipProblem("camera_moved", moved_px=camera_range_px)

    frame_times_s = np.array(times_s)
    even_times_s, fps = even_grid(frame_times_s)
    shift_px = resample(frame_times_s, tracks[:, 0] - camera, even_times_s)
    error_px = resample(frame_times_s, tracks[:, 1] - tracks[:, 2], even_times_s)
    shift_px = dsp.detrend(shift_px, axis=0)

    freqs_hz, amplitude_px = movement_spectrum(shift_px, fps)
    _, error_amplitude_px = movement_spectrum(error_px, fps)
    floor_px = _noise_floor(error_amplitude_px, amplitude_px, freqs_hz)
    # The first few steps hold slow drift of the hand or the focus, not vibration.
    kept = freqs_hz > 2 / even_times_s[-1]
    freqs_hz, amplitude_px, floor_px = freqs_hz[kept], amplitude_px[kept], floor_px[kept]
    lines = [] if rpm is None else _lines(rpm / 60, freqs_hz, amplitude_px, floor_px, fps)
    return VibrationReading(
        even_times_s,
        shift_px,
        freqs_hz,
        amplitude_px,
        floor_px,
        lines,
        camera_range_px,
        has_background=still is not None,
    )


def movement_spectrum(
    shift_px: NDArray[np.float64], fps: float
) -> tuple[NDArray[np.float64], NDArray[np.float64]]:
    """Zero-to-peak movement at each frequency, x and y combined."""
    window = dsp.windows.hann(len(shift_px), sym=False)
    size = ZERO_PADDING * len(shift_px)
    parts = np.fft.rfft(dsp.detrend(shift_px, axis=0) * window[:, None], size, axis=0)
    # Dividing by the window's sum makes a 1 px sine wave read as 1 px.
    amplitude = 2 * np.abs(parts) / window.sum()
    return np.fft.rfftfreq(size, 1 / fps), np.hypot(amplitude[:, 0], amplitude[:, 1])


def _noise_floor(
    error_px: NDArray[np.float64], body_px: NDArray[np.float64], freqs_hz: NDArray[np.float64]
) -> NDArray[np.float64]:
    """Four times the usual level nearby, on the still area or on the body.

    The body counts too, because its patch may hold less texture than the wall
    and so be tracked less well. The floor also stays above the error found at
    that very frequency, in case the lamp or the camera has a tone of its own.
    """
    steps = max(3, round(FLOOR_WINDOW_HZ / float(freqs_hz[1]))) | 1
    usual = np.maximum(
        ndimage.median_filter(error_px, size=steps, mode="nearest"),
        ndimage.median_filter(body_px, size=steps, mode="nearest"),
    )
    floor: NDArray[np.float64] = np.maximum(CLEAR_OF_FLOOR * usual, 1.5 * error_px)
    return floor.clip(LEAST_FLOOR_PX)


def _lines(
    rotation_hz: float,
    freqs_hz: NDArray[np.float64],
    amplitude_px: NDArray[np.float64],
    floor_px: NDArray[np.float64],
    fps: float,
) -> list[MovementLine]:
    # One and a half natural steps of the clip on each side covers the error in the speed.
    reach_hz = 1.5 * ZERO_PADDING * (freqs_hz[1] - freqs_hz[0])
    lines = []
    for multiple in MULTIPLES:
        wanted_hz = multiple * rotation_hz
        near = np.flatnonzero(np.abs(freqs_hz - wanted_hz) <= reach_hz)
        if wanted_hz + reach_hz >= fps / 2 or len(near) == 0:
            break
        peak = near[int(np.argmax(amplitude_px[near]))]
        lines.append(
            MovementLine(
                multiple, float(freqs_hz[peak]), float(amplitude_px[peak]), float(floor_px[peak])
            )
        )
    return lines


def _check_areas(body: Area, still: Area | None, disc: Disc) -> None:
    sides = [body.width, body.height]
    if still is not None:
        sides += [still.width / 2, still.height]
    if min(sides) < SMALLEST_AREA_PX:
        raise ClipProblem("area_too_small", least=SMALLEST_AREA_PX)
    on_hub = body.is_inside(replace(disc, radius=HUB_ZONE * disc.radius))
    if body.touches_disc(disc) and not on_hub:
        raise ClipProblem("area_on_blades")
    if still is None:
        return
    if still.touches_disc(disc):
        raise ClipProblem("area_on_blades")
    if body.overlaps(still):
        raise ClipProblem("areas_overlap")


def _soften(image: Image) -> NDArray[np.float32]:
    """A slight blur, so that reading between pixels does not favour whole pixels."""
    return cv2.GaussianBlur(image.astype(np.float32), (0, 0), 1.0).astype(np.float32, copy=False)
