"""Tests against a tachometer: one row for each real clip.

The columns match those of evaluation/results/real_clips.csv, so a log that was
filled in through the app can be saved under that name.
"""

import csv
import io
from collections.abc import Sequence
from dataclasses import asdict, dataclass, fields

from evaluation.scoring import COMBINED, METHOD_NAMES, Score, score
from stillspin.problems import ClipProblem

# The goal set for the project: enough clips and machines for the average to mean something.
WANTED_CLIPS = 50
WANTED_MACHINES = 6
LIGHTS = ("daylight", "tube_light", "led_bulb", "dim")
ANGLES = ("facing", "slightly_aside", "aside")
REFERENCES = ("tachometer", "hand_count")


@dataclass(frozen=True)
class FieldTest:
    file: str
    machine: str
    reference_rpm: float
    reference_method: str
    light: str
    angle: str
    capture_fps: float
    blades: int
    verdict: str
    brightness_fft: float | None = None
    autocorrelation: float | None = None
    polar_tracking: float | None = None
    optical_flow: float | None = None
    combined: float | None = None

    @property
    def error_percent(self) -> float | None:
        if self.combined is None or self.reference_rpm == 0:
            return None
        return 100 * abs(self.combined - self.reference_rpm) / self.reference_rpm


def scores(tests: Sequence[FieldTest]) -> list[Score]:
    return [
        score(name, [(test.reference_rpm, getattr(test, name)) for test in tests])
        for name in (*METHOD_NAMES, COMBINED)
    ]


def machine_count(tests: Sequence[FieldTest]) -> int:
    return len({" ".join(test.machine.casefold().split()) for test in tests})


def to_csv(tests: Sequence[FieldTest]) -> str:
    text = io.StringIO()
    writer = csv.DictWriter(text, [field.name for field in fields(FieldTest)], lineterminator="\n")
    writer.writeheader()
    writer.writerows(asdict(test) for test in tests)
    return text.getvalue()


def from_csv(text: str) -> list[FieldTest]:
    """Read a log. Extra columns, such as the ones evaluation.real adds, are ignored."""
    try:
        return [_from_row(row) for row in csv.DictReader(io.StringIO(text))]
    except (KeyError, TypeError, ValueError) as error:
        raise ClipProblem("not_a_test_log") from error


def _from_row(row: dict[str, str]) -> FieldTest:
    found = {name: float(row[name]) if row[name] else None for name in (*METHOD_NAMES, COMBINED)}
    return FieldTest(
        file=row["file"],
        machine=row["machine"],
        reference_rpm=float(row["reference_rpm"]),
        reference_method=row["reference_method"],
        light=row["light"],
        angle=row["angle"],
        capture_fps=float(row["capture_fps"]),
        blades=int(row["blades"]),
        verdict=row["verdict"],
        **found,
    )
