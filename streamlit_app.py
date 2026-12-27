"""The frame around the pages: name, language and the choice of page."""

import streamlit as st

from ui import parts, widgets
from ui.flow import changed, home, proof, shaking, speed
from ui.visit import Visit, chosen_page, new_visit
from ui.wording import LANGUAGES, Wording

PAGES = {"home": home, "speed": speed, "shaking": shaking, "changed": changed, "proof": proof}


def main() -> None:
    st.set_page_config(page_title="Stillspin", page_icon="samples/icon.png", layout="wide")
    st.html(parts.stylesheet())
    if "visit" not in st.session_state:
        st.session_state.visit = new_visit()
    visit: Visit = st.session_state.visit
    st.session_state.setdefault("page", "home")
    chosen_page()

    wall = st.container(key="wall")
    with wall.container(horizontal=True, vertical_alignment="center", key="top"):
        st.html('<div class="brand">Stillspin</div>', width="stretch")
        language = st.segmented_control(
            "Language / Bhasha",
            list(LANGUAGES),
            format_func=LANGUAGES.__getitem__,
            default="en",
            required=True,
            key="language",
            label_visibility="collapsed",
        )
    say = Wording(language)
    with wall:
        name = st.segmented_control(
            "Page / Panna",
            list(PAGES),
            format_func=lambda page: say(f"nav_{page}"),
            required=True,
            key="page",
            label_visibility="collapsed",
        )
        widgets.start_at_top(f"{name} {visit.clip.key if visit.clip else ''}")
        # The wall holds the question and its answer. Everything else goes below it.
        PAGES[name].show(say, visit)
    PAGES[name].below(say, visit)
    st.html(parts.small_print(say("disclaimer")))


main()
