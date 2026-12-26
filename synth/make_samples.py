"""Draw the sample clips that ship with the app: python -m synth.make_samples"""

from pathlib import Path

import cv2
import numpy as np

from stillspin.video import Image, iter_frames
from synth.fan import FanScene, write_clip

FOLDER = Path(__file__).parent.parent / "samples"

MOTOR = FanScene(
    rpm=1440,
    blades=3,
    capture_fps=240,
    duration_s=4,
    width_px=640,
    height_px=480,
    exposure_s=1 / 1000,
    shake_px=1.2,
    vibration_px=0.5,
    seed=31,
)

SCENES: dict[str, tuple[FanScene, float | None, int]] = {
    "ceiling-fan-60fps": (
        FanScene(
            rpm=215,
            capture_fps=60,
            duration_s=6,
            width_px=480,
            height_px=480,
            fan_radius_px=175,
            squash=0.86,
            tilt_deg=12,
            clockwise=False,
            exposure_s=1 / 120,
            flicker_hz=100,
            flicker_depth=0.05,
            seed=11,
        ),
        None,
        22,
    ),
    "table-fan-slow-motion": (
        FanScene(
            rpm=1240,
            capture_fps=240,
            duration_s=3,
            width_px=480,
            height_px=480,
            fan_radius_px=165,
            exposure_s=1 / 1000,
            readout_s=0.004,
            seed=12,
        ),
        30,
        22,
    ),
    "exhaust-fan-30fps": (
        FanScene(
            rpm=1300,
            blades=4,
            duration_s=6,
            width_px=480,
            height_px=480,
            fan_radius_px=170,
            seed=13,
        ),
        None,
        22,
    ),
    "motor-healthy": (MOTOR, None, 14),
    "motor-later": (
        FanScene(**{**MOTOR.__dict__, "vibration_px": 0.9, "vibration_2x_px": 0.25, "seed": 32}),
        None,
        14,
    ),
}


def fan_still(scene: FanScene, path: Path) -> Image:
    """The fan alone, square and centred, so that the page can show it round."""
    picture = next(iter_frames(path, side_px=None)).image
    disc = scene.disc
    reach = round(disc.radius * 1.12)
    left, top = round(disc.cx) - reach, round(disc.cy) - reach
    crop = cv2.copyMakeBorder(picture, reach, reach, reach, reach, cv2.BORDER_REPLICATE)
    square = crop[top + reach : top + 3 * reach, left + reach : left + 3 * reach]
    return cv2.resize(square, (300, 300), interpolation=cv2.INTER_AREA).astype(np.uint8)


def main() -> None:
    FOLDER.mkdir(exist_ok=True)
    for name, (scene, playback_fps, crf) in SCENES.items():
        path = write_clip(scene, FOLDER / f"{name}.mp4", playback_fps, crf)
        cv2.imwrite(str(path.with_suffix(".jpg")), fan_still(scene, path))
        print(f"{path.name}: {path.stat().st_size / 1e6:.1f} MB, {scene.rpm:g} RPM")


if __name__ == "__main__":
    main()
