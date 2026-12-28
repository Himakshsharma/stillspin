"""The whole job for one clip, for the app and for scripts.

Areas and discs are given in the small analysis picture, because that is what
the user sees. They are scaled up here where the full size is needed.
"""

from collections.abc import Sequence
from dataclasses import dataclass, replace
from itertools import islice

import numpy as np

from stillspin.freeze import PreviewRecorder
from stillspin.places import find_places
from stillspin.problems import ClipProblem
from stillspin.region import INNER_RADIUS, OUTER_RADIUS, Area, Disc
from stillspin.speed import FanSignals, SpeedResult, Verdict, collect, measure_speed
from stillspin.speed.wobble import that_fit_the_wobble
from stillspin.steady import steady_frames, steady_images
from stillspin.vibration import VibrationReading, measure_vibration
from stillspin.video import ClipInfo, ClipSource, early_images, iter_frames, iter_grey_frames

# Enough blade passes to see the rhythm, few enough to count them.
TRACE_PASSES = 8
# Twenty seconds at 30 fps. Full-size frames are slow to follow.
HUB_FRAMES = 600


@dataclass(frozen=True)
class SpeedSetup:
    capture_fps: float
    blades: int
    disc: Disc
    top_rpm: float | None = None
    marker_colour: str | None = None
    clockwise: bool | None = None
    """Which way the fan turns as the camera sees it, if the user knows."""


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
    frames = steady_frames(iter_frames(source, info.time_scale(setup.capture_fps)), setup.disc)
    signals = collect(recorder.watch(frames), setup.disc, setup.marker_colour)
    result = measure_speed(signals, setup.blades, setup.top_rpm, setup.clockwise)
    if result.verdict is Verdict.SEVERAL_POSSIBLE:
        result = _ask_the_hub(source, info, setup, result)
    return SpeedInspection(
        result,
        _trace(signals, setup, result.rpm),
        recorder.times_s,
        recorder.pictures,
        recorder.preview_disc,
        recorder.size,
    )


def _ask_the_hub(
    source: ClipSource, info: ClipInfo, setup: SpeedSetup, result: SpeedResult
) -> SpeedResult:
    """Try to leave fewer speeds on the list. The clip may well not show the hub."""
    places = find_places(steady_images(early_images(source, info)), setup.disc)
    if places is None:
        return result
    full_size = 1 / info.analysis_scale
    frames = islice(iter_grey_frames(source, info.time_scale(setup.capture_fps)), HUB_FRAMES)
    try:
        reading = measure_vibration(
            frames,
            places.hub.scaled(full_size),
            places.still.scaled(full_size),
            setup.disc.scaled(full_size),
            None,
        )
    except ClipProblem:
        return result
    fitting = that_fit_the_wobble(result.possible, reading)
    if len(fitting) == len(result.possible):
        return result
    return replace(
        result,
        verdict=Verdict.AGREED if len(fitting) == 1 else Verdict.SEVERAL_POSSIBLE,
        rpm=fitting[0].rpm,
        clockwise=fitting[0].clockwise,
        possible=fitting,
        wobble_hz=fitting[0].rpm / 60,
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
