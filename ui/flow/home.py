"""First page: choose a question, or start with a video."""

import streamlit as st

from ui import parts, widgets
from ui.flow import clip as clip_steps
from ui.visit import Visit, go_to, load_samples
from ui.wording import Wording

QUESTIONS = ("speed", "shaking", "changed")


def show(say: Wording, visit: Visit) -> None:
    question_side, camera_side = st.columns([6, 5], gap="large")
    with question_side:
        st.html(f'<h1 class="question">{say("home_title")}</h1>')
        with st.container(key="choices"):
            for page in QUESTIONS:
                _choice(say, page)
    with camera_side:
        widgets.camera_demo(say)


def below(say: Wording, visit: Visit) -> None:
    clip_steps.choose(say, visit, load_samples(), "speed")


def _choice(say: Wording, page: str) -> None:
    with st.container(horizontal=True, vertical_alignment="center", wrap=False):
        st.html(parts.drawing(page), width="content")
        with st.container(gap="xxsmall"):
            if st.button(say(f"home_{page}"), key=f"go-{page}", type="primary", width="stretch"):
                go_to(page)
            st.html(f"<p>{say(f'home_{page}_line')}</p>")
