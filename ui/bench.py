"""The frame of every page: panels side by side, and plain space under them."""

from collections.abc import Sequence

import streamlit as st
from streamlit.delta_generator import DeltaGenerator

# The style of a panel follows its name, see style.css.
PICTURE, MIDDLE, RESULTS = "picture", "middle", "results"


def panels(names: Sequence[str], widths: Sequence[int]) -> list[DeltaGenerator]:
    """On a phone the results come first, because they hold the answer."""
    with st.container(key="bench", gap=None):
        columns = st.columns(widths, gap=None)
    return [
        column.container(key=f"panel-{name}") for column, name in zip(columns, names, strict=True)
    ]


def under() -> DeltaGenerator:
    return st.container(key="under")
