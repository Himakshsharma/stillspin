"""Shared helpers: draw a scene, then measure it the way the app does."""

from collections.abc import Callable, Iterable, Iterator
from pathlib import Path

import cv2
import numpy as np
import pytest

from stillspin.speed import SpeedResult, collect, measure_speed
from stillspin.video import Frame
from synth.fan import FanScene, render, write_clip


def speed_of(
    scene: FanScene,
    blades: int | None = None,
    top_rpm: float | None = None,
    marker_colour: str | None = None,
) -> SpeedResult:
    """Skip the video file, so that only the measuring is under test."""
    signals = collect(render(scene), scene.disc, marker_colour)
    return measure_speed(signals, blades or scene.blades, top_rpm)


def grey(frames: Iterable[Frame]) -> Iterator[Frame]:
    for frame in frames:
        picture = cv2.cvtColor(frame.image, cv2.COLOR_BGR2GRAY)
        yield Frame(frame.time_s, picture.astype(np.uint8))


@pytest.fixture
def clip_file(tmp_path: Path) -> Callable[..., Path]:
    def write(scene: FanScene, playback_fps: float | None = None, crf: int = 20) -> Path:
        return write_clip(scene, tmp_path / "clip.mp4", playback_fps, crf)

    return write
