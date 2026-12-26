"""Fill the freeze check page with the frames of one clip."""

import base64
import json
from dataclasses import asdict
from pathlib import Path

from stillspin.inspection import SpeedInspection
from ui.wording import Wording

# The slider covers this share of the speed on each side, and at least 10 RPM.
SLIDER_SHARE = 0.02
SLIDER_LEAST_RPM = 10.0


def freeze_page(say: Wording, inspection: SpeedInspection) -> str | None:
    result = inspection.result
    if result.rpm is None or inspection.preview_disc is None:
        return None
    clip = {
        "width": inspection.preview_size[0],
        "height": inspection.preview_size[1],
        "rpm": round(result.rpm, 1),
        "clockwise": result.clockwise,
        "reach": max(SLIDER_LEAST_RPM, round(SLIDER_SHARE * result.rpm)),
        "disc": asdict(inspection.preview_disc),
        "times_s": [round(time_s, 6) for time_s in inspection.preview_times_s],
        "pictures": [base64.b64encode(jpeg).decode() for jpeg in inspection.preview_pictures],
        "others": [asdict(speed) for speed in result.possible],
        "words": {
            "title": say("step_freeze"),
            "on": say("freeze_on"),
            "off": say("freeze_off"),
            "trial": say("freeze_rpm"),
            "reset": say("freeze_reset"),
            "play": say("freeze_play"),
            "pause": say("freeze_pause"),
            "step": say("freeze_step"),
            "several": say("freeze_several"),
        },
    }
    template = (Path(__file__).parent / "freeze.html").read_text(encoding="utf-8")
    # A "</script>" inside the data would end the block early.
    return template.replace("__CLIP__", json.dumps(clip).replace("</", "<\\/"))
