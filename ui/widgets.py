"""The parts of the page that move: camera demo, freeze check and shapes to drag."""

import base64
import json
from collections.abc import Mapping
from dataclasses import asdict
from io import BytesIO
from pathlib import Path
from typing import Any

import cv2
import numpy as np
import streamlit as st

from stillspin.inspection import SpeedInspection, SpeedSetup
from stillspin.region import Area, Disc
from stillspin.vibration import VibrationReading
from stillspin.video import Image
from ui.visit import LoadedClip
from ui.wording import Wording

# The slider covers this share of the speed on each side, and at least 10 RPM.
TRIAL_SHARE = 0.02
TRIAL_LEAST_RPM = 10.0

# Enough turns of a slow ceiling fan, and still a small file.
RECORDED_S = 8

# One second holds many turns, and playing it ten times slower still loops soon.
MAGNIFIED_S = 1.0
MOST_ENLARGED = 200

Shapes = dict[str, dict[str, float]]


def _web(name: str) -> str:
    return (Path(__file__).parent / "web" / name).read_text(encoding="utf-8")


_demo = st.components.v2.component(
    "camera_demo",
    html=_web("camera_demo.html"),
    css=_web("camera_demo.css"),
    js=_web("camera_demo.js"),
)
_board = st.components.v2.component(
    "placer", html='<div class="board"></div>', css=_web("placer.css"), js=_web("placer.js")
)

_magnifier = st.components.v2.component(
    "magnifier",
    html=_web("magnifier.html"),
    css=_web("magnifier.css"),
    js=_web("magnifier.js"),
)
_recorder = st.components.v2.component(
    "recorder", html=_web("recorder.html"), css=_web("recorder.css"), js=_web("recorder.js")
)
_start_at_top = st.components.v2.component("start_at_top", js=_web("start_at_top.js"))


def start_at_top(page: str) -> None:
    """Scroll up when `page` differs from the one shown before."""
    _start_at_top(key="start_at_top", data={"page": page}, height=1)


def camera_demo(say: Wording) -> None:
    """A fan to play with, which shows why a camera can be fooled."""
    words = {
        "title": say("demo_title"),
        "speed": say("demo_speed"),
        "real": say("demo_real"),
        "seen": say("demo_seen"),
        "rate": say("demo_rate"),
        "tape": say("demo_tape"),
        "picture": say("demo_picture"),
        "stopped": say("demo_stopped"),
        "same": say("demo_same"),
        "slower": say("demo_slower"),
        "backwards": say("demo_backwards"),
        "frozen": say("demo_frozen"),
        "play": say("freeze_play"),
        "pause": say("freeze_pause"),
    }
    _demo(key="camera_demo", data={"words": words})


def recorder(say: Wording) -> BytesIO | None:
    """Film with the camera of this device. Returns the video once, when it is complete."""
    recorded = _recorder(
        key="recorder",
        data={
            "seconds": RECORDED_S,
            "words": {
                "open": say("camera_open"),
                "record": say("camera_record", seconds=RECORDED_S),
                "close": say("camera_close"),
                "rate": say("camera_rate", fps="{fps}"),
                "sending": say("reading_clip"),
                "refused": say("camera_refused"),
                "unsupported": say("camera_unsupported"),
            },
        },
        on_clip_change=_nothing,
    )
    return BytesIO(base64.b64decode(recorded.clip)) if recorded.clip else None


def placer(
    say: Wording, clip: LoadedClip, start: Shapes, key: str, fixed_disc: bool = False
) -> Shapes:
    """Show the first frame with shapes to drag. Returns where they are now."""
    placed: Mapping[str, Any] = st.session_state.get(key) or {}
    moved = placed.get("shapes") or {}
    # The ruler can be switched on later, so take the start for anything not placed yet.
    shapes = {name: dict(moved.get(name) or shape) for name, shape in start.items()}
    _board(
        key=key,
        data={
            "width": clip.picture.shape[1],
            "height": clip.picture.shape[0],
            "picture": _data_url(clip.sharp_picture),
            "shapes": shapes,
            "fixedDisc": fixed_disc,
            "names": {
                "centre": say("handle_centre"),
                "size": say("handle_size"),
                "oval": say("handle_oval"),
                "body": say("body_box"),
                "still": say("still_box"),
                "ruler": say("handle_ruler"),
            },
        },
        on_shapes_change=_nothing,
    )
    return shapes


def magnifier(say: Wording, clip: LoadedClip, body: Area, reading: VibrationReading) -> None:
    """The measured movement played back on the picture, enlarged and slowed down."""
    height, width = clip.picture.shape[:2]
    middle_x, middle_y = body.x + body.width / 2, body.y + body.height / 2
    left, right = max(0, int(middle_x - body.width)), min(width, int(middle_x + body.width))
    top, bottom = max(0, int(middle_y - body.width)), min(height, int(middle_y + body.width))
    sharper = clip.sharp_picture.shape[1] / width
    rows, columns = (
        slice(round(start * sharper), round(end * sharper))
        for start, end in ((top, bottom), (left, right))
    )
    shown = reading.times_s - reading.times_s[0] <= MAGNIFIED_S
    shifts = reading.shift_px[shown] * clip.info.analysis_scale
    # Start with a movement of about a sixteenth of the picture, if there is any to show.
    enlarge = 20.0
    if reading.anything_measurable:
        enlarge = float(np.clip((right - left) / 16 / np.abs(shifts).max(), 2, MOST_ENLARGED))
    _magnifier(
        key=f"magnifier-{clip.key}",
        data={
            "picture": _data_url(clip.sharp_picture[rows, columns]),
            "width": right - left,
            "height": bottom - top,
            "box": [body.x - left, body.y - top, body.width, body.height],
            "shifts": np.round(shifts, 4).tolist(),
            "stepMs": 1000 * float(reading.times_s[1] - reading.times_s[0]),
            "enlarge": round(enlarge),
            "most": MOST_ENLARGED,
            "words": {
                "enlarged": say("magnified", times="{times}"),
                "play": say("freeze_play"),
                "pause": say("freeze_pause"),
                "picture": say("magnified_picture"),
            },
        },
    )


def _data_url(picture: Image) -> str:
    _, jpeg = cv2.imencode(".jpg", picture, [cv2.IMWRITE_JPEG_QUALITY, 85])
    return f"data:image/jpeg;base64,{base64.b64encode(jpeg.tobytes()).decode()}"


def disc_shape(disc: Disc) -> dict[str, float]:
    return {name: round(value, 2) for name, value in asdict(disc).items()}


def disc_from(shape: Mapping[str, float]) -> Disc:
    # An oval looks the same after half a turn.
    return Disc(
        shape["cx"],
        shape["cy"],
        max(5.0, shape["radius"]),
        min(1.0, max(0.3, shape["squash"])),
        shape["tilt_deg"] % 180,
    )


def area_from(shape: Mapping[str, float]) -> Area:
    return Area(shape["x"], shape["y"], 2 * shape["side"], shape["side"])


def area_shape(area: Area) -> dict[str, float]:
    return {"x": area.x, "y": area.y, "side": area.height}


def freeze_page(
    say: Wording, setup: SpeedSetup, inspection: SpeedInspection, settled_rpm: float | None
) -> str | None:
    """The page starts at `settled_rpm`, which a second clip may have picked from the list."""
    result = inspection.result
    if result.rpm is None or inspection.preview_disc is None:
        return None
    rpm, clockwise = result.rpm, result.clockwise
    if settled_rpm is not None:
        start = min(result.possible, key=lambda speed: abs(speed.rpm - settled_rpm))
        rpm, clockwise = start.rpm, start.clockwise
    clip = {
        "width": inspection.preview_size[0],
        "height": inspection.preview_size[1],
        "rpm": round(rpm, 1),
        "clockwise": clockwise,
        "reach": max(TRIAL_LEAST_RPM, round(TRIAL_SHARE * rpm)),
        "marks": 1 if setup.marker_colour else setup.blades,
        "coloured": setup.marker_colour is not None,
        "disc": asdict(inspection.preview_disc),
        "hub": _on_preview(inspection.hub, setup.disc, inspection.preview_disc),
        "times_s": [round(time_s, 6) for time_s in inspection.preview_times_s],
        "pictures": [base64.b64encode(jpeg).decode() for jpeg in inspection.preview_pictures],
        "others": [asdict(speed) for speed in result.possible],
        "words": {
            "title": say("freeze_title"),
            "on": say("freeze_on"),
            "off": say("freeze_off"),
            "trial": say("freeze_rpm"),
            "same": say("freeze_same"),
            "ahead": say("freeze_ahead"),
            "behind": say("freeze_behind"),
            "reset": say("freeze_reset"),
            "play": say("freeze_play"),
            "pause": say("freeze_pause"),
            "step": say("freeze_step"),
            "several": say("freeze_several"),
        },
    }
    # A "</script>" inside the data would end the block early.
    return _web("freeze.html").replace("__CLIP__", json.dumps(clip).replace("</", "<\\/"))


def _on_preview(area: Area | None, disc: Disc, preview_disc: Disc) -> list[float] | None:
    """The same patch in the smaller pictures of the freeze check."""
    if area is None:
        return None
    scale = preview_disc.radius / disc.radius
    left = preview_disc.cx + (area.x - disc.cx) * scale
    top = preview_disc.cy + (area.y - disc.cy) * scale
    return [round(number, 2) for number in (left, top, area.width * scale, area.height * scale)]


def _nothing() -> None:
    """Streamlit needs a callback before it reports a moved shape."""
