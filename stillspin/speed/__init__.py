"""Three ways to measure speed, and the check that they agree."""

from stillspin.speed.compare import (
    SpeedResult,
    Verdict,
    changes,
    measure_speed,
    measure_steady_part,
    speed_over_time,
)
from stillspin.speed.polar_tracking import blades_in_view
from stillspin.speed.signals import MARKER_COLOURS, FanSignals, collect

__all__ = [
    "MARKER_COLOURS",
    "FanSignals",
    "SpeedResult",
    "Verdict",
    "blades_in_view",
    "changes",
    "collect",
    "measure_speed",
    "measure_steady_part",
    "speed_over_time",
]
