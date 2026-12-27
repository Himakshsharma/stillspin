"""Turn a list of measured clips into the figures for the README."""

from collections.abc import Sequence
from dataclasses import dataclass

import numpy as np

from stillspin.speed import SpeedResult, Verdict

METHOD_NAMES = ("brightness_fft", "autocorrelation", "polar_tracking", "optical_flow")
COMBINED = "combined"
# A stated speed further from the truth than this counts as confidently wrong.
WRONG_SHARE = 0.03


@dataclass(frozen=True)
class Score:
    method: str
    clips: int
    answered: int
    not_sure: int
    confidently_wrong: int
    average_error_percent: float | None
    median_error_percent: float | None
    worst_error_percent: float | None


def answers(result: SpeedResult) -> dict[str, float | None]:
    """The speed from each method alone, and from the combined check."""
    found = {reading.method: reading.rpm for reading in result.readings}
    if result.compared is not None:
        found[result.compared.method] = result.compared.rpm
    found[COMBINED] = result.rpm if result.verdict is Verdict.AGREED else None
    return found


def score(method: str, pairs: Sequence[tuple[float, float | None]]) -> Score:
    """Score pairs of reference speed and stated speed. A stopped machine has reference 0."""
    errors = [
        100 * abs(stated - reference) / reference if reference else 100.0
        for reference, stated in pairs
        if stated is not None
    ]
    return Score(
        method=method,
        clips=len(pairs),
        answered=len(errors),
        not_sure=len(pairs) - len(errors),
        confidently_wrong=sum(error > 100 * WRONG_SHARE for error in errors),
        average_error_percent=round(float(np.mean(errors)), 3) if errors else None,
        median_error_percent=round(float(np.median(errors)), 3) if errors else None,
        worst_error_percent=round(max(errors), 3) if errors else None,
    )


def as_markdown(scores: Sequence[Score]) -> str:
    lines = [
        "| Method | Clips | Answered | Not sure | Confidently wrong | Average error | Median error "
        "| Worst error |",
        "|---|---|---|---|---|---|---|---|",
    ]
    for one in scores:
        average, median, worst = (
            _percent(value)
            for value in (
                one.average_error_percent,
                one.median_error_percent,
                one.worst_error_percent,
            )
        )
        lines.append(
            f"| {one.method.replace('_', ' ')} | {one.clips} | {one.answered} | {one.not_sure} "
            f"| {one.confidently_wrong} | {average} | {median} | {worst} |"
        )
    return "\n".join(lines) + "\n"


def _percent(value: float | None) -> str:
    return "none" if value is None else f"{value:.2f}%"
