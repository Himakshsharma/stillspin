"""The inspection sheet, from top to bottom."""

import re
from dataclasses import replace
from datetime import datetime
from zoneinfo import ZoneInfo

import streamlit as st

from stillspin.inspection import SpeedInspection, SpeedSetup, inspect_vibration
from stillspin.jobcard import Comparison, JobCard, SavedLine, compare
from stillspin.problems import ClipProblem
from stillspin.region import Area, Disc
from stillspin.speed import MARKER_COLOURS, SpeedResult, Verdict
from stillspin.speed.aliasing import PossibleSpeed, in_both, needed_fps
from stillspin.vibration import VibrationReading
from stillspin.video import MAX_FRAMES, MAX_UPLOAD_MB
from ui import parts
from ui.freeze_view import freeze_page
from ui.print_sheet import printable_sheet
from ui.visit import (
    KeptSpeeds,
    LoadedClip,
    Visit,
    load_samples,
    new_visit,
    open_sample,
    open_upload,
)
from ui.wording import LANGUAGES, Wording

TOP_SPEEDS = {"top_ceiling": 400.0, "top_table": 1500.0, "top_motor": 3000.0}
# Two clips must differ by at least this much in frame rate to rule anything out.
DIFFERENT_RATE_SHARE = 0.05


def main() -> None:
    st.set_page_config(page_title="Stillspin", page_icon="samples/icon.png", layout="centered")
    st.html(parts.stylesheet())
    if "visit" not in st.session_state:
        st.session_state.visit = new_visit()
    visit: Visit = st.session_state.visit

    head = st.empty()
    language = st.segmented_control(
        "Language / Bhasha",
        list(LANGUAGES),
        format_func=LANGUAGES.__getitem__,
        default="en",
        required=True,
        key="language",
    )
    say = Wording(language)
    head.html(parts.sheet_head(say, _now().strftime("%d %b %Y")))

    if visit.clip is None:
        choose_clip(say, visit)
    else:
        inspect_clip(say, visit, visit.clip)
    st.html(parts.small_print(say("disclaimer")))


def choose_clip(say: Wording, visit: Visit) -> None:
    st.html(parts.step(1, say("step_clip")))
    if visit.kept:
        st.html(
            parts.remark(
                say("kept_waiting", fps=visit.kept.fps, speeds=_speed_list(visit.kept.possible))
            )
        )
        if st.button(say("kept_clear")):
            visit.kept = None
            st.rerun()
    st.write(say("intro"))

    st.markdown(f"##### {say('sample_heading')}")
    rows = st.container(gap=None, key="samples")
    for sample in load_samples():
        with rows.container(horizontal=True, vertical_alignment="center", border=True):
            st.image(str(sample.path.with_suffix(".jpg")), width=76)
            st.html(parts.clip_line(sample.title, sample.detail, say(sample.kind)), width="stretch")
            if st.button(say("sample_button"), key=sample.file):
                visit.open_clip(open_sample(sample))
                st.rerun()

    st.markdown(f"##### {say('upload')}")
    with st.expander(say("safety_heading"), expanded=True):
        st.markdown(say("safety"))
    st.html(parts.small_print(say("upload_limits", megabytes=MAX_UPLOAD_MB, frames=MAX_FRAMES)))
    upload = st.file_uploader(say("upload"), ["mp4", "mov", "m4v"], label_visibility="collapsed")
    if upload is None:
        return
    try:
        if upload.size > MAX_UPLOAD_MB * 1024**2:
            raise ClipProblem("upload_too_big", megabytes=upload.size / 1024**2, most=MAX_UPLOAD_MB)
        with st.spinner(say("reading_clip")):
            visit.open_clip(open_upload(upload, upload.name))
    except ClipProblem as problem:
        st.html(parts.remark(say.reason(problem.reason)))
        return
    st.rerun()


def inspect_clip(say: Wording, visit: Visit, clip: LoadedClip) -> None:
    st.html(parts.step(1, say("step_clip")))
    with st.container(horizontal=True, vertical_alignment="center"):
        detail = clip.sample.detail if clip.sample else ""
        st.html(parts.clip_line(clip.title, detail, say(clip.kind)), width="stretch")
        if st.button(say("start_over")):
            visit.close_clip()
            st.rerun()

    setup = clip_details(say, clip)
    setup = replace(setup, disc=fan_area(say, clip))
    pressed = st.button(say("measure"), type="primary", width="stretch")
    # A sample comes with its details filled in, so it can go straight to the answer.
    if pressed or (clip.sample and visit.setup is None):
        visit.setup = setup
        visit.forget_vibration()
    if visit.setup is None:
        return
    if visit.setup != setup:
        st.html(parts.remark(say("settings_changed")))

    try:
        with st.spinner(say("reading_clip")):
            inspection = visit.speed(visit.setup)
    except ClipProblem as problem:
        st.html(parts.remark(say.reason(problem.reason)))
        return
    settled_rpm = speed_section(say, visit, clip, visit.setup, inspection)
    freeze_section(say, inspection)
    body_section(say, visit, clip, visit.setup, settled_rpm)
    card_section(say, visit, clip, visit.setup, inspection.result, settled_rpm)


def clip_details(say: Wording, clip: LoadedClip) -> SpeedSetup:
    st.html(parts.step(2, say("step_details")))
    info, sample = clip.info, clip.sample
    with st.expander(say("details_found", **_clip_numbers(clip)), expanded=sample is None):
        tagged_fps = info.tagged_capture_fps
        if tagged_fps:
            st.write(say("details_tagged", tagged_fps=tagged_fps))
        else:
            st.write(say("details_untagged"))
        if info.dropped_frames:
            st.write(say("details_dropped", dropped=info.dropped_frames))
        capture_fps = st.number_input(
            say("capture_fps"),
            min_value=10.0,
            max_value=2000.0,
            value=float(sample.capture_fps if sample else round(info.likely_capture_fps, 2)),
            help=say("capture_fps_help"),
            key=f"fps-{clip.key}",
        )
        count_by = st.radio(
            say("count_by"), ["count_blades", "count_marker"], format_func=say, horizontal=True
        )
        marker_colour = None
        if count_by == "count_marker":
            marker_colour = st.selectbox(
                say("marker_colour"),
                list(MARKER_COLOURS),
                format_func=lambda colour: say(f"colour_{colour}"),
            )
        blades = st.number_input(
            say("blades"), 1, 24, sample.blades if sample else 3, key=f"blades-{clip.key}"
        )
        top_rpm = top_speed(say, clip)
    # The disc comes from the next section.
    return SpeedSetup(capture_fps, int(blades), Disc(0, 0, 1), top_rpm, marker_colour)


def top_speed(say: Wording, clip: LoadedClip) -> float | None:
    choices = [*TOP_SPEEDS, "top_other", "top_unknown"]
    start = choices.index("top_unknown")
    if clip.sample:
        start = list(TOP_SPEEDS.values()).index(clip.sample.top_rpm)
    choice = st.selectbox(
        say("top_speed"),
        choices,
        index=start,
        format_func=say,
        help=say("top_speed_help"),
        key=f"top-{clip.key}",
    )
    if choice == "top_other":
        return float(st.number_input(say("top_value"), 10, 100_000, 1000, step=50))
    return TOP_SPEEDS.get(choice)


def fan_area(say: Wording, clip: LoadedClip) -> Disc:
    st.html(parts.step(3, say("step_area")))
    height, width = clip.picture.shape[:2]
    start = clip.found_disc or Disc(width / 2, height / 2, min(width, height) / 3)
    if clip.found_disc is None:
        st.html(parts.remark(say("area_not_found")))
    # The circle on a sample is already checked, so the answer can move up the page.
    with st.expander(say("area_help"), expanded=clip.sample is None):
        picture_side, control_side = st.columns([1, 1])

    def slider(name: str, low: float, high: float, value: float, tip: str | None = None) -> float:
        value = min(max(round(value, 1), low), high)
        return control_side.slider(
            say(name), low, high, value, 0.5, key=f"{name}-{clip.key}", help=tip
        )

    disc = Disc(
        cx=slider("centre_x", 0.0, 100.0, 100 * start.cx / width) * width / 100,
        cy=slider("centre_y", 0.0, 100.0, 100 * start.cy / height) * height / 100,
        radius=slider("radius", 5.0, 90.0, 100 * start.radius / width) * width / 100,
        squash=slider("squash", 30.0, 100.0, 100 * start.squash, say("squash_help")) / 100,
        tilt_deg=slider("tilt", 0.0, 180.0, start.tilt_deg),
    )
    picture_side.image(parts.draw_disc(clip.picture, disc), channels="BGR", width="stretch")
    return disc


def speed_section(
    say: Wording, visit: Visit, clip: LoadedClip, setup: SpeedSetup, inspection: SpeedInspection
) -> float | None:
    """Show the result and return the speed, or None while it is not settled."""
    result = inspection.result
    marker_mode = setup.marker_colour is not None
    repeats = 1 if marker_mode else setup.blades
    settled_rpm = result.rpm if result.verdict is Verdict.AGREED else None
    kept_remark = ""
    if visit.kept and visit.kept.clip_key != clip.key and result.possible:
        settled_rpm, kept_remark = second_clip(say, visit.kept, result)

    st.html(parts.step(4, say("step_speed")))
    st.html(parts.rating_plate(say, result, setup.blades, marker_mode, settled_rpm))
    if kept_remark:
        st.html(parts.remark(kept_remark))
    if settled_rpm is not None:
        sentence = "speed_sentence_mark" if marker_mode else "speed_sentence"
        passes_hz = settled_rpm / 60 * repeats
        st.write(say(sentence, passes_hz=passes_hz, blades=setup.blades, rpm=settled_rpm))
        st.html(parts.small_print(say("uncertainty_sentence")))
    elif result.verdict is Verdict.NOT_SURE:
        sentences = list(dict.fromkeys(say.reason(reason) for reason in result.reasons))
        st.html(parts.remark(*sentences))
    elif not kept_remark:
        several_speeds(say, visit, clip, setup, result, repeats)

    st.html(parts.methods_table(say, result))
    if result.rpm is not None:
        pass_s = 60 / result.rpm / repeats
        mark = parts.Mark(pass_s, say("one_pass", ms=1000 * pass_s), ruled=True)
        # While several speeds fit, the time of one pass is not known either.
        marks = [mark] if settled_rpm == result.rpm else []
        st.html(
            parts.strip_chart(say("trace_chart"), inspection.trace, say("seconds"), marks=marks)
        )
    return settled_rpm


def several_speeds(
    say: Wording,
    visit: Visit,
    clip: LoadedClip,
    setup: SpeedSetup,
    result: SpeedResult,
    repeats: int,
) -> None:
    speeds = _speed_list(result.possible)
    if setup.top_rpm is None:
        sentence = say("several_no_top", fps=result.fps, speeds=speeds)
    else:
        sentence = say(
            "several_sentence",
            fps=result.fps,
            speeds=speeds,
            needed_fps=needed_fps(setup.top_rpm, repeats),
        )
    st.html(parts.remark(sentence, heading=say("several_heading", count=len(result.possible))))
    if st.button(say("keep_for_second")):
        visit.kept = KeptSpeeds(clip.key, result.fps, result.possible)
        visit.close_clip()
        st.rerun()


def second_clip(say: Wording, kept: KeptSpeeds, result: SpeedResult) -> tuple[float | None, str]:
    alone = result.rpm if result.verdict is Verdict.AGREED else None
    if abs(result.fps - kept.fps) < DIFFERENT_RATE_SHARE * kept.fps:
        return alone, say("kept_same_rate")
    shared = in_both(result.possible, kept.possible)
    if not shared:
        return None, say("kept_none")
    if len(shared) == 1:
        return shared[0].rpm, say("kept_settled", rpm=shared[0].rpm)
    return None, say("kept_several", speeds=_speed_list(shared))


def freeze_section(say: Wording, inspection: SpeedInspection) -> None:
    page = freeze_page(say, inspection)
    if page is None:
        return
    st.html(parts.step(5, say("step_freeze")))
    st.write(say("freeze_help"))
    st.iframe(page)
    st.html(parts.small_print(say("freeze_limit")))


def body_section(
    say: Wording, visit: Visit, clip: LoadedClip, setup: SpeedSetup, rpm: float | None
) -> None:
    st.html(parts.step(6, say("step_body")))
    st.write(say("body_help"))
    height, width = clip.picture.shape[:2]
    picture_side, control_side = st.columns([1, 1])
    with control_side:
        sample = clip.sample
        body = _place_box(say, clip, "body_box", (sample and sample.body) or (0.4, 0.8, 0.12))
        still = _place_box(say, clip, "still_box", (sample and sample.still) or (0.03, 0.8, 0.12))
        ruler, length_mm = _place_ruler(say, width, height)
    areas = {say("body_box"): body, say("still_box"): still}
    picture_side.image(
        parts.draw_areas(clip.picture, setup.disc, areas, ruler), channels="BGR", width="stretch"
    )

    placement = (body, still, ruler, length_mm, rpm)
    if visit.vibration_placement != placement:
        visit.forget_vibration()

    # The motor samples exist to show this section, so they do not wait for a click.
    ready = sample is not None and sample.body is not None and visit.vibration is None
    if st.button(say("measure_body"), type="primary", width="stretch") or ready:
        try:
            for name, area in (("body", body), ("still", still)):
                if not area.fits(width, height):
                    raise ClipProblem(f"{name}_near_edge")
            with st.spinner(say("reading_clip")):
                visit.vibration = inspect_vibration(clip.source, clip.info, setup, body, still, rpm)
        except ClipProblem as problem:
            st.html(parts.remark(say.reason(problem.reason)))
            return
        if ruler is not None:
            ruler_px = (ruler[1] - ruler[0]) / clip.info.analysis_scale
            visit.vibration_mm_per_px = length_mm / ruler_px
        visit.vibration_placement = placement
    if visit.vibration is not None:
        show_vibration(say, visit.vibration, visit.vibration_mm_per_px)


def show_vibration(say: Wording, reading: VibrationReading, mm_per_px: float | None) -> None:
    turning = reading.lines[0] if reading.lines else None
    if turning and turning.measurable:
        size = parts.amount(say, turning.amplitude_px, mm_per_px)
        found = say("body_found", amount=size, freq_hz=turning.freq_hz)
    elif reading.anything_measurable:
        freq_hz, size_px = reading.strongest
        size = parts.amount(say, size_px, mm_per_px)
        found = say("body_found_other", amount=size, freq_hz=freq_hz)
    else:
        floor_px = turning.floor_px if turning else float(reading.floor_px.max())
        found = say("body_nothing", amount=parts.amount(say, floor_px, mm_per_px))
    st.html(parts.remark(found))
    if reading.lines:
        st.html(parts.movement_table(say, reading.lines, mm_per_px))
    else:
        st.write(say("body_no_speed"))

    scale = mm_per_px or 1.0
    unit = "mm" if mm_per_px else say("pixels")
    marks = [
        parts.Mark(line.freq_hz, f"{line.multiple}×", line.amplitude_px * scale)
        for line in reading.lines
        if line.measurable
    ]
    st.html(
        parts.strip_chart(
            say("spectrum_chart"),
            parts.thin_out(reading.freqs_hz, reading.amplitude_px * scale),
            say("hertz"),
            unit,
            marks,
            parts.thin_out(reading.freqs_hz, reading.floor_px * scale),
            say("noise_floor"),
        )
    )
    # Half a second is enough to see the shape of the movement.
    shown = reading.times_s <= 0.5
    points = zip(reading.times_s[shown], reading.shift_px[shown, 0] * scale, strict=True)
    st.html(
        parts.strip_chart(
            say("movement_chart"), [(float(x), float(y)) for x, y in points], say("seconds"), unit
        )
    )
    st.html(parts.small_print(say("camera_note", moved_px=reading.camera_range_px)))
    st.html(parts.small_print(say("body_compression")))


def card_section(
    say: Wording,
    visit: Visit,
    clip: LoadedClip,
    setup: SpeedSetup,
    result: SpeedResult,
    rpm: float | None,
) -> None:
    st.html(parts.step(7, say("step_card")))
    if rpm is None:
        st.write(say("card_unsettled"))
        return
    machine = st.text_input(
        say("card_machine"),
        clip.sample.machine if clip.sample else "",
        max_chars=80,
        help=say("card_machine_help"),
        key=f"machine-{clip.key}",
    ).strip()
    notes = st.text_area(say("card_notes"), max_chars=2000, key=f"notes-{clip.key}")
    if visit.log_path is None:
        st.html(parts.small_print(say("log_session")))
    else:
        st.html(parts.small_print(say("log_local", path=visit.log_path)))
    if not machine:
        st.write(say("card_name_missing"))
        return

    card = make_card(visit, clip, setup, result, rpm, machine, notes)
    file_name = re.sub(r"[^\w-]+", "-", f"{machine}-{card.taken_at[:10]}").strip("-")
    with st.container(horizontal=True):
        if st.button(say("card_save"), type="primary"):
            visit.log.add(card)
            st.toast(say("card_saved"))
        st.download_button(
            say("card_download"), card.to_json(), f"{file_name}.json", "application/json"
        )
        st.download_button(
            say("card_print"), printable_sheet(say, card), f"{file_name}.html", "text/html"
        )
    compare_section(say, visit, card)


def make_card(
    visit: Visit,
    clip: LoadedClip,
    setup: SpeedSetup,
    result: SpeedResult,
    rpm: float,
    machine: str,
    notes: str,
) -> JobCard:
    reading = visit.vibration
    lines, spectrum = [], []
    if reading is not None:
        lines = [
            SavedLine(line.multiple, line.freq_hz, line.amplitude_px, line.floor_px)
            for line in reading.lines
        ]
        spectrum = [
            (round(freq_hz, 2), round(size_px, 4))
            for freq_hz, size_px in parts.thin_out(reading.freqs_hz, reading.amplitude_px, 150)
        ]
    return JobCard(
        machine=machine,
        taken_at=_now().replace(tzinfo=None).isoformat(timespec="minutes"),
        capture_fps=result.fps,
        blades=setup.blades,
        rpm=rpm,
        uncertainty_rpm=result.uncertainty_rpm or 0.0,
        fan_radius_px=setup.disc.radius / clip.info.analysis_scale,
        squash=setup.disc.squash,
        clip_kind=clip.kind,
        mm_per_px=visit.vibration_mm_per_px,
        lines=lines,
        spectrum=spectrum,
        notes=notes,
    )


def compare_section(say: Wording, visit: Visit, card: JobCard) -> None:
    st.markdown(f"##### {say('log_heading')}")
    earlier = visit.log.readings(card.machine)
    loaded = st.file_uploader(say("card_load"), ["json"])
    if loaded is not None:
        try:
            earlier.insert(0, JobCard.from_json(loaded.getvalue().decode("utf-8", "replace")))
        except ClipProblem as problem:
            st.html(parts.remark(say.reason(problem.reason)))
    if not earlier:
        st.write(say("log_empty"))
        return
    chosen = st.selectbox(
        say("compare_with"),
        range(len(earlier)),
        format_func=lambda index: (
            f"{earlier[index].taken_at.replace('T', ' ')}, {earlier[index].rpm:.0f} RPM"
        ),
    )
    try:
        comparison = compare(earlier[chosen], card)
    except ClipProblem as problem:
        st.html(parts.remark(say.reason(problem.reason)))
        return
    if comparison.warnings:
        reasons = [say.reason(reason) for reason in comparison.warnings]
        st.html(parts.remark(*reasons, heading=say("compare_unfair")))
    sentences = comparison_sentences(say, earlier[chosen], card, comparison)
    st.html(parts.remark(*sentences, say("compare_verdict")))


def comparison_sentences(
    say: Wording, earlier: JobCard, now: JobCard, comparison: Comparison
) -> list[str]:
    margin = max(1.0, earlier.uncertainty_rpm + now.uncertainty_rpm)
    if abs(comparison.rpm_change) <= margin:
        sentences = [say("compare_speed_same", change=margin)]
    else:
        sentences = [say("compare_speed_changed", before=earlier.rpm, now=now.rpm)]
    if not comparison.changes:
        sentences.append(say("compare_no_body"))
    for change in comparison.changes:
        if change.ratio is not None and change.multiple == 1:
            sentences.append(say("compare_ratio_rotation", ratio=change.ratio))
        elif change.ratio is not None:
            sentences.append(
                say("compare_ratio_multiple", multiple=change.multiple, ratio=change.ratio)
            )
        elif change.is_measurable:
            sentences.append(say("compare_new", multiple=change.multiple))
        elif change.was_measurable:
            sentences.append(say("compare_gone", multiple=change.multiple))
    return sentences


def _place_box(
    say: Wording, clip: LoadedClip, name: str, start: tuple[float, float, float]
) -> Area:
    height, width = clip.picture.shape[:2]
    left, top, size = (100 * share for share in start)
    with st.expander(say(name), expanded=clip.sample is None):
        left = st.slider(say("box_x"), 0.0, 100.0, left, 0.5, key=f"{name}-x-{clip.key}")
        top = st.slider(say("box_y"), 0.0, 100.0, top, 0.5, key=f"{name}-y-{clip.key}")
        size = st.slider(say("box_size"), 4.0, 40.0, size, 0.5, key=f"{name}-size-{clip.key}")
    side = size / 100 * height
    return Area(left / 100 * width, top / 100 * height, 2 * side, side)


def _place_ruler(
    say: Wording, width: int, height: int
) -> tuple[tuple[float, float, float] | None, float]:
    """A horizontal line over something of known length: left, right and height in pixels."""
    if not st.checkbox(say("scale_use"), help=say("scale_help")):
        return None, 0.0
    left, right = st.slider(
        f"{say('scale_left')} / {say('scale_right')}", 0.0, 100.0, (40.0, 60.0), 0.5
    )
    level = st.slider(say("scale_height"), 0.0, 100.0, 90.0, 0.5)
    length_mm = st.number_input(say("scale_mm"), 1.0, 10_000.0, 100.0)
    if right - left < 1:
        return None, 0.0
    return (left / 100 * width, right / 100 * width, level / 100 * height), length_mm


def _clip_numbers(clip: LoadedClip) -> dict[str, float]:
    info = clip.info
    return {
        "playback_fps": info.playback_fps,
        "frames": info.frame_count,
        "playback_s": info.playback_s,
    }


def _speed_list(speeds: list[PossibleSpeed]) -> str:
    return ", ".join(f"{speed.rpm:.0f}" for speed in speeds) + " RPM"


def _now() -> datetime:
    # The server may be in another country. The browser knows the visitor's time zone.
    zone = st.context.timezone
    return datetime.now(ZoneInfo(zone) if zone else None)


main()
