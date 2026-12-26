import pytest

from stillspin.region import Area, Disc
from ui.widgets import area_from, disc_from, disc_shape


def test_circle_survives_the_trip_to_the_browser_and_back():
    disc = Disc(120.25, 98.5, 75.75, 0.82, 12.5)
    assert disc_from(disc_shape(disc)) == disc


def test_circle_from_the_browser_is_kept_usable():
    disc = disc_from({"cx": 10, "cy": 10, "radius": 0, "squash": 0.01, "tilt_deg": 200})
    assert (disc.radius, disc.squash) == (5, 0.3)
    assert disc.tilt_deg == pytest.approx(20)


def test_boxes_are_twice_as_wide_as_high():
    assert area_from({"x": 5, "y": 6, "side": 20}) == Area(5, 6, 40, 20)
