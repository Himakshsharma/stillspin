import re
from pathlib import Path
from string import Formatter

import pytest

from stillspin.jobcard import JobCard
from ui.print_sheet import printable_sheet
from ui.wording import Wording, load

PROJECT = Path(__file__).parent.parent


def sentences(language: str) -> dict[str, str]:
    words = dict(load()[language])
    reasons = words.pop("reasons")
    return words | {f"reasons.{key}": text for key, text in reasons.items()}


def placeholders(text: str) -> set[str]:
    return {name for _, name, _, _ in Formatter().parse(text) if name}


def test_both_languages_have_the_same_sentences():
    english, hinglish = sentences("en"), sentences("hi")
    assert english.keys() == hinglish.keys()
    for key, text in english.items():
        assert placeholders(text) == placeholders(hinglish[key]), key


def test_every_reason_in_the_code_has_a_sentence():
    code = "\n".join(path.read_text() for path in (PROJECT / "stillspin").rglob("*.py"))
    used = set(re.findall(r'(?:ClipProblem|Reason)\(\s*"(\w+)"', code))
    used |= set(re.findall(r'no_reading\(\w+, "(\w+)"', code))
    known = {key.removeprefix("reasons.") for key in sentences("en") if key.startswith("reasons.")}
    assert used
    assert used <= known


def test_no_sentence_is_left_unused():
    code = "\n".join(
        path.read_text() for path in [PROJECT / "streamlit_app.py", *(PROJECT / "ui").rglob("*.py")]
    )
    built_from_parts = (
        "method_",
        "colour_",
        "light_",
        "angle_",
        "reference_",
        "nav_",
        "home_",
        "slot_",
        "reasons.",
    )
    unused = [
        key
        for key in sentences("en")
        if not key.startswith(built_from_parts) and not re.search(rf"[\"']{key}[\"']", code)
    ]
    # Clip kinds are stored in samples.toml and on job cards.
    assert set(unused) <= {"generated", "recorded"}


@pytest.mark.parametrize("language", ["en", "hi"])
def test_printed_sheet_escapes_what_people_type(language):
    card = JobCard(
        machine="<b>Pump</b>",
        taken_at="2026-11-03T10:15",
        capture_fps=240,
        blades=3,
        rpm=1440,
        uncertainty_rpm=0.6,
        fan_radius_px=120,
        squash=1.0,
        notes="<script>alert(1)</script>",
    )
    page = printable_sheet(Wording(language), card)
    assert "<b>Pump" not in page
    assert "<script" not in page
    assert "1440 RPM" in page
