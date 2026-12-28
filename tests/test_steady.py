"""Clips held in the hand, in front of things that hide the blades."""

from dataclasses import replace

import numpy as np
import pytest

from stillspin.inspection import SpeedSetup, inspect_speed
from stillspin.region import suggest_disc
from stillspin.speed import Verdict, blades_in_view, collect, measure_speed
from stillspin.speed.aliasing import possible_speeds
from stillspin.steady import Steadier, steady_frames, steady_images
from stillspin.video import early_images, probe
from synth.fan import FanScene, render, write_clip

# Like a phone pointed at a ceiling fan in a room with little light.
BY_HAND = FanScene(
    rpm=209,
    squash=0.8,
    tilt_deg=30,
    exposure_s=1 / 60,
    dark_boards=True,
    drift_px=14,
    shake_px=1.5,
    shake_hz=0.7,
)


@pytest.fixture(scope="module")
def hand_held():
    return collect(steady_frames(render(BY_HAND), BY_HAND.disc), BY_HAND.disc)


def test_all_methods_agree_on_a_hand_held_clip(hand_held):
    result = measure_speed(hand_held, 3, 380)
    assert result.verdict is Verdict.AGREED
    assert result.rpm == pytest.approx(209, rel=0.01)
    assert result.blades_seen == 3


def test_direction_picks_between_two_speeds_that_look_the_same(hand_held):
    both = measure_speed(hand_held, 3, 400)
    assert [round(speed.rpm) for speed in both.possible] == [209, 391]
    assert measure_speed(hand_held, 3, 400, turns_clockwise=True).rpm == pytest.approx(
        209, rel=0.01
    )
    faster = measure_speed(hand_held, 3, 400, turns_clockwise=False)
    assert faster.verdict is Verdict.AGREED
    assert faster.rpm == pytest.approx(391, rel=0.01)
    assert faster.clockwise is False


def test_direction_that_fits_no_speed_is_not_ignored(hand_held):
    result = measure_speed(hand_held, 3, 380, turns_clockwise=False)
    assert result.verdict is Verdict.NOT_SURE
    assert [reason.key for reason in result.reasons] == ["direction_does_not_fit"]


@pytest.mark.parametrize("blades", [2, 3, 4, 5, 7])
def test_blades_are_counted_from_the_file(tmp_path, blades):
    scene = FanScene(rpm=130, blades=blades, capture_fps=60, drift_px=8, squash=0.8)
    clip = write_clip(scene, tmp_path / "fan.mp4")
    disc = suggest_disc(steady_images(early_images(clip, probe(clip))))
    assert blades_in_view(clip, disc) == blades


def test_pictures_are_laid_over_the_first_one():
    frames = list(render(FanScene(rpm=0, drift_px=12, noise_levels=0, duration_s=2)))
    steadier = Steadier(frames[0].image, None)
    last = steadier.first
    for frame in frames:
        last = steadier.lay_over(frame.image)
    inside = (slice(30, -30), slice(30, -30))
    before = np.abs(frames[-1].image[inside].astype(int) - frames[0].image[inside]).mean()
    after = np.abs(last[inside].astype(int) - frames[0].image[inside]).mean()
    assert after < before / 4


def test_a_wall_without_detail_is_left_alone():
    frames = list(render(FanScene(plain_background=True, noise_levels=0, duration_s=1)))
    steadier = Steadier(frames[0].image, FanScene().disc)
    steadier.details = steadier.details[:3]
    assert steadier.lay_over(frames[5].image) is frames[5].image


@pytest.mark.parametrize(
    ("rpm", "clockwise"), [(209.0, True), (391.0, False)], ids=["slow", "fast and backwards"]
)
def test_the_hub_tells_two_speeds_apart(tmp_path, rpm, clockwise):
    scene = replace(
        BY_HAND, rpm=rpm, clockwise=clockwise, width_px=960, height_px=720, cap_wobble_px=0.6
    )
    result = _inspect(scene, tmp_path)
    assert result.verdict is Verdict.AGREED
    assert result.rpm == pytest.approx(rpm, rel=0.01)
    assert result.clockwise is clockwise
    assert result.wobble_hz == pytest.approx(rpm / 60, rel=0.01)


def test_a_steady_hub_rules_nothing_out(tmp_path):
    scene = replace(BY_HAND, width_px=960, height_px=720, cap_wobble_px=0.0)
    result = _inspect(scene, tmp_path)
    assert result.verdict is Verdict.SEVERAL_POSSIBLE
    assert [round(speed.rpm) for speed in result.possible] == [209, 391]
    assert result.wobble_hz is None


def _inspect(scene, folder):
    clip = write_clip(scene, folder / "fan.mp4")
    info = probe(clip)
    disc = suggest_disc(steady_images(early_images(clip, info)))
    return inspect_speed(clip, info, SpeedSetup(30, 3, disc, 400)).result


def test_a_guess_is_offered_but_never_counted():
    # 297 RPM is just under the limit of 300, where forwards and backwards look alike.
    scene = FanScene(rpm=297)
    result = measure_speed(collect(render(scene), scene.disc), 3, 380)
    assert result.verdict is Verdict.NOT_SURE
    assert result.rpm is None
    assert result.guess_rpm == pytest.approx(297, abs=3)


def test_every_speed_up_to_the_top_is_listed():
    # Four blades at 30 fps repeat every 450 RPM, so seven speeds fit below 1500.
    listed = possible_speeds(111.7, True, 30, 4, 1500)
    assert 1462 in [round(speed.rpm) for speed in listed]
    assert all(speed.rpm <= 1500 for speed in listed)
