"""Page 3: what has changed since last time?"""

import streamlit as st

from stillspin.inspection import inspect_vibration
from stillspin.jobcard import Comparison, JobCard, compare
from stillspin.problems import ClipProblem
from ui import bench, parts, widgets
from ui.flow import clip as clip_steps
from ui.flow.keep import make_card
from ui.flow.shaking import start_shapes
from ui.visit import Sample, Visit, go_to, load_samples, open_sample
from ui.wording import Wording

# Movement that differs by less than this is within what two recordings of the
# same unchanged machine can show.
SAME_MOVEMENT_SHARE = 0.15


def show(say: Wording, visit: Visit) -> None:
    before, after = visit.before, visit.after
    if before is None or after is None:
        [panel] = bench.panels([bench.RESULTS], [1])
        with panel:
            st.html(parts.headline(say("home_changed"), say("changed_lead")))
            _offer_example(say, visit)
        return
    try:
        comparison = compare(before, after)
    except ClipProblem as problem:
        st.html(parts.remark(say.reason(problem.reason)))
        return
    chart_side, words_side = bench.panels([bench.MIDDLE, bench.RESULTS], [6, 5])
    with words_side:
        st.html(parts.headline(_headline(say, comparison), _speed_line(say, before, after)))
        if comparison.warnings:
            reasons = [say.reason(reason) for reason in comparison.warnings]
            st.html(parts.remark(*reasons, heading=say("compare_unfair")))
        st.html(parts.small_print(say("compare_verdict")))
    with chart_side:
        if any(line.measurable for line in (*before.lines, *after.lines)):
            st.altair_chart(parts.before_after_chart(say, before, after), width="stretch")


def _offer_example(say: Wording, visit: Visit) -> None:
    if visit.before or visit.after or not st.button(say("changed_example"), type="primary"):
        return
    with st.spinner(say("reading_clip")):
        first, second = [one for one in load_samples() if one.body is not None][:2]
        visit.before = _sample_card(visit, first)
        visit.after = _sample_card(visit, second)
    st.rerun()


def below(say: Wording, visit: Visit) -> None:
    sides = st.columns(2, gap="large")
    for side, slot in zip(sides, ("before", "after"), strict=True):
        with side:
            st.subheader(say(f"slot_{slot}"))
            card: JobCard | None = getattr(visit, slot)
            if card is None:
                _fill_slot(say, visit, slot)
            else:
                st.html(parts.card_summary(say, card))
                if st.button(say("slot_clear"), key=f"clear-{slot}"):
                    setattr(visit, slot, None)
                    st.rerun()


def _fill_slot(say: Wording, visit: Visit, slot: str) -> None:
    if st.button(say("slot_measure"), key=f"measure-{slot}", width="stretch"):
        visit.close_clip()
        go_to("shaking")
    saved = visit.log.all_readings()
    if saved:
        chosen = st.selectbox(
            say("slot_log"),
            range(len(saved)),
            index=None,
            format_func=lambda index: (
                f"{saved[index].machine}, {saved[index].taken_at.replace('T', ' ')}"
            ),
            key=f"log-{slot}",
        )
        if chosen is not None:
            setattr(visit, slot, saved[chosen])
            st.rerun()
    loaded = st.file_uploader(say("card_load"), ["json"], key=f"card-{slot}")
    if loaded is None:
        return
    try:
        setattr(visit, slot, JobCard.from_json(loaded.getvalue().decode("utf-8", "replace")))
    except ClipProblem as problem:
        st.html(parts.remark(say.reason(problem.reason)))
        return
    st.rerun()


def _headline(say: Wording, comparison: Comparison) -> str:
    """One sentence about the movement at the rotation frequency, which matters most."""
    main = next((change for change in comparison.changes if change.multiple == 1), None)
    if main is None:
        return say("change_unknown")
    if main.ratio is None:
        if main.is_measurable:
            return say("change_new")
        return say("change_gone") if main.was_measurable else say("change_none")
    if main.ratio > 1 + SAME_MOVEMENT_SHARE:
        return say("change_more", ratio=main.ratio)
    if main.ratio < 1 - SAME_MOVEMENT_SHARE:
        return say("change_less", percent=100 * (1 - main.ratio))
    return say("change_same")


def _speed_line(say: Wording, before: JobCard, after: JobCard) -> str:
    margin = max(1.0, before.uncertainty_rpm + after.uncertainty_rpm)
    if abs(after.rpm - before.rpm) <= margin:
        return say("compare_speed_same", rpm=after.rpm)
    return say("compare_speed_changed", before=before.rpm, now=after.rpm)


def _sample_card(visit: Visit, sample: Sample) -> JobCard:
    visit.open_clip(open_sample(sample))
    clip = visit.clip
    if clip is None:
        raise RuntimeError("the sample did not open")
    setup = clip_steps.sample_setup(clip, sample)
    result = visit.speed(setup).result
    if result.rpm is None:
        raise RuntimeError(f"{sample.file} should have a clear speed")
    shapes = start_shapes(clip, setup)
    visit.vibration = inspect_vibration(
        clip.source,
        clip.info,
        setup,
        widgets.area_from(shapes["body"]),
        widgets.area_from(shapes["still"]),
        result.rpm,
    )
    card = make_card(visit, clip, setup, result, result.rpm, sample.machine)
    visit.close_clip()
    return card
