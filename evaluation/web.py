"""Measure real fan videos found online: python -m evaluation.web FOLDER

evaluation/web_clips.csv says where each video comes from. The videos belong to
other people, so they are not in the repository. Nobody measured these fans, so
the check is a second way of reading the same video: the rhythm of one small spot
that a blade crosses, taken from the full-size frames without looking for the fan.
"""

import csv
import sys
from collections.abc import Sequence
from pathlib import Path

import numpy as np

from stillspin.inspection import SpeedSetup, inspect_speed, inspect_vibration, look_for_fan
from stillspin.places import find_places
from stillspin.problems import ClipProblem
from stillspin.speed import blades_in_view
from stillspin.video import iter_grey_frames, probe

FOLDER = Path(__file__).parent
CEILING_FAN_RPM = 400
SPOT_PX = 6
SLOWEST_HZ = 0.6


def measure_row(row: dict[str, str], folder: Path) -> dict[str, object]:
    path = folder / row["file"]
    blades = int(row["blades"])
    info = probe(path)
    pictures, disc = look_for_fan(path, info)
    if disc is None:
        return {"file": row["file"], "verdict": "not_sure", "reasons": "fan_not_found"}
    setup = SpeedSetup(info.likely_capture_fps, blades, disc, CEILING_FAN_RPM)
    result = inspect_speed(path, info, setup).result
    part_s = result.steady_part_s
    spot_rpm: float | None = None
    # While the speed changes, one rhythm for the whole clip means nothing.
    if result.possible:
        x, y = (int(number) for number in row["spot"].split())
        spot_rpm = one_spot_rpm(path, x, y, blades, part_s)

    hub_px: float | None = None
    hub_note = "no hub to follow"
    places = find_places(pictures, disc)
    if places is not None:
        rpm = result.possible[0].rpm if result.possible else None
        try:
            reading = inspect_vibration(path, info, setup, places.hub, places.still, rpm, part_s)
        except ClipProblem as problem:
            hub_note = problem.reason.key
        else:
            line = reading.lines[0] if reading.lines else None
            hub_px = line.amplitude_px if line and line.measurable else None
            hub_note = f"{line.freq_hz * 60:.1f} RPM" if hub_px and line else "below the noise"
    return {
        "file": row["file"],
        "blades_seen": blades_in_view(path, disc) or "",
        "verdict": str(result.verdict),
        "possible_rpm": " ".join(f"{speed.rpm:.1f}" for speed in result.possible),
        "from_s": f"{part_s[0]:.1f}" if part_s else "",
        "to_s": f"{part_s[1]:.1f}" if part_s else "",
        "one_spot_rpm": f"{spot_rpm:.1f}" if spot_rpm else "",
        "hub_px": f"{hub_px:.2f}" if hub_px else "",
        "hub_note": hub_note,
        "reasons": " ".join(reason.key for reason in result.reasons),
    }


def one_spot_rpm(
    path: Path, x: int, y: int, blades: int, part_s: tuple[float, float] | None
) -> float:
    """The strongest rhythm at one place, as if it came from passing blades."""
    start_s, end_s = part_s or (0.0, np.inf)
    times_s, levels = [], []
    for frame in iter_grey_frames(path):
        if start_s <= frame.time_s <= end_s:
            spot = frame.image[y - SPOT_PX : y + SPOT_PX + 1, x - SPOT_PX : x + SPOT_PX + 1]
            times_s.append(frame.time_s)
            levels.append(float(spot.mean()))
    changes = np.array(levels) - np.mean(levels)
    size = 8 * len(changes)
    strength = np.abs(np.fft.rfft(changes * np.hanning(len(changes)), size))
    freqs_hz = np.fft.rfftfreq(size, float(np.median(np.diff(times_s))))
    strength[freqs_hz < SLOWEST_HZ] = 0
    return float(freqs_hz[np.argmax(strength)]) * 60 / blades


def main(arguments: Sequence[str]) -> None:
    if len(arguments) != 1:
        raise SystemExit("Usage: python -m evaluation.web FOLDER_WITH_THE_VIDEOS")
    with (FOLDER / "web_clips.csv").open(newline="", encoding="utf-8") as file:
        rows = [measure_row(row, Path(arguments[0])) for row in csv.DictReader(file)]
    names = list(dict.fromkeys(name for row in rows for name in row))
    with (FOLDER / "results" / "web_clips.csv").open("w", newline="", encoding="utf-8") as file:
        writer = csv.DictWriter(file, names, restval="")
        writer.writeheader()
        writer.writerows(rows)
    for row in rows:
        print(row)


if __name__ == "__main__":
    main(sys.argv[1:])
