from itertools import islice

import numpy as np
import pytest

from stillspin.freeze import PREVIEW_FRAMES, PreviewRecorder, crop_to_fan, stacked, turn_back
from stillspin.video import probe
from synth.fan import FanScene, render


def blade_contrast(scene: FanScene, trial_rpm: float) -> float:
    """Difference between blade and wall in the average of all turned-back frames."""
    picture = stacked(islice(render(scene), 60), scene.disc, trial_rpm, scene.clockwise)
    rows, columns = np.mgrid[0 : picture.shape[0], 0 : picture.shape[1]].astype(float)
    distance = np.hypot(columns - scene.disc.cx, rows - scene.disc.cy) / scene.disc.radius
    ring = (distance > 0.4) & (distance < 0.55 * scene.squash + 0.1)
    return float(picture[ring].std())


@pytest.mark.parametrize(
    "scene",
    [
        FanScene(rpm=210),
        FanScene(rpm=210, clockwise=False),
        FanScene(rpm=210, squash=0.75, tilt_deg=30),
    ],
    ids=["clockwise", "anticlockwise", "from the side"],
)
def test_blades_stand_still_only_at_the_right_speed(scene):
    right = blade_contrast(scene, 210)
    assert right > 3 * blade_contrast(scene, 230)


def test_a_confused_speed_also_stands_still():
    """The reason why the freeze check cannot replace the aliasing check."""
    scene = FanScene(rpm=210)
    assert blade_contrast(scene, 210 + 600) == pytest.approx(blade_contrast(scene, 210), rel=0.05)


def test_wall_outside_the_fan_is_left_alone():
    scene = FanScene()
    image = next(render(scene)).image
    turned = turn_back(image, scene.disc, 40)
    assert np.array_equal(turned[:20], image[:20])
    assert not np.array_equal(turned, image)


def test_preview_is_small_and_spread_out(clip_file):
    scene = FanScene(capture_fps=60, duration_s=5)
    info = probe(clip_file(scene))
    recorder = PreviewRecorder.for_clip(scene.disc, info, 60)
    assert sum(1 for _ in recorder.watch(render(scene))) == 300
    assert len(recorder.pictures) == PREVIEW_FRAMES
    assert recorder.times_s[-1] > 3.5
    assert sum(len(picture) for picture in recorder.pictures) < 2e6


def test_crop_follows_the_fan():
    scene = FanScene(width_px=640, height_px=480)
    crop, disc = crop_to_fan(next(render(scene)).image, scene.disc)
    assert max(crop.shape) <= 340
    # The hub is the only mid-grey patch in the scene.
    assert crop[round(disc.cy), round(disc.cx)].mean() == pytest.approx(120, abs=8)
