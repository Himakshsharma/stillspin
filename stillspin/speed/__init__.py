"""Three ways to measure speed, and the check that they agree."""

from stillspin.speed.compare import SpeedResult, Verdict, measure_speed
from stillspin.speed.polar_tracking import blades_in_view
from stillspin.speed.signals import MARKER_COLOURS, FanSignals, collect

__all__ = [
    "MARKER_COLOURS",
    "FanSignals",
    "SpeedResult",
    "Verdict",
    "blades_in_view",
    "collect",
    "measure_speed",
]
