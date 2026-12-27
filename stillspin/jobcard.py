"""One saved reading, and a fair comparison with an earlier one."""

import json
from dataclasses import asdict, dataclass, field
from datetime import datetime

from stillspin.problems import ClipProblem, Reason
from stillspin.vibration import MULTIPLES

FORMAT = "stillspin-job-card"
VERSION = 1

# Beyond these differences the two clips do not show the machine the same way.
FAIR_DISTANCE_SHARE = 0.15
FAIR_SQUASH = 0.08
FAIR_FRAME_RATE_SHARE = 0.05
# Vibration rises steeply with speed, so even a small change of speed matters.
FAIR_SPEED_SHARE = 0.05


@dataclass(frozen=True)
class SavedLine:
    multiple: int
    freq_hz: float
    amplitude_px: float
    floor_px: float

    @property
    def measurable(self) -> bool:
        return self.amplitude_px > self.floor_px


@dataclass(frozen=True)
class JobCard:
    machine: str
    taken_at: str
    """Local date and time, ISO format, to the minute."""
    capture_fps: float
    blades: int
    rpm: float
    uncertainty_rpm: float
    fan_radius_px: float
    """At the clip's full size. A smaller fan means that the camera was further away."""
    squash: float
    clip_kind: str = "recorded"
    mm_per_px: float | None = None
    lines: list[SavedLine] = field(default_factory=list)
    spectrum: list[tuple[float, float]] = field(default_factory=list)
    """Frequency in Hz and movement in px, thinned out for a small chart."""
    notes: str = ""

    def to_json(self) -> str:
        return json.dumps(
            {"format": FORMAT, "version": VERSION, **asdict(self)}, indent=2, ensure_ascii=False
        )

    @classmethod
    def from_json(cls, text: str) -> "JobCard":
        """Load a card. A file can be edited by hand, so every field is checked."""
        try:
            fields = json.loads(text)
            if fields.pop("format") != FORMAT or fields.pop("version") != VERSION:
                raise ClipProblem("not_a_job_card")
            card = cls(
                machine=str(fields["machine"])[:80],
                taken_at=datetime.fromisoformat(fields["taken_at"]).isoformat(timespec="minutes"),
                capture_fps=_positive(fields["capture_fps"]),
                blades=int(_positive(fields["blades"])),
                rpm=_positive(fields["rpm"]),
                uncertainty_rpm=float(fields["uncertainty_rpm"]),
                fan_radius_px=_positive(fields["fan_radius_px"]),
                squash=_positive(fields["squash"]),
                clip_kind=str(fields["clip_kind"])[:20],
                mm_per_px=None if fields["mm_per_px"] is None else _positive(fields["mm_per_px"]),
                lines=[
                    SavedLine(
                        _known_multiple(line["multiple"]),
                        _positive(line["freq_hz"]),
                        float(line["amplitude_px"]),
                        _positive(line["floor_px"]),
                    )
                    for line in fields["lines"]
                ],
                spectrum=[(float(freq), float(size)) for freq, size in fields["spectrum"]],
                notes=str(fields["notes"])[:2000],
            )
        except (AttributeError, KeyError, TypeError, ValueError) as error:
            raise ClipProblem("not_a_job_card") from error
        return card


@dataclass(frozen=True)
class LineChange:
    multiple: int
    ratio: float | None
    """New movement divided by old. None when one of the two was below its noise floor."""
    was_measurable: bool
    is_measurable: bool


@dataclass(frozen=True)
class Comparison:
    rpm_change: float
    changes: list[LineChange]
    warnings: list[Reason]


def compare(earlier: JobCard, later: JobCard) -> Comparison:
    if _same_name(earlier.machine) != _same_name(later.machine):
        raise ClipProblem("different_machine")
    earlier_lines = {line.multiple: line for line in earlier.lines}
    changes = []
    for line in later.lines:
        before = earlier_lines.get(line.multiple)
        if before is None:
            continue
        ratio = None
        if before.measurable and line.measurable:
            # Movement as a share of the fan's size cancels a small change of distance.
            ratio = (line.amplitude_px / later.fan_radius_px) / (
                before.amplitude_px / earlier.fan_radius_px
            )
        changes.append(LineChange(line.multiple, ratio, before.measurable, line.measurable))
    return Comparison(later.rpm - earlier.rpm, changes, _fairness_warnings(earlier, later))


def _fairness_warnings(earlier: JobCard, later: JobCard) -> list[Reason]:
    warnings = []
    if _differs(earlier.fan_radius_px, later.fan_radius_px, FAIR_DISTANCE_SHARE):
        warnings.append(Reason("distance_differs"))
    if abs(earlier.squash - later.squash) > FAIR_SQUASH:
        warnings.append(Reason("angle_differs"))
    if _differs(earlier.capture_fps, later.capture_fps, FAIR_FRAME_RATE_SHARE):
        warnings.append(
            Reason("frame_rate_differs", {"before": earlier.capture_fps, "now": later.capture_fps})
        )
    if _differs(earlier.rpm, later.rpm, FAIR_SPEED_SHARE):
        warnings.append(Reason("speed_differs", {"before": earlier.rpm, "now": later.rpm}))
    return warnings


def _differs(before: float, now: float, share: float) -> bool:
    return abs(now - before) > share * before


def _same_name(name: str) -> str:
    return " ".join(name.casefold().split())


def _known_multiple(value: object) -> int:
    if value not in MULTIPLES:
        raise ValueError(f"unknown multiple {value!r}")
    return int(value)


def _positive(value: object) -> float:
    number = float(value)  # type: ignore[arg-type]
    if not 0 < number < 1e9:
        raise ValueError(f"expected a positive number, got {value!r}")
    return number
