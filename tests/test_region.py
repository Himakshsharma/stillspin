from itertools import islice

import numpy as np
import pytest

from stillspin.region import Area, Disc, suggest_disc
from stillspin.video import early_images, probe
from synth.fan import FanScene, render


def images_of(scene: FanScene):
    return [frame.image for frame in islice(render(scene), 48)]


@pytest.mark.parametrize(
    "scene",
    [
        FanScene(rpm=210),
        FanScene(rpm=210, squash=0.7, tilt_deg=35),
        FanScene(rpm=300, blades=5, shake_px=3, flicker_hz=100, flicker_depth=0.1),
    ],
    ids=["facing", "from the side", "shake and flicker"],
)
def test_fan_is_found(scene):
    found = suggest_disc(images_of(scene))
    assert found is not None
    assert found.cx == pytest.approx(scene.disc.cx, abs=4)
    assert found.cy == pytest.approx(scene.disc.cy, abs=4)
    assert found.radius == pytest.approx(scene.disc.radius, rel=0.06)
    assert found.squash == pytest.approx(scene.squash, abs=0.07)


def test_stopped_fan_is_not_guessed():
    assert suggest_disc(images_of(FanScene(rpm=0))) is None


def test_flicker_alone_is_not_a_fan():
    scene = FanScene(rpm=0, flicker_hz=100 / 7, flicker_depth=0.2)
    assert suggest_disc(images_of(scene)) is None


def test_oval_holds_points_on_its_long_axis_only():
    disc = Disc(100, 100, 50, squash=0.5, tilt_deg=90)
    x, y = np.array([100.0, 140.0]), np.array([140.0, 100.0])
    assert disc.contains(x, y).tolist() == [True, False]


def test_area_checks():
    area = Area(10, 10, 40, 20)
    assert area.overlaps(Area(45, 25, 10, 10))
    assert not area.overlaps(Area(50, 10, 10, 10))
    assert area.touches_disc(Disc(60, 20, 15))
    assert not area.fits(45, 100)


def test_picking_frames_does_not_freeze_the_fan(clip_file):
    """At 1200 RPM, frames 8 apart in a 240 fps clip all look the same."""
    path = clip_file(FanScene(rpm=1200, capture_fps=240, duration_s=1.7))
    assert suggest_disc(early_images(path, probe(path))) is not None
