"""First page: choose a question, or start with a video."""

import streamlit as st

from ui import bench, parts, widgets
from ui.flow import clip as clip_steps
from ui.visit import Visit, go_to, load_samples
from ui.wording import Wording

QUESTIONS = ("speed", "shaking", "changed")


def show(say: Wording, visit: Visit) -> None:
    camera, questions = bench.panels([bench.PICTURE, bench.RESULTS], [6, 5])
    with camera:
        widgets.camera_demo(say)
    with questions:
        st.html(parts.headline(say("home_title"), say("home_line")))
        with st.container(key="choices", gap=None):
            for page in QUESTIONS:
                _choice(say, page)


def below(say: Wording, visit: Visit) -> None:
    clip_steps.choose(say, visit, load_samples(), "speed")


def _choice(say: Wording, page: str) -> None:
    with st.container(key=f"choice-{page}", gap=None):
        if st.button(say(f"home_{page}"), key=f"go-{page}", width="stretch"):
            go_to(page)
        st.html(f"<p>{say(f'home_{page}_line')}</p>")
