"""Drive the real app through Streamlit's own test tool."""

import json
import re
from io import BytesIO
from pathlib import Path

import numpy as np
import pytest
from streamlit.testing.v1 import AppTest

from stillspin.inspection import SpeedSetup, inspect_speed
from stillspin.region import Disc
from synth.fan import FanScene, write_clip
from ui import visit, widgets
from ui.flow import clip as clip_steps
from ui.flow.shaking import start_shapes
from ui.widgets import area_from
from ui.wording import Wording


@pytest.fixture
def app(monkeypatch, tmp_path):
    monkeypatch.setenv("STILLSPIN_LOG", str(tmp_path / "log.sqlite"))
    monkeypatch.setattr(visit, "PUBLISHED_TESTS", tmp_path / "none.csv")
    return AppTest.from_file("../streamlit_app.py", default_timeout=60).run()


def click(app: AppTest, label: str) -> AppTest:
    button = next(button for button in app.button if button.label == label)
    return button.click().run()


def open_page(app: AppTest, page: str) -> AppTest:
    return app.button_group(key="page").set_value(page).run()


def open_sample(app: AppTest, page: str, file: str) -> AppTest:
    open_page(app, page)
    return app.button(key=file).click().run()


def page_text(app: AppTest) -> str:
    assert not app.exception
    pieces = [element.value for element in app.markdown]
    pieces += [element.proto.body for element in app.get("html")]
    return "\n".join(pieces)


@pytest.mark.parametrize(
    ("question", "page"),
    [
        ("How fast does it turn?", "speed"),
        ("How much does it shake?", "shaking"),
        ("What has changed?", "changed"),
    ],
)
def test_home_leads_to_each_question(app, question, page):
    click(app, question)
    assert app.session_state["page"] == page
    assert f"{question}</h1>" in page_text(app)


def test_safety_note_is_shown_before_the_upload(app):
    assert "Never reach towards a running machine" in page_text(open_page(app, "speed"))


@pytest.mark.parametrize(
    ("file", "rpm"),
    [("ceiling-fan-60fps.mp4", "215"), ("table-fan-slow-motion.mp4", "1240")],
)
def test_one_click_gives_the_known_speed(app, file, rpm):
    text = page_text(open_sample(app, "speed", file))
    assert f'<span class="digits">{rpm}</span>' in text
    assert "Optical flow" in text
    assert len(app.get("iframe")) == 1


def test_clip_that_is_too_slow_says_not_sure(app):
    text = page_text(open_sample(app, "speed", "exhaust-fan-30fps.mp4"))
    assert "Not sure" in text
    assert "50, 400, 500, 850, 950, 1300, 1400 RPM" in text
    assert "Only a settled speed can go on a job card" in text

    click(app, "Keep these speeds and read a second clip")
    assert "Now read a clip of the same machine" in page_text(app)


def test_video_from_the_camera_opens_like_an_upload(app, monkeypatch):
    recorded = iter([BytesIO((visit.SAMPLES / "ceiling-fan-60fps.mp4").read_bytes())])
    monkeypatch.setattr(widgets, "recorder", lambda say: next(recorded, None))
    text = page_text(app.run())
    assert app.session_state["page"] == "speed"
    assert "Filmed here" in text
    measure = next(button for button in app.button if button.label == "Measure speed")
    assert measure.disabled
    assert "Choose the kind of machine first" in text
    app.selectbox[0].set_value("top_ceiling").run()
    assert '<span class="digits">215</span>' in page_text(click(app, "Measure speed"))


def test_shaking_page_shows_the_movement(app):
    text = page_text(open_sample(app, "shaking", "motor-healthy.mp4"))
    assert '<span class="digits">0.44</span>' in text
    assert "once per turn (24.0 times a second)" in text
    assert "not a health report" in text


def test_clip_stays_open_from_speed_to_shaking(app):
    open_sample(app, "speed", "table-fan-slow-motion.mp4")
    click(app, "Measure shaking")
    assert app.session_state["page"] == "shaking"
    assert "Table fan" in page_text(app)
    assert "Measure movement" in [button.label for button in app.button]


def test_what_changed_works_with_one_click(app):
    open_page(app, "changed")
    text = page_text(click(app, "Show me with the sample motor"))
    assert "It shakes 1.9 times as much as before" in text
    assert "The speed is the same, 1440 RPM" in text
    assert "This says what changed, not why" in text


def test_what_changed_works_with_readings_kept_by_hand(app):
    open_sample(app, "shaking", "motor-later.mp4")
    click(app, "Use as before")
    assert app.session_state["page"] == "changed"
    click(app, "Measure a video")
    app.button(key="motor-healthy.mp4").click().run()
    click(app, "Use as now")
    assert "It shakes 48% less than before" in page_text(app)


def test_wrong_blade_count_is_caught(app):
    open_sample(app, "speed", "ceiling-fan-60fps.mp4")
    app.number_input(key="blades-ceiling-fan-60fps.mp4").set_value(4).run()
    click(app, "Measure speed")
    assert "You entered 4 blades, but the picture looks like 3" in page_text(app)


def test_accuracy_page_claims_nothing_before_a_real_test(app):
    text = page_text(open_page(app, "proof"))
    assert "Not measured on real machines yet" in text
    assert "<b>0 / 50</b>" in text
    assert "<b>0 / 6</b>" in text


def test_uploaded_generated_clip_is_recognised(tmp_path):
    drawn = write_clip(FanScene(duration_s=2), tmp_path / "drawn.mp4")
    clip = visit.open_upload(BytesIO(drawn.read_bytes()), "drawn.mp4")
    assert clip.kind == "generated"


def test_freeze_check_starts_at_the_speed_a_second_clip_settled():
    clip = visit.open_sample(next(one for one in visit.load_samples() if "exhaust" in one.file))
    setup = SpeedSetup(30, 4, clip.found_disc, 1500)
    inspection = inspect_speed(clip.source, clip.info, setup)
    page = widgets.freeze_page(Wording("en"), setup, inspection, 1300)
    shown = json.loads(re.search(r'id="clip">(.*?)</script>', page)[1])
    assert shown["rpm"] == pytest.approx(1300, abs=1)


def test_direction_buttons_shorten_the_list(app):
    open_sample(app, "speed", "exhaust-fan-30fps.mp4")
    app.button(key="direction_clockwise").click().run()
    one_way = page_text(app)
    app.selectbox(key="direction-exhaust-fan-30fps.mp4-True").set_value("direction_other").run()
    other_way = page_text(click(app, "Measure speed"))
    lists = [
        re.search(r"apart: ([\d, ]+) RPM", text)[1].split(", ") for text in (one_way, other_way)
    ]
    assert sorted(map(int, lists[0] + lists[1])) == [50, 400, 500, 850, 950, 1300, 1400]


def test_generated_clips_never_count_as_real(app):
    text = page_text(open_sample(app, "speed", "ceiling-fan-60fps.mp4"))
    assert "Only real videos count" in text
    assert "Add this test" not in [button.label for button in app.button]


def test_a_tachometer_reading_becomes_the_average_error(app, monkeypatch):
    monkeypatch.setattr(visit.LoadedClip, "kind", "recorded")
    open_sample(app, "speed", "ceiling-fan-60fps.mp4")
    form = "Machine name"
    next(field for field in app.text_input if field.label == form).set_value("Hall fan")
    next(field for field in app.number_input if "Real speed" in field.label).set_value(220.0)
    click(app, "Add this test")
    assert "off by 2.3%" in page_text(app)
    text = page_text(open_page(app, "proof"))
    assert "Average error 2.3%" in text
    assert "<b>1 / 50</b>" in text
    assert "Hall fan" in text


def test_hinglish_changes_the_whole_page(app):
    app.button_group(key="language").set_value("hi").run()
    text = page_text(open_sample(app, "speed", "ceiling-fan-60fps.mp4"))
    assert "Har jagah se ek second mein" in text
    assert "A blade passed" not in text


def test_sample_speeds_are_in_the_list_of_top_speeds():
    tops = {sample.top_rpm for sample in visit.load_samples()}
    assert tops <= set(clip_steps.TOP_SPEEDS.values())


@pytest.mark.parametrize(("width", "height"), [(480, 270), (270, 480), (360, 360)])
def test_boxes_of_an_upload_start_where_they_can_be_measured(width, height):
    picture = np.zeros((height, width, 3), np.uint8)
    clip = visit.LoadedClip("key", Path("x.mp4"), "x", None, picture, picture, None)
    disc = Disc(width / 2, height * 0.35, min(width, height) * 0.3)
    shapes = start_shapes(clip, SpeedSetup(240, 3, disc))
    body, still = area_from(shapes["body"]), area_from(shapes["still"])
    assert not body.overlaps(still)
    assert not body.touches_disc(disc)
    # The tracker needs 20 pixels of room at full size, which is 1.5 times this or more.
    for area in (body, still):
        assert min(area.x, width - area.x - area.width, height - area.y - area.height) >= 14
