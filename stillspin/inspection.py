"""The whole job for one clip, for the app and for scripts.

Areas and discs are given in the small analysis picture, because that is what
the user sees. They are scaled up here where the full size is needed.
"""

from collections.abc import Sequence
from dataclasses import dataclass

import numpy as np

from stillspin.freeze import PreviewRecorder
from stillspin.region import INNER_RADIUS, OUTER_RADIUS, Area, Disc
from stillspin.speed import FanSignals, SpeedResult, collect, measure_speed
from stillspin.vibration import VibrationReading, measure_vibration
from stillspin.video import ClipInfo, ClipSource, iter_frames, iter_grey_frames

# Enough blade passes to see the rhythm, few enough to count them.
TRACE_PASSES = 8


@dataclass(frozen=True)
class SpeedSetup:
    capture_fps: float
    blades: int
    disc: Disc
    top_rpm: float | None = None
    marker_colour: str | None = None


@dataclass(frozen=True)
class SpeedInspection:
    result: SpeedResult
    trace: Sequence[tuple[float, float]]
    """Seconds and brightness at one point on the blade circle."""
    preview_times_s: Sequence[float]
    preview_pictures: Sequence[bytes]
    preview_disc: Disc | None
    preview_size: tuple[int, int]


def inspect_speed(source: ClipSource, info: ClipInfo, setup: SpeedSetup) -> SpeedInspection:
    recorder = PreviewRecorder.for_clip(setup.disc, info, setup.capture_fps)
    frames = iter_frames(source, info.time_scale(setup.capture_fps))
    signals = collect(recorder.watch(frames), setup.disc, setup.marker_colour)
    result = measure_speed(signals, setup.blades, setup.top_rpm)
    return SpeedInspection(
        result,
        _trace(signals, setup, result.rpm),
        recorder.times_s,
        recorder.pictures,
        recorder.preview_disc,
        recorder.size,
    )


def inspect_vibration(
    source: ClipSource,
    info: ClipInfo,
    setup: SpeedSetup,
    body: Area,
    still: Area,
    rpm: float | None,
) -> VibrationReading:
    full_size = 1 / info.analysis_scale
    return measure_vibration(
        iter_grey_frames(source, info.time_scale(setup.capture_fps)),
        body.scaled(full_size),
        still.scaled(full_size),
        setup.disc.scaled(full_size),
        rpm,
    )


def _trace(signals: FanSignals, setup: SpeedSetup, rpm: float | None) -> list[tuple[float, float]]:
    """Brightness at the angle where the blades stand out most."""
    middle = round((0.7 - INNER_RADIUS) / (OUTER_RADIUS - INNER_RADIUS) * signals.strips.shape[1])
    ring = signals.strips[:, middle]
    levels = ring[:, int(np.argmax(ring.std(axis=0)))]
    passes_per_s = (rpm or 60) / 60 * signals.repeats_per_turn(setup.blades)
    shown = signals.frame_times_s <= TRACE_PASSES / passes_per_s
    return [
        (float(time_s), float(level))
        for time_s, level in zip(signals.frame_times_s[shown], levels[shown], strict=True)
    ]
