"""Draw a rotating fan whose speed, vibration and lighting are known exactly.

The blades are drawn from a one-dimensional brightness profile around the
circle. Motion blur is then a plain average along that profile, which is both
exact and fast.
"""

from collections.abc import Iterator
from dataclasses import dataclass
from fractions import Fraction
from pathlib import Path

import av
import cv2
import numpy as np
from numpy.typing import NDArray
from scipy import ndimage

from stillspin.region import Area, Disc
from stillspin.video import GENERATED_COMMENT, Frame

PROFILE_STEPS = 3600
METAL_BGR = np.array([112, 118, 104], np.float32)


@dataclass(frozen=True)
class FanScene:
    rpm: float = 300.0
    blades: int = 3
    capture_fps: float = 30.0
    duration_s: float = 6.0
    width_px: int = 480
    height_px: int = 360
    clockwise: bool = True
    start_deg: float = 0.0
    rpm_change: float = 0.0
    """Change of speed from the first frame to the last."""
    switched_on_s: float | None = None
    """The fan stands still until this moment and then takes `run_up_s` to reach its speed."""
    run_up_s: float = 3.0
    exposure_s: float = 1 / 500
    readout_s: float = 0.0
    """Time a rolling shutter takes from the top row to the bottom row."""
    noise_levels: float = 2.0
    brightness: float = 1.0
    squash: float = 1.0
    tilt_deg: float = 0.0
    fan_radius_px: float | None = None
    marker_bgr: tuple[int, int, int] | None = None
    flicker_hz: float = 0.0
    flicker_depth: float = 0.0
    shake_px: float = 0.0
    shake_hz: float = 1.7
    drift_px: float = 0.0
    """How far the hand sinks and wanders from the first frame to the last."""
    vibration_px: float = 0.0
    """Side to side movement of the machine body, once per turn, zero to peak."""
    vibration_2x_px: float = 0.0
    cap_wobble_px: float | None = None
    """Draws a cap with a bright ring on the hub, moving this far once per turn."""
    plain_background: bool = False
    side_light: bool = False
    """A lamp on one side: blades look white above the hub and dark below it."""
    dark_boards: bool = False
    """Two boards behind the fan that hide the blades, as on a decorated ceiling."""
    dropped_frames: tuple[int, ...] = ()
    seed: int = 7

    @property
    def disc(self) -> Disc:
        radius = self.fan_radius_px or 0.33 * min(self.width_px, self.height_px)
        return Disc(self.width_px / 2, self.height_px * 0.42, radius, self.squash, self.tilt_deg)

    @property
    def body_area(self) -> Area:
        """The motor housing under the fan, the part that vibrates."""
        side = 0.15 * self.height_px
        return Area(self.width_px / 2 - side, self.height_px * 0.80, 2 * side, side)

    @property
    def still_area(self) -> Area:
        side = 0.15 * self.height_px
        return Area(self.width_px * 0.04, self.height_px * 0.80, 2 * side, side)


def turned_deg(scene: FanScene, time_s: float) -> float:
    if scene.switched_on_s is not None:
        since_s = max(0.0, time_s - scene.switched_on_s)
        speeding_s = min(since_s, scene.run_up_s)
        # While the speed climbs evenly, the fan turns half as far as at full speed.
        turned = speeding_s**2 / (2 * scene.run_up_s) + since_s - speeding_s
        return scene.rpm * 6 * turned * (1 if scene.clockwise else -1)
    steady = scene.rpm * 6 * time_s
    speeding_up = scene.rpm_change * 6 * time_s**2 / (2 * scene.duration_s)
    return (steady + speeding_up) * (1 if scene.clockwise else -1)


def render(scene: FanScene) -> Iterator[Frame]:
    noise = np.random.default_rng(scene.seed)
    grain = noise.normal(0, 1, (scene.height_px + 64, scene.width_px + 64, 3)).astype(np.float32)
    wall = _wall(scene)
    body = _body_texture(scene)
    disc = scene.disc

    rows, columns = np.mgrid[0 : scene.height_px, 0 : scene.width_px].astype(np.float64)
    back = np.linalg.inv(disc.flatten())
    dx, dy = columns - disc.cx, rows - disc.cy
    u = back[0, 0] * dx + back[0, 1] * dy
    v = back[1, 0] * dx + back[1, 1] * dy
    r = np.hypot(u, v) / disc.radius
    # Real blades are swept back, so the outer end trails the inner end.
    theta_deg = np.degrees(np.arctan2(v, u)) + 25 * r
    row_delay_s = rows / scene.height_px * scene.readout_s

    on_blades = (_soft_step(r, 0.18, 0.02) * _soft_step(-r, -0.97, 0.015)).astype(np.float32)
    on_hub = _soft_step(-r, -0.2, 0.02).astype(np.float32)
    on_marker = _soft_step(r, 0.55, 0.02) * _soft_step(-r, -0.85, 0.02)
    blades = _profile(scene, _blade_shape(scene.blades))
    marker = _profile(scene, _marker_shape(scene.blades))

    blade_bgr = np.full((*rows.shape, 3), (58, 54, 50), np.float32)
    if scene.side_light:
        blade_bgr = (200 - 45 * v / disc.radius)[..., None].astype(np.float32)

    frame_count = round(scene.duration_s * scene.capture_fps)
    for index in range(frame_count):
        time_s = index / scene.capture_fps
        picture = wall.copy()
        _paste_body(picture, body, scene, time_s)

        rate_deg_s = turned_deg(scene, time_s + 0.5) - turned_deg(scene, time_s - 0.5)
        turned = turned_deg(scene, time_s) + scene.start_deg + rate_deg_s * row_delay_s
        steps = ((theta_deg - turned) * (PROFILE_STEPS / 360)).astype(np.int64) % PROFILE_STEPS
        cover = (blades[steps] * on_blades)[..., None]
        picture = picture * (1 - cover) + blade_bgr * cover
        if scene.marker_bgr is not None:
            tape = (marker[steps] * on_marker)[..., None]
            picture = picture * (1 - tape) + np.array(scene.marker_bgr, np.float32) * tape
        picture = picture * (1 - on_hub[..., None]) + 120.0 * on_hub[..., None]

        if scene.cap_wobble_px is not None:
            _paste_cap(picture, scene, time_s)

        picture = _shake(picture, scene, time_s)
        light = 1 + scene.flicker_depth * np.cos(
            2 * np.pi * scene.flicker_hz * (time_s + row_delay_s)
        )
        picture *= (scene.brightness * light)[..., None]
        # One field of grain read from a random corner looks as random as fresh noise.
        top, left = noise.integers(0, 64, 2)
        picture += scene.noise_levels * grain[top:, left:][: scene.height_px, : scene.width_px]
        if index not in scene.dropped_frames:
            yield Frame(time_s, picture.clip(0, 255).astype(np.uint8))


def write_clip(
    scene: FanScene, path: Path, playback_fps: float | None = None, crf: int = 20
) -> Path:
    """Save the scene as H.264. A lower `playback_fps` makes a slow-motion file.

    A higher `crf` compresses more, which smears small movements.
    """
    slow_down = scene.capture_fps / (playback_fps or scene.capture_fps)
    ticks_per_s = 90_000
    with av.open(path, "w", options={"movflags": "use_metadata_tags"}) as container:
        container.metadata["comment"] = GENERATED_COMMENT
        if playback_fps:
            container.metadata["com.android.capture.fps"] = f"{scene.capture_fps:.6f}"
        rate = Fraction(playback_fps or scene.capture_fps).limit_denominator(1001)
        stream = container.add_stream("libx264", rate=rate)
        encoder = stream.codec_context
        encoder.width, encoder.height = scene.width_px, scene.height_px
        encoder.pix_fmt = "yuv420p"
        stream.time_base = Fraction(1, ticks_per_s)
        encoder.time_base = Fraction(1, ticks_per_s)
        encoder.options = {"crf": str(crf), "preset": "veryfast"}
        for frame in render(scene):
            picture = av.VideoFrame.from_ndarray(frame.image, format="bgr24")
            picture.pts = round(frame.time_s * slow_down * ticks_per_s)
            picture.time_base = Fraction(1, ticks_per_s)
            container.mux(stream.encode(picture))
        container.mux(stream.encode())
    return path


def _soft_step(value: NDArray[np.float64], edge: float, width: float) -> NDArray[np.float64]:
    return ((value - edge) / width + 0.5).clip(0, 1)


def _blade_shape(blades: int) -> NDArray[np.float64]:
    pitch_deg = 360 / blades
    position = np.arange(PROFILE_STEPS) * 360 / PROFILE_STEPS % pitch_deg
    width_deg = 0.45 * pitch_deg
    return _soft_step(position, 0.0, 2.0) * _soft_step(-position, -width_deg, 2.0)


def _marker_shape(blades: int) -> NDArray[np.float64]:
    position = np.arange(PROFILE_STEPS) * 360 / PROFILE_STEPS
    return ((position > 2) & (position < 0.45 * 360 / blades - 2)).astype(np.float64)


def _profile(scene: FanScene, shape: NDArray[np.float64]) -> NDArray[np.float32]:
    """Average the shape over the angle that passes while the shutter is open."""
    blur_steps = max(1, round(abs(scene.rpm) * 6 * scene.exposure_s * PROFILE_STEPS / 360))
    window = np.zeros(PROFILE_STEPS)
    np.add.at(window, np.arange(blur_steps) % PROFILE_STEPS, 1 / blur_steps)
    blurred = np.fft.irfft(np.fft.rfft(shape) * np.fft.rfft(window), PROFILE_STEPS)
    return blurred.clip(0, 1).astype(np.float32)


def _wall(scene: FanScene) -> NDArray[np.float32]:
    wall = np.full((scene.height_px, scene.width_px, 3), (196, 203, 206), np.float32)
    if not scene.plain_background:
        wall += _speckle(scene.height_px, scene.width_px, scene.seed + 1, 12)[..., None]
    if scene.dark_boards:
        disc = scene.disc
        for side in (-1, 1):
            corner = (round(disc.cx + side * 0.55 * disc.radius), round(disc.cy + side * 10))
            far = (corner[0] + side * round(disc.radius), corner[1] + side * round(disc.radius))
            cv2.rectangle(wall, corner, far, (52, 58, 62), cv2.FILLED)
    return wall


def _body_texture(scene: FanScene) -> NDArray[np.float32]:
    area = scene.body_area
    height, width = round(area.height * 1.25), round(area.width * 1.4)
    # Preparing the spline once here makes each shift ten times cheaper.
    speckle: NDArray[np.float32] = ndimage.spline_filter(
        _speckle(height, width, scene.seed + 2, 30), order=3, output=np.float32
    )
    return speckle


def _speckle(height: int, width: int, seed: int, levels: float) -> NDArray[np.float32]:
    """Soft blotches, like paint and dust, so that a tracker has something to hold."""
    grain = np.random.default_rng(seed).normal(0, 1, (height, width)).astype(np.float32)
    soft = cv2.GaussianBlur(grain, (0, 0), 2.2).astype(np.float32)
    return soft * (levels / float(soft.std()))


def _paste_body(
    picture: NDArray[np.float32], body: NDArray[np.float32], scene: FanScene, time_s: float
) -> None:
    turn = np.radians(turned_deg(scene, time_s))
    dx = scene.vibration_px * np.cos(turn) + scene.vibration_2x_px * np.cos(2 * turn)
    # OpenCV rounds shifts to 1/32 px, which is too coarse for a known answer.
    moved = ndimage.shift(body, (0, dx), order=3, mode="nearest", prefilter=False)
    height, width = body.shape[:2]
    left = round(scene.body_area.x - (width - scene.body_area.width) / 2)
    top = round(scene.body_area.y - (height - scene.body_area.height) / 2)
    picture[top : top + height, left : left + width] = moved[..., None] + METAL_BGR


def _paste_cap(picture: NDArray[np.float32], scene: FanScene, time_s: float) -> None:
    turn = np.radians(turned_deg(scene, time_s))
    wobble_px = scene.cap_wobble_px or 0.0
    size = 0.3 * scene.disc.radius
    left, top = int(scene.disc.cx - 1.5 * size), int(scene.disc.cy - 1.5 * size)
    rows, columns = np.mgrid[0 : int(3 * size), 0 : int(3 * size)].astype(np.float64)
    away_x = columns + left - scene.disc.cx - wobble_px * np.cos(turn)
    away_y = rows + top - scene.disc.cy - wobble_px * np.sin(turn)
    away = np.hypot(away_x, away_y)
    # One pixel of softness at each edge, as a lens gives.
    cover = _soft_step(-away, -size, 1.5)
    ring = _soft_step(away, 0.6 * size, 1.5) * _soft_step(-away, -0.8 * size, 1.5)
    grey = (35 + 150 * ring).astype(np.float32)[..., None]
    part = picture[top : top + len(rows), left : left + len(rows)]
    part += (grey - part) * cover.astype(np.float32)[..., None]


def _shake(picture: NDArray[np.float32], scene: FanScene, time_s: float) -> NDArray[np.float32]:
    if scene.shake_px == 0 and scene.drift_px == 0:
        return picture
    phase = 2 * np.pi * scene.shake_hz * time_s
    dx = scene.shake_px * np.sin(phase)
    dy = 0.6 * scene.shake_px * np.sin(1.31 * phase + 0.8)
    dx += 0.6 * scene.drift_px * time_s / scene.duration_s
    dy += scene.drift_px * time_s / scene.duration_s
    return cv2.warpAffine(
        picture,
        np.array([[1, 0, dx], [0, 1, dy]], np.float32),
        (scene.width_px, scene.height_px),
        flags=cv2.INTER_CUBIC,
        borderMode=cv2.BORDER_REPLICATE,
    ).astype(np.float32)
