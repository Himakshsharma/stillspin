"""What one visitor has loaded and measured. Never shared between visitors."""

import hashlib
import os
import tomllib
from collections import OrderedDict
from dataclasses import dataclass, field
from io import BytesIO
from pathlib import Path

from stillspin.inspection import SpeedInspection, SpeedSetup, inspect_speed
from stillspin.region import Disc, suggest_disc
from stillspin.speed.aliasing import PossibleSpeed
from stillspin.store import MachineLog
from stillspin.vibration import VibrationReading
from stillspin.video import ClipInfo, ClipSource, Image, early_images, probe

PROJECT = Path(__file__).parent.parent
SAMPLES = PROJECT / "samples"
# A measured clip keeps about 1 MB of small pictures. Four allow going back and forth.
MOST_KEPT_RESULTS = 4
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
    found_disc: Disc | None
    sample: Sample | None = None

    @property
    def kind(self) -> str:
        return self.sample.kind if self.sample else "recorded"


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
    vibration_placement: tuple[object, ...] | None = None
    """Where the boxes were when the movement was measured."""
    kept: KeptSpeeds | None = None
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
        self.vibration_placement = None

    def speed(self, setup: SpeedSetup) -> SpeedInspection:
        if self.clip is None:
            raise RuntimeError("no clip is open")
        key = (self.clip.key, setup)
        if key not in self.results:
            self.results[key] = inspect_speed(self.clip.source, self.clip.info, setup)
            while len(self.results) > MOST_KEPT_RESULTS:
                self.results.popitem(last=False)
        return self.results[key]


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
    images = early_images(source, info)
    return LoadedClip(key, source, title, info, images[0], suggest_disc(images), sample)


def _log_path() -> Path | None:
    """A file on the visitor's own computer, or None when the app is hosted for others."""
    if CLOUD_FOLDER.is_dir() or os.environ.get("STILLSPIN_SESSION_LOG") == "1":
        return None
    return Path(os.environ.get("STILLSPIN_LOG", PROJECT / "data" / "machine_log.sqlite"))
