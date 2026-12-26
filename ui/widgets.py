"""The parts of the page that move: camera demo, freeze check and shapes to drag."""

import base64
import json
from collections.abc import Mapping
from dataclasses import asdict
from pathlib import Path
from typing import Any

import cv2
import streamlit as st

from stillspin.inspection import SpeedInspection
from stillspin.region import Area, Disc
from stillspin.video import Image
from ui.wording import Wording

# The knob covers this share of the speed on each side, and at least 10 RPM.
KNOB_SHARE = 0.02
KNOB_LEAST_RPM = 10.0

Shapes = dict[str, dict[str, float]]


def _web(name: str) -> str:
    return (Path(__file__).parent / "web" / name).read_text(encoding="utf-8")


_demo = st.components.v2.component(
    "camera_demo",
    html=_web("camera_demo.html"),
    css=_web("camera_demo.css"),
    js=f"{_web('knob.js')}\n{_web('camera_demo.js')}",
)
_board = st.components.v2.component(
    "placer", html='<div class="board"></div>', css=_web("placer.css"), js=_web("placer.js")
)

_start_at_top = st.components.v2.component("start_at_top", js=_web("start_at_top.js"))


def start_at_top(page: str) -> None:
    """Scroll up when `page` differs from the one shown before."""
    _start_at_top(key="start_at_top", data={"page": page}, height=1)


def camera_demo(say: Wording) -> None:
    """A fan to play with, which shows why a camera can be fooled."""
    words = {
        "title": say("demo_title"),
        "knob": say("demo_knob"),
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


def placer(
    say: Wording, picture: Image, start: Shapes, key: str, fixed_disc: bool = False
) -> Shapes:
    """Show the first frame with shapes to drag. Returns where they are now."""
    placed: Mapping[str, Any] = st.session_state.get(key) or {}
    moved = placed.get("shapes") or {}
    # The ruler can be switched on later, so take the start for anything not placed yet.
    shapes = {name: dict(moved.get(name) or shape) for name, shape in start.items()}
    _, jpeg = cv2.imencode(".jpg", picture, [cv2.IMWRITE_JPEG_QUALITY, 85])
    _board(
        key=key,
        data={
            "width": picture.shape[1],
            "height": picture.shape[0],
            "picture": f"data:image/jpeg;base64,{base64.b64encode(jpeg.tobytes()).decode()}",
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


def freeze_page(say: Wording, inspection: SpeedInspection) -> str | None:
    result = inspection.result
    if result.rpm is None or inspection.preview_disc is None:
        return None
    clip = {
        "width": inspection.preview_size[0],
        "height": inspection.preview_size[1],
        "rpm": round(result.rpm, 1),
        "clockwise": result.clockwise,
        "reach": max(KNOB_LEAST_RPM, round(KNOB_SHARE * result.rpm)),
        "disc": asdict(inspection.preview_disc),
        "times_s": [round(time_s, 6) for time_s in inspection.preview_times_s],
        "pictures": [base64.b64encode(jpeg).decode() for jpeg in inspection.preview_pictures],
        "others": [asdict(speed) for speed in result.possible],
        "words": {
            "title": say("freeze_title"),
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
    # A "</script>" inside the data would end the block early.
    page = _web("freeze.html").replace("__CLIP__", json.dumps(clip).replace("</", "<\\/"))
    return page.replace("__KNOB__", _web("knob.js"))


def _nothing() -> None:
    """Streamlit needs a callback before it reports a moved shape."""
