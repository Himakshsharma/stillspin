import pytest
from conftest import grey

from stillspin.problems import ClipProblem
from stillspin.region import Area
from stillspin.vibration import measure_vibration
from stillspin.video import iter_grey_frames
from synth.fan import FanScene, render

BASE = {"rpm": 600, "capture_fps": 60, "duration_s": 4, "width_px": 640, "height_px": 480}


def vibration_of(scene: FanScene, still: Area | None = None, body: Area | None = None):
    return measure_vibration(
        grey(render(scene)),
        body or scene.body_area,
        still or scene.still_area,
        scene.disc,
        scene.rpm,
    )


@pytest.mark.parametrize("movement_px", [0.1, 0.5, 1.5])
def test_small_movement_is_recovered_while_the_camera_shakes(movement_px):
    reading = vibration_of(FanScene(**BASE, vibration_px=movement_px, shake_px=3))
    once_per_turn = reading.lines[0]
    assert once_per_turn.measurable
    assert once_per_turn.freq_hz == pytest.approx(10, abs=0.1)
    assert once_per_turn.amplitude_px == pytest.approx(movement_px, rel=0.05)
    assert reading.camera_range_px > 5


def test_second_multiple_is_separate_and_flicker_is_not_movement():
    scene = FanScene(
        **BASE,
        vibration_px=0.6,
        vibration_2x_px=0.3,
        shake_px=2,
        flicker_hz=100,
        flicker_depth=0.08,
    )
    first, second = vibration_of(scene).lines[:2]
    assert first.amplitude_px == pytest.approx(0.6, rel=0.05)
    assert second.amplitude_px == pytest.approx(0.3, rel=0.08)


def test_still_machine_has_no_measurable_vibration():
    reading = vibration_of(FanScene(**BASE, shake_px=3))
    assert not any(line.measurable for line in reading.lines)


def test_compression_can_only_hide_movement(clip_file):
    """Documented limit: H.264 smooths small movements, so files read low."""
    scene = FanScene(**BASE, vibration_px=0.5, shake_px=2)
    reading = measure_vibration(
        iter_grey_frames(clip_file(scene)), scene.body_area, scene.still_area, scene.disc, 600
    )
    assert 0.25 < reading.lines[0].amplitude_px < 0.53


@pytest.mark.parametrize(
    ("scene", "still", "reason"),
    [
        (FanScene(**BASE, plain_background=True), None, "still_too_plain"),
        (FanScene(**BASE, shake_px=19), Area(200, 60, 60, 30), "area_on_blades"),
        (FanScene(**BASE | {"height_px": 900}, shake_px=36), Area(60, 60, 72, 36), "camera_moved"),
        (FanScene(**BASE), Area(300, 390, 60, 30), "areas_overlap"),
        (FanScene(**BASE), Area(60, 60, 20, 10), "area_too_small"),
        (FanScene(**BASE), Area(0, 60, 60, 30), "still_near_edge"),
    ],
    ids=["plain wall", "on blades", "moving camera", "overlap", "tiny", "edge"],
)
def test_measurement_is_refused_with_a_reason(scene, still, reason):
    with pytest.raises(ClipProblem) as caught:
        vibration_of(scene, still)
    assert caught.value.reason.key == reason
