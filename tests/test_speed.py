import numpy as np
import pytest
from conftest import speed_of
from hypothesis import HealthCheck, given, settings
from hypothesis import strategies as st

from stillspin.speed import Verdict, collect
from stillspin.speed.brightness_fft import measure as measure_by_fft
from stillspin.speed.compare import AGREEMENT_SHARE, METHODS
from synth.fan import FanScene, render

FAST_CAMERA = {"capture_fps": 240, "duration_s": 3}


@pytest.mark.parametrize(
    ("scene", "top_rpm"),
    [
        (FanScene(rpm=210), 380),
        (FanScene(rpm=210, clockwise=False), 380),
        (FanScene(rpm=1240, **FAST_CAMERA), 1500),
        (FanScene(rpm=215, capture_fps=60, exposure_s=1 / 60), 400),
        (FanScene(rpm=210, squash=0.7, tilt_deg=30), 380),
        (FanScene(rpm=210, shake_px=6), 380),
        (FanScene(rpm=210, brightness=0.15, noise_levels=8), 380),
        (FanScene(rpm=210, dropped_frames=tuple(range(20, 170, 13))), 380),
        (FanScene(rpm=210, flicker_hz=100, flicker_depth=0.1, readout_s=0.02), 380),
        # The flicker folds down to 10 Hz, exactly where the blades are.
        (FanScene(rpm=200, flicker_hz=100, flicker_depth=0.1), 380),
        (FanScene(rpm=30), 380),
    ],
    ids=[
        "plain",
        "anticlockwise",
        "slow motion",
        "long exposure",
        "from the side",
        "camera shake",
        "dark and noisy",
        "missing frames",
        "flicker",
        "flicker on top of the blades",
        "very slow",
    ],
)
def test_known_speed_is_found(scene, top_rpm):
    result = speed_of(scene, top_rpm=top_rpm)
    assert result.verdict is Verdict.AGREED
    assert result.rpm == pytest.approx(scene.rpm, rel=0.005)
    assert abs(result.rpm - scene.rpm) <= max(result.uncertainty_rpm, 0.5)
    assert result.clockwise is scene.clockwise


@pytest.mark.parametrize("blades", [2, 3, 4, 5, 7])
def test_each_method_alone(blades):
    scene = FanScene(rpm=160, blades=blades, capture_fps=60)
    signals = collect(render(scene), scene.disc)
    for method in METHODS:
        reading = method.measure(signals, blades)
        assert reading.rpm == pytest.approx(160, rel=AGREEMENT_SHARE / 2), reading.method


def test_worked_example_from_the_docs():
    """A 3-blade fan at 300 RPM passes 15 times a second."""
    scene = FanScene(rpm=300, capture_fps=120, duration_s=4)
    signals = collect(render(scene), scene.disc)
    assert measure_by_fft(signals, blades=1).rpm / 60 == pytest.approx(15, abs=0.05)


@pytest.mark.parametrize(
    ("scene", "colour"),
    [
        (FanScene(rpm=600, marker_bgr=(30, 30, 220)), "red"),
        (FanScene(rpm=333, blades=5, marker_bgr=(200, 60, 20)), "blue"),
    ],
)
def test_marker_mode_counts_whole_turns(scene, colour):
    result = speed_of(scene, top_rpm=800, marker_colour=colour)
    assert result.verdict is Verdict.AGREED
    assert result.rpm == pytest.approx(scene.rpm, rel=0.005)
    assert result.limit_rpm == pytest.approx(900)


@pytest.mark.parametrize(
    ("scene", "blades", "reason"),
    [
        (FanScene(rpm=0), 3, "no_movement"),
        (FanScene(rpm=0, flicker_hz=100, flicker_depth=0.2), 3, "no_movement"),
        # 600 RPM with 3 blades moves exactly one blade gap per frame at 30 fps.
        (FanScene(rpm=600), 3, "no_movement"),
        (FanScene(rpm=300), 3, "too_near_limit"),
        (FanScene(rpm=210, blades=4), 3, "blade_count"),
        (FanScene(rpm=200, rpm_change=60), 3, "speed_changed"),
        (FanScene(rpm=8), 3, "too_few_turns"),
    ],
    ids=[
        "stopped",
        "only flicker",
        "frozen",
        "at limit",
        "wrong blades",
        "speeding up",
        "too slow",
    ],
)
def test_not_sure_with_the_right_reason(scene, blades, reason):
    result = speed_of(scene, blades=blades, top_rpm=380)
    assert result.verdict is Verdict.NOT_SURE
    assert result.rpm is None
    assert reason in [found.key for found in result.reasons]


@settings(max_examples=8, deadline=None, suppress_health_check=[HealthCheck.too_slow])
@given(
    brightness=st.floats(0.35, 1.1),
    scale=st.floats(0.6, 1.4),
    start_deg=st.floats(0, 360),
    rpm=st.floats(60, 270),
)
def test_light_size_and_start_angle_do_not_matter(brightness, scale, start_deg, rpm):
    scene = FanScene(
        rpm=rpm,
        duration_s=5,
        brightness=brightness,
        start_deg=start_deg,
        width_px=2 * round(200 * scale),
        height_px=2 * round(150 * scale),
    )
    result = speed_of(scene, top_rpm=300)
    assert result.rpm == pytest.approx(rpm, abs=max(AGREEMENT_SHARE * rpm, 1.5))


@settings(max_examples=12, deadline=None, suppress_health_check=[HealthCheck.too_slow])
@given(rpm=st.floats(310, 3000), blades=st.integers(2, 6))
def test_speed_above_the_limit_is_never_stated_as_certain(rpm, blades):
    """At 30 fps every one of these is too fast for the camera."""
    scene = FanScene(rpm=rpm, blades=blades, duration_s=4, width_px=320, height_px=240)
    result = speed_of(scene, top_rpm=3000)
    if rpm <= result.limit_rpm:
        return
    assert result.verdict is not Verdict.AGREED
    if result.verdict is Verdict.SEVERAL_POSSIBLE:
        step_rpm = 60 * 30 / blades
        misses = [
            abs((rpm - speed.rpm + step_rpm / 2) % step_rpm - step_rpm / 2)
            for speed in result.possible
            if speed.clockwise
        ]
        assert not misses or min(misses) < 0.02 * step_rpm


def test_two_clips_at_different_rates_settle_the_speed():
    from stillspin.speed.aliasing import in_both

    slow = speed_of(FanScene(rpm=700, capture_fps=30), top_rpm=1500)
    other = speed_of(FanScene(rpm=700, capture_fps=48), top_rpm=1500)
    assert len(slow.possible) > 1
    assert len(other.possible) > 1
    shared = in_both(slow.possible, other.possible)
    assert [round(speed.rpm) for speed in shared] == [700]


def test_noise_gives_no_speed():
    result = speed_of(FanScene(rpm=0, noise_levels=60, plain_background=True), top_rpm=3000)
    assert result.verdict is Verdict.NOT_SURE
    assert all(np.isnan(reading.rpm or np.nan) for reading in result.readings)


def test_optical_flow_is_close_on_small_turns_and_lost_on_large_ones():
    """Why it is compared but does not vote."""
    slow = speed_of(FanScene(rpm=60, capture_fps=60), top_rpm=400)
    fast = speed_of(FanScene(rpm=280, capture_fps=30), top_rpm=300)
    assert slow.compared.rpm == pytest.approx(60, rel=0.1)
    assert fast.compared.rpm is None or abs(fast.compared.rpm - 280) > 50


def test_optical_flow_has_no_say_in_the_verdict():
    result = speed_of(FanScene(rpm=1240, **FAST_CAMERA), top_rpm=1500)
    assert result.compared.rpm != pytest.approx(1240, rel=AGREEMENT_SHARE)
    assert result.verdict is Verdict.AGREED
