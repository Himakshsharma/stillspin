"""Drive the real app through Streamlit's own test tool."""

import pytest
from streamlit.testing.v1 import AppTest


@pytest.fixture
def app(monkeypatch, tmp_path):
    monkeypatch.setenv("STILLSPIN_LOG", str(tmp_path / "log.sqlite"))
    return AppTest.from_file("../streamlit_app.py", default_timeout=60).run()


def click(app: AppTest, label: str) -> AppTest:
    button = next(button for button in app.button if button.label == label)
    return button.click().run()


def page_text(app: AppTest) -> str:
    assert not app.exception
    pieces = [element.value for element in app.markdown]
    pieces += [element.proto.body for element in app.get("html")]
    return "\n".join(pieces)


def open_sample(app: AppTest, file: str) -> AppTest:
    return app.button(key=file).click().run()


def test_first_screen_offers_samples_and_the_safety_note(app):
    text = page_text(app)
    assert text.count("Generated clip") == 5
    assert "says so when it is not sure" in text
    assert "Never reach towards a running machine" in text


@pytest.mark.parametrize(
    ("file", "rpm"),
    [("ceiling-fan-60fps.mp4", "215"), ("table-fan-slow-motion.mp4", "1240")],
)
def test_one_click_gives_the_known_speed(app, file, rpm):
    text = page_text(open_sample(app, file))
    assert f'<span class="digits">{rpm}</span>' in text
    assert len(app.get("iframe")) == 1


def test_clip_that_is_too_slow_says_not_sure(app):
    open_sample(app, "exhaust-fan-30fps.mp4")
    text = page_text(app)
    assert "Not sure" in text
    assert "50, 400, 500, 850, 950, 1300 RPM" in text
    assert "Only a settled speed can go on a job card" in text

    click(app, "Keep these speeds and read a second clip")
    assert "Now read a clip of the same machine" in page_text(app)


def test_save_a_reading_and_compare_the_next_one(app):
    open_sample(app, "motor-healthy.mp4")
    assert "at the rotation frequency (24.0 Hz)" in page_text(app)
    click(app, "Add to the log")
    click(app, "Choose another clip")
    open_sample(app, "motor-later.mp4")
    text = page_text(app)
    assert "Movement at the rotation frequency is 1.9 times the earlier reading" in text
    # The third multiple is only compression residue in both clips.
    assert "3× rotation" in text
    assert "at 3× rotation" not in text
    assert "This says what changed, not why" in text


def test_wrong_blade_count_is_caught(app):
    open_sample(app, "ceiling-fan-60fps.mp4")
    app.number_input(key="blades-ceiling-fan-60fps.mp4").set_value(4).run()
    assert "clip settings have changed" in page_text(app)
    click(app, "Measure speed")
    assert "You entered 4 blades, but the picture looks like 3" in page_text(app)


def test_hinglish_changes_the_whole_page(app):
    app.button_group(key="language").set_value("hi").run()
    open_sample(app, "ceiling-fan-60fps.mp4")
    text = page_text(app)
    assert "Har jagah se ek second mein" in text
    assert "A blade passed" not in text
