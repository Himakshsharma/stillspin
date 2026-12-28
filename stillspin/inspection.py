"""The whole job for one clip, for the app and for scripts.

Areas and discs are given in the small analysis picture, because that is what
the user sees. They are scaled up here where the full size is needed.
"""

from collections.abc import Iterable, Iterator, Sequence
from dataclasses import dataclass, replace
from itertools import islice

import numpy as np

from stillspin.freeze import PreviewRecorder
from stillspin.passes import PassPicture, draw_passes
from stillspin.places import find_places
from stillspin.problems import ClipProblem, Reason
from stillspin.region import INNER_RADIUS, OUTER_RADIUS, Area, Disc, suggest_disc
from stillspin.speed import (
    FanSignals,
    SpeedResult,
    Verdict,
    changes,
    collect,
    measure_speed,
    measure_steady_part,
    speed_over_time,
)
from stillspin.speed.wobble import that_fit_the_wobble
from stillspin.steady import steady_frames, steady_images
from stillspin.vibration import VibrationReading, measure_vibration
from stillspin.video import (
    ClipInfo,
    ClipSource,
    Frame,
    Image,
    early_images,
    iter_frames,
    iter_grey_frames,
)

# Enough blade passes to see the rhythm, few enough to count them.
TRACE_PASSES = 8
# Twenty seconds at 30 fps. Full-size frames are slow to follow.
HUB_FRAMES = 600


# People often start recording before they switch the fan on, so look again later.
LOOKS = (0.0, 0.4, 0.7)
# These can all mean that the speed changed during the clip.
SIGNS_OF_CHANGE = {
    "blades_not_followed",
    "methods_disagree",
    "no_clear_repeat",
    "no_movement",
    "speed_changed",
    "too_few_turns",
}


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
    course: Sequence[tuple[float, float]]
    """Seconds and RPM through the clip. Empty if the speed held steady."""
    passes: PassPicture
    hub: Area | None
    """The patch on the hub that was followed to choose between several speeds."""
    hub_movement: VibrationReading | None
    preview_times_s: Sequence[float]
    preview_pictures: Sequence[bytes]
    preview_disc: Disc | None
    preview_size: tuple[int, int]


def look_for_fan(source: ClipSource, info: ClipInfo) -> tuple[list[Image], Disc | None]:
    """A few steadied pictures, and the disc if something turns in them."""
    first_look = steady_images(early_images(source, info))
    disc = suggest_disc(first_look)
    if disc is not None:
        return first_look, disc
    for start in LOOKS[1:]:
        images = early_images(source, info, start=start)
        disc = suggest_disc(steady_images(images)) if images else None
        if disc is not None:
            return steady_images(images), disc
    return first_look, None


def inspect_speed(source: ClipSource, info: ClipInfo, setup: SpeedSetup) -> SpeedInspection:
    recorder = PreviewRecorder.for_clip(setup.disc, info, setup.capture_fps)
    signals = collect(recorder.watch(_frames(source, info, setup)), setup.disc, setup.marker_colour)
    result = measure_speed(signals, setup.blades, setup.top_rpm, setup.clockwise)
    course: list[tuple[float, float]] = []
    if SIGNS_OF_CHANGE & {reason.key for reason in result.reasons}:
        result, course = _follow_the_change(signals, setup, result)
    if result.steady_part_s is not None:
        # The freeze check must show the part that was measured.
        recorder = PreviewRecorder.for_clip(setup.disc, info, setup.capture_fps)
        for _ in recorder.watch(_within(_frames(source, info, setup), result.steady_part_s)):
            pass
    hub, hub_movement = None, None
    if result.steady_part_s is None and result.verdict is Verdict.SEVERAL_POSSIBLE:
        hub, hub_movement = _follow_the_hub(source, info, setup)
    if hub_movement is not None:
        result = _that_the_hub_allows(result, hub_movement)
    return SpeedInspection(
        result,
        _trace(signals, setup, result),
        course,
        draw_passes(signals, result, signals.repeats_per_turn(setup.blades), course),
        hub,
        hub_movement,
        recorder.times_s,
        recorder.pictures,
        recorder.preview_disc,
        recorder.size,
    )


def _frames(source: ClipSource, info: ClipInfo, setup: SpeedSetup) -> Iterator[Frame]:
    return steady_frames(iter_frames(source, info.time_scale(setup.capture_fps)), setup.disc)


def _within(frames: Iterable[Frame], part_s: tuple[float, float]) -> Iterator[Frame]:
    return (frame for frame in frames if part_s[0] <= frame.time_s <= part_s[1])


def _follow_the_change(
    signals: FanSignals, setup: SpeedSetup, whole_clip: SpeedResult
) -> tuple[SpeedResult, list[tuple[float, float]]]:
    """Look for a steady part. Failing that, say how the speed changed."""
    course = speed_over_time(signals, setup.blades)
    speeds = [rpm for _, rpm in course]
    changed = len(speeds) > 1 and changes(speeds)
    part = measure_steady_part(signals, setup.blades, course, setup.top_rpm, setup.clockwise)
    if part is not None:
        return part, course if changed else []
    if not changed:
        return whole_clip, []
    moving = Reason("speed_moving", {"first_rpm": speeds[0], "last_rpm": speeds[-1]})
    return replace(whole_clip, reasons=[moving], guess_rpm=None), course


def _follow_the_hub(
    source: ClipSource, info: ClipInfo, setup: SpeedSetup
) -> tuple[Area | None, VibrationReading | None]:
    """The hub and its movement. The clip may well not show it."""
    places = find_places(steady_images(early_images(source, info)), setup.disc)
    if places is None or places.still is None:
        return None, None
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
        return None, None
    return places.hub, reading


def _that_the_hub_allows(result: SpeedResult, hub_movement: VibrationReading) -> SpeedResult:
    fitting = that_fit_the_wobble(result.possible, hub_movement)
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
    still: Area | None,
    rpm: float | None,
    part_s: tuple[float, float] | None = None,
) -> VibrationReading:
    """`part_s` limits the reading to the part in which the speed held steady."""
    full_size = 1 / info.analysis_scale
    frames = iter_grey_frames(source, info.time_scale(setup.capture_fps))
    return measure_vibration(
        _within(frames, part_s) if part_s else frames,
        body.scaled(full_size),
        still.scaled(full_size) if still else None,
        setup.disc.scaled(full_size),
        rpm,
    )


def _trace(
    signals: FanSignals, setup: SpeedSetup, result: SpeedResult
) -> list[tuple[float, float]]:
    """Brightness at the angle where the blades stand out most, in the part that was measured."""
    rpm = result.rpm
    times_s = signals.frame_times_s
    start_s, end_s = result.steady_part_s or (float(times_s[0]), float(times_s[-1]))
    measured = (times_s >= start_s) & (times_s <= end_s)
    middle = round((0.7 - INNER_RADIUS) / (OUTER_RADIUS - INNER_RADIUS) * signals.strips.shape[1])
    ring = signals.strips[measured, middle]
    levels = ring[:, int(np.argmax(ring.std(axis=0)))]
    passes_per_s = (rpm or 60) / 60 * signals.repeats_per_turn(setup.blades)
    shown = times_s[measured] <= start_s + TRACE_PASSES / passes_per_s
    return [
        (float(time_s), float(level))
        for time_s, level in zip(times_s[measured][shown], levels[shown], strict=True)
    ]
