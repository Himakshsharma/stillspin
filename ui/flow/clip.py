"""Choosing a clip and checking its details. Every page that measures starts here."""

import re
from collections.abc import Iterable
from dataclasses import replace

import streamlit as st

from stillspin.inspection import SpeedInspection, SpeedSetup
from stillspin.problems import ClipProblem
from stillspin.region import Disc
from stillspin.speed import MARKER_COLOURS, Verdict
from stillspin.video import MAX_FRAMES, MAX_UPLOAD_MB
from ui import parts, widgets
from ui.visit import LoadedClip, Sample, Visit, go_to, open_sample, open_upload
from ui.wording import Wording

TOP_SPEEDS = {"top_ceiling": 400.0, "top_table": 1500.0, "top_motor": 3000.0}
DIRECTIONS = {"direction_unknown": None, "direction_clockwise": True, "direction_other": False}
VIDEO_TYPES = ["mp4", "mov", "m4v"]


def choose(say: Wording, visit: Visit, samples: Iterable[Sample], page: str) -> None:
    """Offer an upload, the camera and samples. The clip then opens on `page`."""
    upload_side, sample_side = st.columns([1, 1], gap="large")
    with upload_side:
        st.subheader(say("upload"))
        upload = st.file_uploader(say("upload"), VIDEO_TYPES, label_visibility="collapsed")
        st.html(parts.small_print(say("upload_limits", megabytes=MAX_UPLOAD_MB, frames=MAX_FRAMES)))
        st.subheader(say("camera_heading"))
        st.write(say("camera_line"))
        recorded = widgets.recorder(say)
        with st.expander(say("safety_heading")):
            st.markdown(say("safety"))
    with sample_side:
        st.subheader(say("sample_heading"))
        with st.container(horizontal=True, gap="medium", key="samples"):
            for sample in samples:
                with st.container(width=150, horizontal_alignment="center"):
                    st.image(str(sample.path.with_suffix(".jpg")), width=120)
                    if st.button(sample.title, key=sample.file, width="stretch"):
                        visit.open_clip(open_sample(sample))
                        go_to(page)
                    st.html(parts.small_print(sample.detail))
        st.html(parts.small_print(say("sample_note")))
    try:
        with st.spinner(say("reading_clip")):
            if recorded is not None:
                visit.open_clip(open_upload(recorded, say("camera_clip")))
            elif upload is not None:
                if upload.size > MAX_UPLOAD_MB * 1024**2:
                    megabytes = upload.size / 1024**2
                    raise ClipProblem("upload_too_big", megabytes=megabytes, most=MAX_UPLOAD_MB)
                visit.open_clip(open_upload(upload, upload.name))
            else:
                return
    except ClipProblem as problem:
        st.html(parts.remark(say.reason(problem.reason)))
        return
    go_to(page)


def title_bar(say: Wording, visit: Visit, clip: LoadedClip) -> None:
    with st.container(horizontal=True, vertical_alignment="center"):
        detail = f"{clip.sample.detail}. {say(clip.kind)}." if clip.sample else say(clip.kind)
        st.html(parts.clip_line(clip.title, detail), width="stretch")
        if st.button(say("start_over")):
            visit.close_clip()
            st.rerun()


def first_check(say: Wording, visit: Visit, clip: LoadedClip) -> bool:
    """Ask for the details of an uploaded clip once. True when they are known."""
    if visit.setup is not None:
        return True
    if clip.sample is not None:
        # A sample comes with its details, so it can go straight to the answer.
        visit.setup = sample_setup(clip, clip.sample)
        return True
    st.subheader(say("settings_heading"))
    setup, pressed = settings(say, clip)
    if pressed:
        visit.setup = setup
        st.rerun()
    return False


def read_speed(say: Wording, visit: Visit, setup: SpeedSetup) -> SpeedInspection | None:
    try:
        with st.spinner(say("reading_clip")):
            return visit.speed(setup)
    except ClipProblem as problem:
        st.html(parts.remark(say.reason(problem.reason)))
        return None


def settled_rpm(inspection: SpeedInspection) -> float | None:
    result = inspection.result
    return result.rpm if result.verdict is Verdict.AGREED else None


def settings(
    say: Wording, clip: LoadedClip, known: SpeedSetup | None = None
) -> tuple[SpeedSetup, bool]:
    """The details as they are now, and whether the button was pressed."""
    picture_side, details_side = st.columns([1, 1], gap="large")
    with picture_side:
        disc = _fan_area(say, clip)
    with details_side:
        setup = replace(_details(say, clip, known), disc=disc)
        pressed = st.button(say("measure"), type="primary", width="stretch")
    return setup, pressed


def file_name(machine: str, taken_at: str) -> str:
    return re.sub(r"[^\w-]+", "-", f"{machine}-{taken_at[:10]}").strip("-")


def sample_setup(clip: LoadedClip, sample: Sample) -> SpeedSetup:
    return SpeedSetup(
        float(sample.capture_fps), sample.blades, _start_disc(clip), float(sample.top_rpm)
    )


def _start_disc(clip: LoadedClip) -> Disc:
    height, width = clip.picture.shape[:2]
    found = clip.found_disc or Disc(width / 2, height / 2, min(width, height) / 3)
    # Rounded as the browser sends it back, so that nothing seems to have changed.
    return widgets.disc_from(widgets.disc_shape(found))


def _fan_area(say: Wording, clip: LoadedClip) -> Disc:
    if clip.found_disc is None:
        st.html(parts.remark(say("area_not_found")))
    st.write(say("area_help"))
    start = widgets.disc_shape(_start_disc(clip))
    shapes = widgets.placer(say, clip.picture, {"disc": start}, key=f"fan-{clip.key}")
    return widgets.disc_from(shapes["disc"])


def _details(say: Wording, clip: LoadedClip, known: SpeedSetup | None) -> SpeedSetup:
    info = clip.info
    blades = st.number_input(
        say("blades"),
        1,
        24,
        known.blades if known else clip.found_blades or 3,
        key=f"blades-{clip.key}",
    )
    if clip.found_blades:
        st.html(parts.small_print(say("blades_found", count=clip.found_blades)))
    top_rpm = _top_speed(say, clip, known)
    direction = st.selectbox(
        say("direction"),
        list(DIRECTIONS),
        index=list(DIRECTIONS.values()).index(known.clockwise if known else None),
        format_func=say,
        help=say("direction_help"),
        # The answer page can set the direction too, and this box must then follow.
        key=f"direction-{clip.key}-{known and known.clockwise}",
    )
    capture_fps = st.number_input(
        say("capture_fps"),
        min_value=10.0,
        max_value=2000.0,
        value=float(known.capture_fps if known else round(info.likely_capture_fps, 2)),
        help=say("capture_fps_help"),
        key=f"fps-{clip.key}",
    )
    if info.tagged_capture_fps:
        note = say("details_tagged", tagged_fps=info.tagged_capture_fps)
    else:
        note = say("details_untagged", playback_fps=info.playback_fps)
    if info.dropped_frames:
        note += " " + say("details_dropped", dropped=info.dropped_frames)
    st.html(parts.small_print(note))

    marker_colour = None
    if st.checkbox(say("count_marker"), key=f"marker-{clip.key}"):
        marker_colour = st.selectbox(
            say("marker_colour"),
            list(MARKER_COLOURS),
            format_func=lambda colour: say(f"colour_{colour}"),
        )
    # The disc comes from the picture beside these fields.
    return SpeedSetup(
        capture_fps, int(blades), Disc(0, 0, 1), top_rpm, marker_colour, DIRECTIONS[direction]
    )


def _top_speed(say: Wording, clip: LoadedClip, known: SpeedSetup | None) -> float | None:
    choices = [*TOP_SPEEDS, "top_other", "top_unknown"]
    start = "top_unknown"
    if known and known.top_rpm:
        start = next(
            (name for name, rpm in TOP_SPEEDS.items() if rpm == known.top_rpm), "top_other"
        )
    choice = st.selectbox(
        say("top_speed"),
        choices,
        index=choices.index(start),
        format_func=say,
        help=say("top_speed_help"),
        key=f"top-{clip.key}",
    )
    if choice == "top_other":
        value = int(known.top_rpm) if known and known.top_rpm else 1000
        return float(st.number_input(say("top_value"), 10, 100_000, value, step=50))
    return TOP_SPEEDS.get(choice)
