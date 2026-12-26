"""The answer that every speed method gives."""

from dataclasses import dataclass

from stillspin.problems import Reason


@dataclass(frozen=True)
class SpeedReading:
    """One method's answer. `rpm` is None when the method found nothing it trusts."""

    method: str
    rpm: float | None
    reason: Reason | None = None
    clockwise: bool | None = None
    """Apparent direction in the picture. Only polar tracking can tell."""


def no_reading(method: str, key: str, **values: float) -> SpeedReading:
    return SpeedReading(method, None, Reason(key, values))
