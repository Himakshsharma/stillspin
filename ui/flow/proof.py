"""Page 4: how far can the answers be trusted?"""

import csv
from functools import cache

import streamlit as st

from evaluation.field_log import (
    WANTED_CLIPS,
    WANTED_MACHINES,
    FieldTest,
    from_csv,
    machine_count,
    scores,
    to_csv,
)
from evaluation.generated import RESULTS, score_rows, split_by_limit
from evaluation.scoring import COMBINED, Score
from stillspin.problems import ClipProblem
from ui import parts
from ui.visit import Visit, go_to
from ui.wording import Wording


def show(say: Wording, visit: Visit) -> None:
    tests = visit.tests()
    combined = next(one for one in scores(tests) if one.method == COMBINED)
    machines = machine_count(tests)
    words_side, count_side = st.columns([6, 5], gap="large", vertical_alignment="center")
    with words_side:
        if combined.average_error_percent is None:
            st.html(parts.headline(say("proof_none"), say("proof_none_line")))
        else:
            title = say("proof_error", error=combined.average_error_percent)
            line = say(
                "proof_error_line",
                answered=combined.answered,
                clips=combined.clips,
                machines=machines,
                unsure=combined.not_sure,
                wrong=combined.confidently_wrong,
            )
            st.html(parts.headline(title, line))
    with count_side:
        st.html(parts.progress(say("proof_clips"), len(tests), WANTED_CLIPS))
        st.html(parts.progress(say("proof_machines"), machines, WANTED_MACHINES))
        if st.button(say("proof_add"), type="primary"):
            visit.close_clip()
            go_to("speed")


def below(say: Wording, visit: Visit) -> None:
    tests = visit.tests()
    if tests:
        st.subheader(say("proof_real_heading"))
        _method_scores(say, scores(tests))
        st.html(parts.tests_table(say, tests))
        _log_buttons(say, visit, tests)

    st.subheader(say("proof_generated_heading"))
    st.write(say("proof_generated_line"))
    fast_enough, too_slow = _generated_scores()
    choice = st.segmented_control(
        say("proof_which"),
        ["proof_fast_enough", "proof_too_slow"],
        format_func=say,
        default="proof_fast_enough",
        required=True,
        key="generated-choice",
        label_visibility="collapsed",
    )
    fast = choice == "proof_fast_enough"
    _method_scores(say, fast_enough if fast else too_slow)
    st.html(parts.remark(say("proof_fast_enough_line" if fast else "proof_too_slow_line")))
    with st.expander(say("proof_load")):
        _load_log(say, visit)


def _method_scores(say: Wording, rows: list[Score]) -> None:
    st.altair_chart(parts.scores_chart(say, rows), width="stretch")
    st.html(parts.scores_table(say, rows))


def _log_buttons(say: Wording, visit: Visit, tests: list[FieldTest]) -> None:
    with st.container(horizontal=True):
        st.download_button(say("proof_download"), to_csv(tests), "real_clips.csv", "text/csv")
        if visit.has_own_tests and st.button(say("proof_remove")):
            visit.log.remove_last_test()
            st.rerun()
    if visit.log_path is None:
        st.html(parts.small_print(say("proof_session")))


def _load_log(say: Wording, visit: Visit) -> None:
    loaded = st.file_uploader(
        say("proof_load"), ["csv"], key="test-log", label_visibility="collapsed"
    )
    if loaded is None or loaded.file_id == visit.loaded_tests:
        return
    try:
        rows = from_csv(loaded.getvalue().decode("utf-8", "replace"))
    except ClipProblem as problem:
        st.html(parts.remark(say.reason(problem.reason)))
        return
    known = visit.tests()
    for test in rows:
        if test not in known:
            visit.add_test(test)
    visit.loaded_tests = loaded.file_id
    st.rerun()


@cache
def _generated_scores() -> tuple[list[Score], list[Score]]:
    with (RESULTS / "generated_speed.csv").open(newline="", encoding="utf-8") as file:
        below_limit, above_limit = split_by_limit(list(csv.DictReader(file)))
    return score_rows(below_limit), score_rows(above_limit)
