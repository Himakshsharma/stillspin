"""Page 1: how fast does it turn?"""

from dataclasses import replace

import streamlit as st

from evaluation.field_log import ANGLES, LIGHTS, REFERENCES, FieldTest
from evaluation.scoring import answers
from stillspin.inspection import SpeedInspection, SpeedSetup
from stillspin.speed import SpeedResult, Verdict
from stillspin.speed.aliasing import PossibleSpeed, in_both, needed_fps
from ui import bench, parts, widgets
from ui.flow import clip as clip_steps
from ui.flow.keep import keep_reading
from ui.visit import KeptSpeeds, LoadedClip, Visit, go_to, load_samples
from ui.wording import Wording

# Two clips must differ by at least this much in frame rate to rule anything out.
DIFFERENT_RATE_SHARE = 0.05


def show(say: Wording, visit: Visit) -> None:
    clip = visit.clip
    if clip is None:
        [panel] = bench.panels([bench.RESULTS], [1])
        with panel:
            st.html(parts.headline(say("home_speed"), say("speed_lead")))
        return
    clip_steps.title_bar(say, visit, clip)
    if not clip_steps.first_check(say, visit, clip) or visit.setup is None:
        return
    inspection = clip_steps.read_speed(say, visit, visit.setup)
    if inspection is None:
        return
    rpm, kept_remark = _settled(say, visit, clip, inspection.result)
    picture, stripes, results = bench.panels(
        [bench.PICTURE, bench.MIDDLE, bench.RESULTS], [11, 10, 11]
    )
    with picture:
        _fan(say, clip, visit.setup, inspection, rpm)
    with stripes:
        st.html(f"<h2>{say('passes_heading')}</h2>")
        st.html(parts.small_print(say("passes_line")))
        st.html(parts.passes(say, inspection.passes))
    with results:
        _answer(say, visit, clip, visit.setup, inspection, rpm, kept_remark)


def below(say: Wording, visit: Visit) -> None:
    clip, setup = visit.clip, visit.setup
    if clip is None:
        _kept_note(say, visit)
        clip_steps.choose(say, visit, [one for one in load_samples() if one.body is None], "speed")
        return
    if setup is None:
        return
    inspection = clip_steps.read_speed(say, visit, setup)
    if inspection is None:
        return
    rpm = _settled(say, visit, clip, inspection.result)[0]
    method_tab, check_tab, keep_tab, settings_tab = st.tabs(
        [say("tab_method"), say("tab_check"), say("tab_keep"), say("tab_settings")]
    )
    with method_tab:
        _methods(say, setup, inspection, rpm)
    with check_tab:
        _tachometer(say, visit, clip, setup, inspection.result)
    with keep_tab:
        keep_reading(say, visit, clip, setup, inspection.result, rpm)
    with settings_tab:
        picture_side, details_side = st.columns(2, gap="large")
        changed, pressed = clip_steps.settings(say, clip, picture_side, details_side, setup)
        if pressed and changed != setup:
            visit.setup = changed
            visit.forget_vibration()
            st.rerun()


def _fan(
    say: Wording,
    clip: LoadedClip,
    setup: SpeedSetup,
    inspection: SpeedInspection,
    rpm: float | None,
) -> None:
    page = widgets.freeze_page(say, setup, inspection, rpm)
    if page is None:
        st.image(clip.sharp_picture, channels="BGR", width="stretch")
    else:
        # A frame only ever grows. A new one starts at the height of its own content.
        with st.container(key=f"freeze-{len(inspection.result.possible)}"):
            st.iframe(page)
        st.html(parts.small_print(say("freeze_help")))


def _answer(
    say: Wording,
    visit: Visit,
    clip: LoadedClip,
    setup: SpeedSetup,
    inspection: SpeedInspection,
    rpm: float | None,
    kept_remark: str,
) -> None:
    result = inspection.result
    marker_mode = setup.marker_colour is not None
    repeats = 1 if marker_mode else setup.blades
    facts = []
    if rpm is not None:
        sentence = "speed_sentence_mark" if marker_mode else "speed_sentence"
        facts = [say(sentence, passes_hz=rpm / 60 * repeats, blades=setup.blades)]
        if result.wobble_hz is not None:
            facts.append(say("wobble_sentence", freq_hz=result.wobble_hz, rpm=rpm))
        if result.steady_part_s is not None:
            start_s, end_s = result.steady_part_s
            facts.append(say("steady_part_sentence", start_s=start_s, end_s=end_s))
    elif result.verdict is Verdict.NOT_SURE and result.guess_rpm is not None:
        facts = [say("guess_sentence")]
    st.html(parts.answer(say, rpm, result, *facts))
    if kept_remark:
        st.html(parts.remark(kept_remark))
    elif result.verdict is Verdict.NOT_SURE:
        sentences = list(dict.fromkeys(say.reason(reason) for reason in result.reasons))
        st.html(parts.remark(*sentences))
    elif rpm is None:
        _several(say, visit, clip, setup, result, repeats)
    if rpm is not None:
        st.html(f"<h2>{say('methods_heading')}</h2>")
        st.html(parts.real_speeds(say, result, repeats, rpm))
    _proof_chart(say, inspection, rpm, repeats)
    if st.button(say("next_shaking"), type="primary", width="stretch"):
        go_to("shaking")


def _proof_chart(
    say: Wording, inspection: SpeedInspection, rpm: float | None, repeats: int
) -> None:
    """What shows best where the answer comes from."""
    hub, wobble_hz = inspection.hub_movement, inspection.result.wobble_hz
    if inspection.course:
        heading, note = say("course_chart"), ""
        chart = parts.chart(inspection.course, say("seconds"), "RPM", height=210)
    elif hub is not None and wobble_hz is not None:
        heading, note = say("hub_chart"), say("noise_line")
        chart = parts.movement_chart(say, hub, [(wobble_hz, say("line_once"))], height=190)
    else:
        heading = say("trace_chart")
        note = say("one_pass", ms=60_000 / rpm / repeats) if rpm else ""
        chart = parts.chart(inspection.trace, say("seconds"), say("brightness"), height=170)
    st.html(f"<h2>{heading}</h2>")
    st.altair_chart(chart, width="stretch")
    if note:
        st.html(parts.small_print(note))


def _settled(
    say: Wording, visit: Visit, clip: LoadedClip, result: SpeedResult
) -> tuple[float | None, str]:
    """The speed if it is certain, and what the kept clip has to say about it."""
    alone = result.rpm if result.verdict is Verdict.AGREED else None
    kept = visit.kept
    if kept is None or kept.clip_key == clip.key or not result.possible:
        return alone, ""
    if abs(result.fps - kept.fps) < DIFFERENT_RATE_SHARE * kept.fps:
        return alone, say("kept_same_rate")
    shared = in_both(result.possible, kept.possible)
    if not shared:
        return None, say("kept_none")
    if len(shared) == 1:
        return shared[0].rpm, say("kept_settled", rpm=shared[0].rpm)
    return None, say("kept_several", speeds=_speed_list(shared))


def _kept_note(say: Wording, visit: Visit) -> None:
    if visit.kept is None:
        return
    speeds = _speed_list(visit.kept.possible)
    st.html(parts.remark(say("kept_waiting", fps=visit.kept.fps, speeds=speeds)))
    if st.button(say("kept_clear")):
        visit.kept = None
        st.rerun()


def _several(
    say: Wording,
    visit: Visit,
    clip: LoadedClip,
    setup: SpeedSetup,
    result: SpeedResult,
    repeats: int,
) -> None:
    if len({speed.clockwise for speed in result.possible}) == 2:
        _ask_direction(say, visit, setup)
    speeds = _speed_list(result.possible)
    if setup.top_rpm is None:
        sentence = say("several_no_top", fps=result.fps, speeds=speeds)
    else:
        needed = needed_fps(setup.top_rpm, repeats)
        sentence = say("several_sentence", fps=result.fps, speeds=speeds, needed_fps=needed)
    st.html(parts.remark(sentence, heading=say("several_heading", count=len(result.possible))))
    if st.button(say("keep_for_second")):
        visit.kept = KeptSpeeds(clip.key, result.fps, result.possible)
        visit.close_clip()
        st.rerun()


def _ask_direction(say: Wording, visit: Visit, setup: SpeedSetup) -> None:
    st.html(f"<h2>{say('direction_question')}</h2>")
    st.write(say("direction_hint"))
    with st.container(horizontal=True):
        for name in ("direction_other", "direction_clockwise"):
            if st.button(say(name), key=name, type="primary"):
                visit.setup = replace(setup, clockwise=clip_steps.DIRECTIONS[name])
                visit.forget_vibration()
                st.rerun()


def _methods(
    say: Wording, setup: SpeedSetup, inspection: SpeedInspection, rpm: float | None
) -> None:
    result = inspection.result
    st.write(say("methods_intro"))
    st.html(parts.methods_table(say, result))
    seen_rpm = result.readings[0].rpm
    if rpm is not None and seen_rpm is not None and rpm > result.limit_rpm:
        st.html(parts.small_print(say("methods_folded", seen=seen_rpm, rpm=rpm)))
    if rpm is not None:
        st.html(parts.small_print(say("uncertainty_sentence")))
    st.html(parts.small_print(say("fact_limit", limit_rpm=result.limit_rpm)))
    st.html(parts.small_print(say("freeze_limit")))


def _tachometer(
    say: Wording, visit: Visit, clip: LoadedClip, setup: SpeedSetup, result: SpeedResult
) -> None:
    """Turn this clip into one row of the accuracy test."""
    st.write(say("check_help"))
    if clip.kind == "generated":
        st.html(parts.remark(say("check_generated")))
        return
    with st.form(f"check-{clip.key}", border=False):
        left, right = st.columns(2, gap="large")
        machine = left.text_input(say("card_machine"), max_chars=80, help=say("card_machine_help"))
        real_rpm = left.number_input(say("check_rpm"), 0.0, 100_000.0, None, step=1.0)
        reference = left.selectbox(
            say("check_reference"), REFERENCES, format_func=lambda one: say(f"reference_{one}")
        )
        light = right.selectbox(
            say("check_light"), LIGHTS, format_func=lambda one: say(f"light_{one}")
        )
        angle = right.selectbox(
            say("check_angle"), ANGLES, format_func=lambda one: say(f"angle_{one}")
        )
        pressed = st.form_submit_button(say("check_add"), type="primary")
    if not pressed:
        return
    if not machine.strip() or real_rpm is None:
        st.html(parts.remark(say("check_missing")))
        return
    test = FieldTest(
        file=clip.title,
        machine=machine.strip(),
        reference_rpm=real_rpm,
        reference_method=reference,
        light=light,
        angle=angle,
        capture_fps=round(result.fps, 2),
        blades=setup.blades,
        verdict=str(result.verdict),
        **answers(result),
    )
    if any(old.file == test.file and old.machine == test.machine for old in visit.tests()):
        st.html(parts.remark(say("check_twice")))
        return
    visit.add_test(test)
    if test.error_percent is None:
        st.html(parts.remark(say("check_added_unsure")))
    else:
        st.html(parts.remark(say("check_added", error=test.error_percent)))


def _speed_list(speeds: list[PossibleSpeed]) -> str:
    return ", ".join(f"{speed.rpm:.0f}" for speed in speeds) + " RPM"
