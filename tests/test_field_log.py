import pytest

from evaluation.field_log import FieldTest, from_csv, machine_count, scores, to_csv
from evaluation.scoring import COMBINED
from stillspin.problems import ClipProblem
from stillspin.store import MachineLog


def field_test(machine="Bedroom fan", real=1200.0, measured=1206.0) -> FieldTest:
    return FieldTest(
        file="clip.mp4",
        machine=machine,
        reference_rpm=real,
        reference_method="tachometer",
        light="tube_light",
        angle="facing",
        capture_fps=240,
        blades=3,
        verdict="agreed" if measured else "not_sure",
        brightness_fft=measured,
        combined=measured,
    )


def test_log_survives_a_file():
    tests = [field_test(), field_test("Kitchen, exhaust", measured=None)]
    assert from_csv(to_csv(tests)) == tests


def test_log_of_the_script_can_be_read_too():
    """evaluation.real writes more columns than the app needs."""
    header, row = to_csv([field_test()]).splitlines()
    assert from_csv(f"{header},split,notes\n{row},test,windy") == [field_test()]


@pytest.mark.parametrize("text", ["a,b\n1,2", to_csv([field_test()]).replace("1200.0", "fast")])
def test_other_files_are_refused(text):
    with pytest.raises(ClipProblem) as caught:
        from_csv(text)
    assert caught.value.reason.key == "not_a_test_log"


def test_average_error_counts_answers_and_shows_the_rest():
    tests = [
        field_test(measured=1212.0),
        field_test(measured=1236.0 + 24),
        field_test("  bedroom   FAN", measured=None),
    ]
    combined = next(one for one in scores(tests) if one.method == COMBINED)
    assert combined.average_error_percent == pytest.approx((1 + 5) / 2)
    assert (combined.answered, combined.not_sure, combined.confidently_wrong) == (2, 1, 1)
    assert machine_count(tests) == 1


def test_tests_stay_in_the_log_and_the_last_can_go():
    log = MachineLog()
    log.add_test({"machine": "one"})
    log.add_test({"machine": "two"})
    log.remove_last_test()
    assert log.tests() == [{"machine": "one"}]
    log.close()
