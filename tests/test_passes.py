"""The unrolled blade circle that is shown beside the answer."""

import cv2
import numpy as np
import pytest

from stillspin.inspection import SpeedSetup, inspect_speed
from stillspin.passes import SMOOTH_ROWS, draw_passes
from stillspin.speed import collect, measure_speed
from stillspin.speed.aliasing import as_the_real_speed
from stillspin.video import probe
from synth.fan import FanScene, render, write_clip


def picture_of(scene):
    signals = collect(render(scene), scene.disc)
    result = measure_speed(signals, scene.blades, 400)
    drawn = draw_passes(signals, result, scene.blades, [])
    pixels = cv2.imdecode(np.frombuffer(drawn.png, np.uint8), cv2.IMREAD_GRAYSCALE)
    return drawn, pixels.astype(float)


@pytest.mark.parametrize("clockwise", [True, False])
def test_stripes_slope_the_way_the_fan_turns(clockwise):
    scene = FanScene(rpm=120, capture_fps=60, clockwise=clockwise)
    drawn, pixels = picture_of(scene)
    assert pixels.shape == (SMOOTH_ROWS, 360)
    s_per_row = (drawn.end_s - drawn.start_s) / (SMOOTH_ROWS - 1)
    later = 10
    # At 120 RPM a blade moves on by 720 degrees a second.
    moved_deg = round(720 * later * s_per_row) * (1 if clockwise else -1)
    first, second = pixels[100], pixels[100 + later]
    assert np.corrcoef(np.roll(first, moved_deg), second)[0, 1] > 0.95
    assert np.corrcoef(np.roll(first, -moved_deg), second)[0, 1] < 0.7


def test_only_the_measured_part_is_drawn(tmp_path):
    scene = FanScene(rpm=240, capture_fps=60, duration_s=12, switched_on_s=2.5, run_up_s=4)
    clip = write_clip(scene, tmp_path / "fan.mp4")
    info = probe(clip)
    inspection = inspect_speed(clip, info, SpeedSetup(60, 3, scene.disc, 400))
    start_s, end_s = inspection.result.steady_part_s
    assert start_s <= inspection.passes.start_s < inspection.passes.end_s <= end_s
    assert start_s <= inspection.trace[0][0] < inspection.trace[-1][0] <= end_s


@pytest.mark.parametrize(
    ("seen", "chosen", "real"),
    [(210, 390, 390), (208, 390, 392), (208, 810, 808), (208, 210, 208), (212, 990, 988)],
)
def test_each_method_follows_the_speed_that_was_chosen(seen, chosen, real):
    """At 30 fps a 3-blade fan shows 210 RPM for 390, 810 and 990."""
    assert as_the_real_speed(seen, chosen, 210, 30, 3) == pytest.approx(real)
