"""Measure generated clips with known answers: python -m evaluation.generated

These figures show that the arithmetic is right. They say little about real
machines, where light, dirt, lenses and compression are all worse.
"""

import csv
import tempfile
from collections.abc import Iterator, Mapping, Sequence
from dataclasses import dataclass, replace
from pathlib import Path

import numpy as np

from evaluation.scoring import (
    COMBINED,
    METHOD_NAMES,
    WRONG_SHARE,
    Score,
    answers,
    as_markdown,
    score,
)
from stillspin.inspection import SpeedSetup, inspect_speed, inspect_vibration
from stillspin.region import suggest_disc
from stillspin.speed import Verdict
from stillspin.steady import steady_images
from stillspin.video import early_images, probe
from synth.fan import FanScene, write_clip

Rows = Sequence[Mapping[str, str]]

RESULTS = Path(__file__).parent / "results"
SPEED_CLIPS = 120
HAND_HELD_CLIPS = 40
MACHINES = (
    # name, fastest speed, blade counts
    ("ceiling fan", 400, (3, 4)),
    ("table fan", 1500, (3, 4, 5)),
    ("motor fan", 3000, (3, 5, 7)),
)


@dataclass(frozen=True)
class Case:
    machine: str
    top_rpm: float
    scene: FanScene


def speed_cases(count: int) -> Iterator[Case]:
    """Random but repeatable conditions, some of them too hard on purpose."""
    pick = np.random.default_rng(2026)
    for index in range(count):
        machine, top_rpm, blade_counts = MACHINES[index % len(MACHINES)]
        fps = float(pick.choice([30, 60, 120, 240]))
        yield Case(
            machine,
            top_rpm,
            FanScene(
                rpm=round(float(pick.uniform(0.3, 1.0) * top_rpm), 1),
                blades=int(pick.choice(blade_counts)),
                capture_fps=fps,
                duration_s=6 if fps <= 60 else 3,
                clockwise=bool(pick.integers(2)),
                start_deg=float(pick.uniform(0, 360)),
                # Phones shorten the exposure as the frame rate rises.
                exposure_s=float(pick.uniform(0.1, 0.8)) / fps,
                readout_s=float(pick.uniform(0, 0.8)) / fps,
                noise_levels=float(pick.uniform(1, 12)),
                brightness=float(pick.uniform(0.3, 1.0)),
                squash=float(pick.uniform(0.6, 1.0)),
                tilt_deg=float(pick.uniform(0, 180)),
                flicker_hz=100.0,
                flicker_depth=float(pick.choice([0, 0.05, 0.12])),
                shake_px=float(pick.uniform(0, 4)),
                seed=index,
            ),
        )


def measure_speeds(folder: Path) -> None:
    rows = []
    for index, case in enumerate(speed_cases(SPEED_CLIPS)):
        path = write_clip(case.scene, folder / "speed.mp4", crf=24)
        info = probe(path)
        disc = suggest_disc(steady_images(early_images(path, info)))
        found: dict[str, float | None] = dict.fromkeys((*METHOD_NAMES, COMBINED))
        verdict, reasons, possible = "not_sure", "fan_not_found", ""
        if disc is not None:
            setup = SpeedSetup(case.scene.capture_fps, case.scene.blades, disc, case.top_rpm)
            result = inspect_speed(path, info, setup).result
            found = answers(result)
            verdict = str(result.verdict)
            reasons = " ".join(reason.key for reason in result.reasons)
            possible = " ".join(f"{speed.rpm:.0f}" for speed in result.possible)
        rows.append(
            {
                "clip": index,
                "machine": case.machine,
                "true_rpm": case.scene.rpm,
                "blades": case.scene.blades,
                "capture_fps": case.scene.capture_fps,
                "limit_rpm": round(30 * case.scene.capture_fps / case.scene.blades, 1),
                "verdict": verdict,
                "reasons": reasons,
                "possible_rpm": possible,
                **found,
            }
        )
    _write(RESULTS / "generated_speed.csv", rows)


def hand_held_cases(count: int) -> Iterator[Case]:
    """Ceiling fans filmed at 30 fps from the side, with a moving hand and little light."""
    pick = np.random.default_rng(29)
    for index in range(count):
        rpm = round(float(pick.uniform(120, 400)), 1)
        yield Case(
            "ceiling fan",
            400,
            FanScene(
                rpm=rpm,
                blades=3,
                width_px=960,
                height_px=720,
                clockwise=bool(pick.integers(2)),
                start_deg=float(pick.uniform(0, 360)),
                exposure_s=float(pick.uniform(1 / 120, 1 / 50)),
                readout_s=float(pick.uniform(0, 0.02)),
                noise_levels=float(pick.uniform(2, 6)),
                brightness=float(pick.uniform(0.4, 0.9)),
                squash=float(pick.uniform(0.65, 1.0)),
                tilt_deg=float(pick.uniform(0, 180)),
                flicker_hz=100.0,
                flicker_depth=float(pick.choice([0, 0.05])),
                shake_px=float(pick.uniform(0.5, 3)),
                shake_hz=float(pick.uniform(0.4, 1.5)),
                drift_px=float(pick.uniform(5, 40)),
                dark_boards=bool(pick.integers(2)),
                # Some hubs are too well balanced to tell anything.
                cap_wobble_px=float(pick.uniform(0, 1)),
                seed=1000 + index,
            ),
        )


def measure_hand_held(folder: Path) -> None:
    rows = []
    pairs: list[tuple[float, float | None]] = []
    for index, case in enumerate(hand_held_cases(HAND_HELD_CLIPS)):
        path = write_clip(case.scene, folder / "hand.mp4", crf=22)
        info = probe(path)
        disc = suggest_disc(steady_images(early_images(path, info)))
        verdict, reasons, possible, wobble = "not_sure", "fan_not_found", "", False
        rpm: float | None = None
        if disc is not None:
            setup = SpeedSetup(case.scene.capture_fps, case.scene.blades, disc, case.top_rpm)
            result = inspect_speed(path, info, setup).result
            verdict = str(result.verdict)
            reasons = " ".join(reason.key for reason in result.reasons)
            possible = " ".join(f"{speed.rpm:.0f}" for speed in result.possible)
            rpm = result.rpm if result.verdict is Verdict.AGREED else None
            wobble = result.wobble_hz is not None
        pairs.append((case.scene.rpm, rpm))
        rows.append(
            {
                "clip": index,
                "true_rpm": case.scene.rpm,
                "cap_wobble_px": round(case.scene.cap_wobble_px or 0, 2),
                "drift_px": round(case.scene.drift_px, 1),
                "dark_boards": case.scene.dark_boards,
                "verdict": verdict,
                "reasons": reasons,
                "possible_rpm": possible,
                "settled_by_hub": wobble,
                COMBINED: None if rpm is None else round(rpm, 2),
            }
        )
    _write(RESULTS / "generated_hand_held.csv", rows)
    table = as_markdown([score(COMBINED, pairs)])
    (RESULTS / "generated_hand_held_summary.md").write_text(table, encoding="utf-8")
    print(table)


def summarise_speeds() -> None:
    """Tables for the README, read back from the saved rows."""
    with (RESULTS / "generated_speed.csv").open(newline="", encoding="utf-8") as file:
        rows = list(csv.DictReader(file))
    below, above = split_by_limit(rows)
    table = "\n".join(
        (
            f"Below the limit of the clip ({len(below)} clips)\n",
            as_markdown(score_rows(below)),
            f"Above the limit ({len(above)} clips)\n",
            as_markdown(score_rows(above)),
            _limit_table(below, above),
        )
    )
    (RESULTS / "generated_speed_summary.md").write_text(table, encoding="utf-8")
    print(table)


def split_by_limit(rows: Rows) -> tuple[Rows, Rows]:
    """Clips whose frame rate was high enough for the fan, and clips where it was not."""
    below = [row for row in rows if float(row["true_rpm"]) <= float(row["limit_rpm"])]
    above = [row for row in rows if float(row["true_rpm"]) > float(row["limit_rpm"])]
    return below, above


def score_rows(rows: Rows) -> list[Score]:
    return [
        score(name, [(float(row["true_rpm"]), _number(row[name])) for row in rows])
        for name in (*METHOD_NAMES, COMBINED)
    ]


def _limit_table(below: Rows, above: Rows) -> str:
    """What the combined check said, for clips that could and could not be measured."""
    lines = [
        "| True speed | Clips | One speed | Several listed | True speed on the list | Not sure |",
        "|---|---|---|---|---|---|",
    ]
    for name, chosen in (("below the limit of the clip", below), ("above the limit", above)):
        several = [row for row in chosen if row["verdict"] == "several_possible"]
        listed = sum(
            any(
                abs(float(speed) - float(row["true_rpm"])) <= WRONG_SHARE * float(row["true_rpm"])
                for speed in row["possible_rpm"].split()
            )
            for row in several
        )
        agreed = sum(row["verdict"] == "agreed" for row in chosen)
        unsure = sum(row["verdict"] == "not_sure" for row in chosen)
        lines.append(
            f"| {name} | {len(chosen)} | {agreed} | {len(several)} | {listed} | {unsure} |"
        )
    return "\n".join(lines) + "\n"


def measure_vibrations(folder: Path) -> None:
    rows = []
    base = FanScene(
        rpm=1200, capture_fps=120, duration_s=4, width_px=640, height_px=480, shake_px=2
    )
    for crf in (14, 20, 26):
        for movement_px in (0.0, 0.1, 0.25, 0.5, 1.0, 2.0):
            scene = replace(base, vibration_px=movement_px)
            path = write_clip(scene, folder / "body.mp4", crf=crf)
            info = probe(path)
            setup = SpeedSetup(120, 3, scene.disc.scaled(info.analysis_scale))
            body = scene.body_area.scaled(info.analysis_scale)
            still = scene.still_area.scaled(info.analysis_scale)
            line = inspect_vibration(path, info, setup, body, still, 1200).lines[0]
            rows.append(
                {
                    "compression_crf": crf,
                    "true_px": movement_px,
                    "measured_px": round(line.amplitude_px, 3),
                    "noise_floor_px": round(line.floor_px, 3),
                    "measurable": line.measurable,
                }
            )
            print(rows[-1])
    _write(RESULTS / "generated_vibration.csv", rows)


def _write(path: Path, rows: Sequence[Mapping[str, object]]) -> None:
    with path.open("w", newline="", encoding="utf-8") as file:
        writer = csv.DictWriter(file, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)


def _number(value: str) -> float | None:
    return float(value) if value else None


def main() -> None:
    RESULTS.mkdir(exist_ok=True)
    with tempfile.TemporaryDirectory() as folder:
        measure_speeds(Path(folder))
        summarise_speeds()
        measure_hand_held(Path(folder))
        measure_vibrations(Path(folder))


if __name__ == "__main__":
    main()
