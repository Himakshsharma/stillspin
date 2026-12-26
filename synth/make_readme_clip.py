"""Draw the picture at the top of the README: python -m synth.make_readme_clip"""

from itertools import islice
from pathlib import Path

import cv2
import numpy as np

from stillspin.freeze import turn_back
from synth.fan import FanScene, render

OUTPUT = Path(__file__).parent.parent / "docs" / "images" / "freeze-check.webp"
FONT = cv2.FONT_HERSHEY_SIMPLEX
INK_BGR = (34, 31, 28)
PAPER_BGR = (250, 254, 255)
SCENE = FanScene(rpm=215, capture_fps=60, width_px=300, height_px=300, fan_radius_px=110)
TRIALS = ((0.0, "as filmed"), (215.0, "turned back, 215 RPM"), (218.0, "turned back, 218 RPM"))


def main() -> None:
    pages = []
    for frame in islice(render(SCENE), 0, 240, 4):
        panels = []
        for rpm, caption in TRIALS:
            panel = turn_back(frame.image, SCENE.disc, rpm * 6 * frame.time_s)
            cv2.rectangle(panel, (0, 272), (300, 300), PAPER_BGR, -1)
            cv2.putText(panel, caption, (10, 291), FONT, 0.5, INK_BGR, 1, cv2.LINE_AA)
            panels.append(panel)
        pages.append(np.hstack(panels))
    animation = cv2.Animation()
    animation.frames = pages
    animation.durations = [67] * len(pages)
    cv2.imwriteanimation(str(OUTPUT), animation, [cv2.IMWRITE_WEBP_QUALITY, 60])


if __name__ == "__main__":
    main()
