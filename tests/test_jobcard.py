import json
from dataclasses import replace

import pytest

from stillspin.jobcard import JobCard, SavedLine, compare
from stillspin.problems import ClipProblem
from stillspin.store import MachineLog

CARD = JobCard(
    machine="Pump 2",
    taken_at="2026-11-03T10:15",
    capture_fps=240,
    blades=3,
    rpm=1440,
    uncertainty_rpm=0.6,
    fan_radius_px=120,
    squash=1.0,
    lines=[SavedLine(1, 24, 0.5, 0.02), SavedLine(2, 48, 0.01, 0.02)],
    spectrum=[(1.0, 0.01), (24.0, 0.5)],
    notes='Belt changed. <script>alert("x")</script>',
)


def test_card_survives_saving_and_loading():
    assert JobCard.from_json(CARD.to_json()) == CARD


@pytest.mark.parametrize(
    "text",
    [
        "",
        "[]",
        "null",
        '{"format": "something else"}',
        CARD.to_json().replace("1440", '"fast"'),
        CARD.to_json().replace("1440", "-5"),
        CARD.to_json().replace("1440", "NaN"),
        CARD.to_json().replace("2026-11-03T10:15", "yesterday"),
        json.dumps({**json.loads(CARD.to_json()), "lines": [1, 2]}),
    ],
)
def test_changed_cards_are_refused(text):
    with pytest.raises(ClipProblem) as caught:
        JobCard.from_json(text)
    assert caught.value.reason.key == "not_a_job_card"


def test_ratio_against_an_earlier_reading():
    later = replace(CARD, lines=[SavedLine(1, 24, 0.9, 0.02), SavedLine(2, 48, 0.2, 0.02)])
    comparison = compare(CARD, later)
    once, twice = comparison.changes
    assert once.ratio == pytest.approx(1.8)
    # Below the floor before, so there is no number to divide by.
    assert twice.ratio is None
    assert (twice.was_measurable, twice.is_measurable) == (False, True)
    assert comparison.warnings == []


def test_standing_a_little_further_away_does_not_change_the_ratio():
    further = replace(CARD, fan_radius_px=110, lines=[SavedLine(1, 24, 0.5 * 110 / 120, 0.02)])
    assert compare(CARD, further).changes[0].ratio == pytest.approx(1.0)


def test_unfair_comparisons_are_flagged():
    other = replace(CARD, fan_radius_px=80, squash=0.8, capture_fps=60, rpm=900)
    keys = [reason.key for reason in compare(CARD, other).warnings]
    assert keys == ["distance_differs", "angle_differs", "frame_rate_differs", "speed_differs"]


def test_different_machines_are_never_compared():
    with pytest.raises(ClipProblem):
        compare(CARD, replace(CARD, machine="Pump 3"))
    assert compare(CARD, replace(CARD, machine="  pump   2 "))


def test_log_keeps_machines_apart_and_survives_a_restart(tmp_path):
    path = tmp_path / "logs" / "machines.sqlite"
    log = MachineLog(path)
    log.add(CARD)
    log.add(replace(CARD, taken_at="2026-12-01T09:00", rpm=1435))
    log.add(replace(CARD, machine="Fan'; DROP TABLE readings; --"))
    log.close()

    again = MachineLog(path)
    assert [card.rpm for card in again.readings("PUMP 2")] == [1435, 1440]
    assert len(again.readings("Fan'; DROP TABLE readings; --")) == 1
    again.close()


def test_session_logs_are_separate():
    one, other = MachineLog(), MachineLog()
    one.add(CARD)
    assert other.readings("Pump 2") == []
    one.close()
    other.close()
