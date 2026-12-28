"""What one visitor has loaded and measured. Never shared between visitors."""

import hashlib
import os
import tomllib
from collections import OrderedDict
from dataclasses import asdict, dataclass, field
from io import BytesIO
from pathlib import Path
from typing import NoReturn

import streamlit as st

from evaluation.field_log import FieldTest, from_csv
from stillspin.inspection import SpeedInspection, SpeedSetup, inspect_speed, look_for_fan
from stillspin.jobcard import JobCard
from stillspin.places import Places, find_places
from stillspin.region import Area, Disc
from stillspin.speed import blades_in_view
from stillspin.speed.aliasing import PossibleSpeed
from stillspin.store import MachineLog
from stillspin.vibration import VibrationReading
from stillspin.video import ClipInfo, ClipSource, Image, first_image, probe

PROJECT = Path(__file__).parent.parent
SAMPLES = PROJECT / "samples"
PUBLISHED_TESTS = PROJECT / "evaluation" / "results" / "real_clips.csv"
# A measured clip keeps about 1 MB of small pictures. Four allow going back and forth.
MOST_KEPT_RESULTS = 4
# Enough for a sharp picture on a phone, and a small part of a megabyte as JPEG.
SHARP_SIDE_PX = 1280
# Streamlit Community Cloud checks the repository out here.
CLOUD_FOLDER = Path("/mount/src")


@dataclass(frozen=True)
class Sample:
    file: str
    kind: str
    title: str
    detail: str
    machine: str
    capture_fps: float
    blades: int
    top_rpm: float
    body: tuple[float, float, float] | None = None
    still: tuple[float, float, float] | None = None

    @property
    def path(self) -> Path:
        return SAMPLES / self.file


@dataclass
class LoadedClip:
    key: str
    source: ClipSource
    title: str
    info: ClipInfo
    picture: Image
    """The first frame at the size that is used for measuring."""
    sharp_picture: Image
    found_disc: Disc | None
    found_blades: int | None = None
    places: Places | None = None
    sample: Sample | None = None

    @property
    def kind(self) -> str:
        if self.sample:
            return self.sample.kind
        return "generated" if self.info.generated else "recorded"


@dataclass(frozen=True)
class KeptSpeeds:
    """Possible speeds from a first clip, waiting for a second one."""

    clip_key: str
    fps: float
    possible: list[PossibleSpeed]


@dataclass
class Visit:
    log: MachineLog
    log_path: Path | None
    clip: LoadedClip | None = None
    setup: SpeedSetup | None = None
    vibration: VibrationReading | None = None
    vibration_mm_per_px: float | None = None
    vibration_body: Area | None = None
    """The box on the machine when the movement was measured."""
    kept: KeptSpeeds | None = None
    before: JobCard | None = None
    after: JobCard | None = None
    loaded_tests: str | None = None
    """The last test log that was read in, so that it is not read twice."""
    results: OrderedDict[tuple[str, SpeedSetup], SpeedInspection] = field(
        default_factory=OrderedDict
    )

    def open_clip(self, clip: LoadedClip) -> None:
        self.clip = clip
        self.setup = None
        self.forget_vibration()

    def close_clip(self) -> None:
        self.clip = None
        self.setup = None
        self.forget_vibration()

    def forget_vibration(self) -> None:
        self.vibration = None
        self.vibration_mm_per_px = None
        self.vibration_body = None

    def speed(self, setup: SpeedSetup) -> SpeedInspection:
        if self.clip is None:
            raise RuntimeError("no clip is open")
        key = (self.clip.key, setup)
        if key not in self.results:
            self.results[key] = inspect_speed(self.clip.source, self.clip.info, setup)
            while len(self.results) > MOST_KEPT_RESULTS:
                self.results.popitem(last=False)
        return self.results[key]

    def tests(self) -> list[FieldTest]:
        """Published tests of the project first, then the ones added on this page."""
        return [*_published_tests(), *(FieldTest(**row) for row in self.log.tests())]

    def add_test(self, test: FieldTest) -> None:
        self.log.add_test(asdict(test))

    @property
    def has_own_tests(self) -> bool:
        return bool(self.log.tests())


def go_to(page: str) -> NoReturn:
    """Open another page. The switch itself happens before the menu is drawn again."""
    st.session_state["next_page"] = page
    st.rerun()


def chosen_page() -> None:
    if "next_page" in st.session_state:
        st.session_state["page"] = st.session_state.pop("next_page")


def new_visit() -> Visit:
    path = _log_path()
    return Visit(MachineLog(path), path)


def load_samples() -> list[Sample]:
    with (SAMPLES / "samples.toml").open("rb") as file:
        return [Sample(**entry) for entry in tomllib.load(file)["sample"]]


def open_sample(sample: Sample) -> LoadedClip:
    return _load(sample.path, sample.file, sample.title, sample)


def open_upload(upload: BytesIO, name: str) -> LoadedClip:
    upload.seek(0)
    key = hashlib.file_digest(upload, "sha256").hexdigest()
    return _load(upload, key, name)


def _load(source: ClipSource, key: str, title: str, sample: Sample | None = None) -> LoadedClip:
    info = probe(source)
    images, disc = look_for_fan(source, info)
    # A sample says how many blades it has.
    blades = blades_in_view(source, disc) if disc and sample is None else None
    places = find_places(images, disc) if disc and sample is None else None
    sharp = first_image(source, SHARP_SIDE_PX)
    return LoadedClip(key, source, title, info, images[0], sharp, disc, blades, places, sample)


def _published_tests() -> list[FieldTest]:
    if not PUBLISHED_TESTS.exists():
        return []
    return from_csv(PUBLISHED_TESTS.read_text(encoding="utf-8"))


def _log_path() -> Path | None:
    """A file on the visitor's own computer, or None when the app is hosted for others."""
    if CLOUD_FOLDER.is_dir() or os.environ.get("STILLSPIN_SESSION_LOG") == "1":
        return None
    return Path(os.environ.get("STILLSPIN_LOG", PROJECT / "data" / "machine_log.sqlite"))
