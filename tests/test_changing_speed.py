"""Clips like the ones people upload: switched on while filming, lit from one side."""

import pytest
from conftest import grey

from stillspin.inspection import SpeedSetup, inspect_speed, look_for_fan
from stillspin.region import Area, suggest_disc
from stillspin.speed import Verdict, collect, measure_speed
from stillspin.speed.compare import speed_over_time
from stillspin.vibration import measure_vibration
from stillspin.video import probe
from synth.fan import FanScene, render, write_clip


def inspect(scene, folder):
    clip = write_clip(scene, folder / "fan.mp4")
    info = probe(clip)
    _, disc = look_for_fan(clip, info)
    assert disc is not None
    return inspect_speed(clip, info, SpeedSetup(scene.capture_fps, scene.blades, disc, 400))


def test_the_steady_end_is_measured_after_a_run_up(tmp_path):
    scene = FanScene(rpm=240, capture_fps=60, duration_s=12, switched_on_s=2.5, run_up_s=4)
    inspection = inspect(scene, tmp_path)
    result = inspection.result
    assert result.verdict is Verdict.AGREED
    assert result.rpm == pytest.approx(240, rel=0.005)
    assert result.steady_part_s[0] >= 6
    # The freeze check has to show the measured part, not the run-up.
    assert inspection.preview_times_s[0] >= result.steady_part_s[0]
    speeds = [rpm for _, rpm in inspection.course]
    assert speeds[0] < 120
    assert speeds[-1] == pytest.approx(240, rel=0.02)


def test_a_fan_that_never_settles_gets_no_single_answer(tmp_path):
    scene = FanScene(rpm=240, duration_s=8, switched_on_s=2.5, run_up_s=6)
    result = inspect(scene, tmp_path).result
    assert result.verdict is Verdict.NOT_SURE
    assert result.rpm is None
    assert result.guess_rpm is None
    assert [reason.key for reason in result.reasons] == ["speed_moving"]
    values = result.reasons[0].values
    assert values["first_rpm"] < values["last_rpm"] < 240


def test_a_steady_clip_has_no_speed_chart(tmp_path):
    assert inspect(FanScene(rpm=200), tmp_path).course == []


def test_a_few_lucky_points_are_not_a_chart():
    signals = collect(render(FanScene(rpm=0)), FanScene().disc)
    assert speed_over_time(signals, 3) == []


@pytest.mark.parametrize("blades", [3, 5])
def test_blades_that_turn_from_light_to_dark(blades):
    scene = FanScene(rpm=130, blades=blades, capture_fps=60, side_light=True, plain_background=True)
    images = [frame.image for frame in render(scene)]
    assert suggest_disc(images[:48]).cy == pytest.approx(scene.disc.cy, abs=4)
    result = measure_speed(collect(render(scene), scene.disc), blades, 400)
    assert result.verdict is Verdict.AGREED
    assert result.rpm == pytest.approx(130, rel=0.005)


def test_hub_is_measured_in_front_of_a_plain_ceiling():
    scene = FanScene(rpm=240, capture_fps=60, cap_wobble_px=1.0, plain_background=True)
    disc = scene.disc
    side = 0.3 * disc.radius
    hub = Area(disc.cx - side, disc.cy - side / 2, 2 * side, side)
    reading = measure_vibration(grey(render(scene)), hub, None, disc, scene.rpm)
    assert not reading.has_background
    assert reading.lines[0].measurable
    # The cap moves 1 px sideways and 1 px up and down, a quarter turn apart.
    assert reading.lines[0].amplitude_px == pytest.approx(2**0.5, rel=0.1)
