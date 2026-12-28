"""Page 2: how much does the body shake?"""

import math

import streamlit as st

from stillspin.inspection import SpeedSetup, inspect_vibration
from stillspin.problems import ClipProblem
from stillspin.vibration import VibrationReading
from ui import parts, widgets
from ui.flow import clip as clip_steps
from ui.flow.keep import keep_reading
from ui.visit import LoadedClip, Visit, load_samples
from ui.wording import Wording

# Where the boxes start on an uploaded clip: left, top and height as shares of the picture.
BODY_START = (0.42, 0.78, 0.12)
STILL_START = (0.07, 0.78, 0.12)
# On a portrait video a box as wide as twice its height would run into the other one.
WIDEST_BOX = 0.3


def show(say: Wording, visit: Visit) -> None:
    clip = visit.clip
    if clip is None:
        st.html(f'<h1 class="question">{say("home_shaking")}</h1>')
        st.html(f'<p class="lead">{say("shaking_lead")}</p>')
        return
    clip_steps.title_bar(say, visit, clip)
    if not clip_steps.first_check(say, visit, clip) or visit.setup is None:
        return
    inspection = clip_steps.read_speed(say, visit, visit.setup)
    if inspection is None:
        return
    rpm = clip_steps.settled_rpm(inspection)
    sample = clip.sample
    # The motor samples come with their boxes, so they do not wait for a click.
    if visit.vibration is None and sample is not None and sample.body and sample.still:
        _measure(say, visit, clip, visit.setup, start_shapes(clip, visit.setup), 0.0, rpm)
    if visit.vibration is None:
        st.html(f'<p class="lead">{say("body_help")}</p>')
    else:
        _answer(say, visit, clip, visit.vibration)


def below(say: Wording, visit: Visit) -> None:
    clip, setup = visit.clip, visit.setup
    if clip is None:
        clip_steps.choose(
            say, visit, [one for one in load_samples() if one.body is not None], "shaking"
        )
        return
    if setup is None:
        return
    inspection = clip_steps.read_speed(say, visit, setup)
    if inspection is None:
        return
    rpm = clip_steps.settled_rpm(inspection)
    if visit.vibration is None:
        _place_and_measure(say, visit, clip, setup, rpm, inspection.result.steady_part_s)
        return
    detail_tab, keep_tab, place_tab = st.tabs(
        [say("tab_detail"), say("tab_keep"), say("tab_boxes")]
    )
    with detail_tab:
        _details(say, visit.vibration, visit.vibration_mm_per_px)
    with keep_tab:
        keep_reading(say, visit, clip, setup, inspection.result, rpm)
    with place_tab:
        st.write(say("body_help"))
        _place_and_measure(say, visit, clip, setup, rpm, inspection.result.steady_part_s)


def _answer(say: Wording, visit: Visit, clip: LoadedClip, reading: VibrationReading) -> None:
    turning = reading.lines[0] if reading.lines else None
    mm_per_px = visit.vibration_mm_per_px
    if turning and turning.measurable:
        size_px, line = turning.amplitude_px, say("body_found", freq_hz=turning.freq_hz)
    elif reading.anything_measurable and reading.has_background:
        freq_hz, size_px = reading.strongest
        line = say("body_found_other", freq_hz=freq_hz)
    else:
        size_px = None
        floor_px = turning.floor_px if turning else float(reading.floor_px.max())
        line = say("body_nothing", amount=parts.amount(say, floor_px, mm_per_px))
    words_side, picture_side = st.columns([4, 7], gap="large")
    with words_side:
        st.html(parts.movement_answer(say, size_px, mm_per_px, line, say("shaking_not_verdict")))
        if not reading.has_background:
            st.html(parts.small_print(say("no_background_note")))
    with picture_side:
        if visit.vibration_body is not None:
            widgets.magnifier(say, clip, visit.vibration_body, reading)


def _place_and_measure(
    say: Wording,
    visit: Visit,
    clip: LoadedClip,
    setup: SpeedSetup,
    rpm: float | None,
    part_s: tuple[float, float] | None,
) -> None:
    picture_side, words_side = st.columns([3, 2], gap="large")
    start = start_shapes(clip, setup)
    with words_side:
        plain = clip.places is not None and clip.places.still is None
        if plain:
            st.write(say("plain_ceiling_help"))
        if st.checkbox(say("no_background"), value=plain):
            del start["still"]
        pressed = st.button(say("measure_body"), type="primary", width="stretch")
        length_mm = 0.0
        if st.checkbox(say("scale_use")):
            st.write(say("scale_help"))
            length_mm = st.number_input(say("scale_mm"), 1.0, 10_000.0, 100.0)
            height, width = clip.picture.shape[:2]
            level = 0.93 * height
            start["ruler"] = {"x1": 0.4 * width, "y1": level, "x2": 0.6 * width, "y2": level}
    with picture_side:
        shapes = widgets.placer(say, clip.picture, start, key=f"boxes-{clip.key}", fixed_disc=True)
    if pressed:
        with words_side:
            done = _measure(say, visit, clip, setup, shapes, length_mm, rpm, part_s)
        if done:
            st.rerun()


def _measure(
    say: Wording,
    visit: Visit,
    clip: LoadedClip,
    setup: SpeedSetup,
    shapes: widgets.Shapes,
    length_mm: float,
    rpm: float | None,
    part_s: tuple[float, float] | None = None,
) -> bool:
    height, width = clip.picture.shape[:2]
    body = widgets.area_from(shapes["body"])
    still = widgets.area_from(shapes["still"]) if "still" in shapes else None
    try:
        for name, area in (("body", body), ("still", still)):
            if area is not None and not area.fits(width, height):
                raise ClipProblem(f"{name}_near_edge")
        with st.spinner(say("reading_clip")):
            reading = inspect_vibration(clip.source, clip.info, setup, body, still, rpm, part_s)
    except ClipProblem as problem:
        st.html(parts.remark(say.reason(problem.reason)))
        return False
    visit.vibration, visit.vibration_body, visit.vibration_mm_per_px = reading, body, None
    ruler = shapes.get("ruler")
    if ruler is not None:
        length_px = math.hypot(ruler["x2"] - ruler["x1"], ruler["y2"] - ruler["y1"])
        if length_px > 1:
            visit.vibration_mm_per_px = length_mm * clip.info.analysis_scale / length_px
    return True


def _details(say: Wording, reading: VibrationReading, mm_per_px: float | None) -> None:
    if reading.lines:
        st.html(parts.movement_table(say, reading.lines, mm_per_px))
    else:
        st.write(say("body_no_speed"))
    scale = mm_per_px or 1.0
    unit = "mm" if mm_per_px else say("pixels")
    marks = [
        (line.freq_hz, line.amplitude_px * scale, f"{line.multiple}×")
        for line in reading.lines
        if line.measurable
    ]
    st.subheader(say("spectrum_chart"))
    st.altair_chart(
        parts.chart(
            parts.thin_out(reading.freqs_hz, reading.amplitude_px * scale),
            say("hertz"),
            unit,
            marks,
            parts.thin_out(reading.freqs_hz, reading.floor_px * scale),
            say("noise_floor"),
        ),
        width="stretch",
    )
    if reading.has_background:
        st.html(parts.small_print(say("camera_note", moved_px=reading.camera_range_px)))
    st.html(parts.small_print(say("body_compression")))


def start_shapes(clip: LoadedClip, setup: SpeedSetup) -> widgets.Shapes:
    sample = clip.sample
    if clip.places is not None:
        still = clip.places.still
        return {
            "disc": widgets.disc_shape(setup.disc),
            "body": widgets.area_shape(clip.places.hub),
            "still": widgets.area_shape(still) if still else _box(STILL_START, clip),
        }
    return {
        "disc": widgets.disc_shape(setup.disc),
        "body": _box((sample and sample.body) or BODY_START, clip),
        "still": _box((sample and sample.still) or STILL_START, clip),
    }


def _box(shares: tuple[float, float, float], clip: LoadedClip) -> dict[str, float]:
    height, width = clip.picture.shape[:2]
    left, top, size = shares
    return {
        "x": left * width,
        "y": top * height,
        "side": min(size * height, WIDEST_BOX * width / 2),
    }
