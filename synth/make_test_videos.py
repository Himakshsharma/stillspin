"""Draw clips with known answers for trying the app by hand.

python -m synth.make_test_videos FOLDER
"""

import sys
from concurrent.futures import ProcessPoolExecutor
from dataclasses import replace
from pathlib import Path

from synth.fan import FanScene, write_clip

HD = FanScene(width_px=1280, height_px=720, exposure_s=1 / 1000, duration_s=4)
SLOW_MOTION = replace(HD, capture_fps=240)
CEILING = replace(HD, capture_fps=60, duration_s=8, exposure_s=1 / 250)
MOTOR = replace(SLOW_MOTION, rpm=1440, shake_px=1.5, seed=51)
TWO_CLIPS = replace(HD, rpm=810, duration_s=8, seed=61)

# The number at the end of each name is the true speed.
SCENES = {
    "01-ceiling-fan-180rpm": replace(CEILING, rpm=180, seed=41),
    "02-ceiling-fan-from-the-side-290rpm": replace(
        CEILING, rpm=290, squash=0.8, tilt_deg=8, clockwise=False, seed=42
    ),
    "03-table-fan-900rpm": replace(SLOW_MOTION, rpm=900, seed=43),
    "04-table-fan-1350rpm": replace(SLOW_MOTION, rpm=1350, clockwise=False, seed=44),
    "05-exhaust-fan-4-blades-1100rpm": replace(SLOW_MOTION, rpm=1100, blades=4, seed=45),
    "06-fan-5-blades-700rpm": replace(SLOW_MOTION, rpm=700, blades=5, seed=46),
    "07-motor-first-visit-1440rpm": replace(MOTOR, vibration_px=0.8),
    "08-motor-second-visit-1440rpm": replace(MOTOR, vibration_px=1.6, seed=52),
    "09-motor-with-red-tape-2880rpm": replace(
        SLOW_MOTION, rpm=2880, marker_bgr=(40, 40, 215), seed=47
    ),
    "10-slow-fan-120rpm": replace(HD, rpm=120, duration_s=8, seed=48),
    "11-two-clips-a-810rpm": TWO_CLIPS,
    "12-two-clips-b-810rpm": replace(TWO_CLIPS, capture_fps=24),
}
SLOW_MOTION_PLAYBACK_FPS = 30
# About what a phone does. The files stay small enough to upload on mobile data.
QUALITY_CRF = 22


def _draw(name: str, folder: Path) -> str:
    scene = SCENES[name]
    playback_fps = SLOW_MOTION_PLAYBACK_FPS if scene.capture_fps > 60 else None
    path = write_clip(scene, folder / f"{name}.mp4", playback_fps, QUALITY_CRF)
    return f"{path.name}: {path.stat().st_size / 1e6:.1f} MB"


def main() -> None:
    folder = Path(sys.argv[1])
    folder.mkdir(parents=True, exist_ok=True)
    with ProcessPoolExecutor() as workers:
        for line in workers.map(_draw, SCENES, [folder] * len(SCENES)):
            print(line, flush=True)


if __name__ == "__main__":
    main()
