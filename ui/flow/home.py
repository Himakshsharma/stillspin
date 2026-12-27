"""First page: choose a question."""

import streamlit as st

from ui import parts, widgets
from ui.visit import Visit, go_to
from ui.wording import Wording

QUESTIONS = ("speed", "shaking", "changed")


def show(say: Wording, visit: Visit) -> None:
    st.html(f'<h1 class="question">{say("home_title")}</h1>')
    with st.container(key="choices"):
        for column, page in zip(st.columns(len(QUESTIONS), gap=None), QUESTIONS, strict=True):
            with column.container(key=f"choice-{page}"):
                st.html(parts.drawing(page))
                if st.button(
                    say(f"home_{page}"), key=f"go-{page}", type="primary", width="stretch"
                ):
                    go_to(page)
                st.html(f"<p>{say(f'home_{page}_line')}</p>")


def below(say: Wording, visit: Visit) -> None:
    widgets.camera_demo(say)
