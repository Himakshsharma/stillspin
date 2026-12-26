"""Measure the recorded clips: python -m evaluation.real

Reads evaluation/clips.csv and the videos in evaluation/clips/. Writes one row
for each clip and one summary for each split, so that the machines used for
tuning are never mixed with the machines used for the reported result.
"""

import csv
from pathlib import Path

from evaluation.scoring import COMBINED, METHOD_NAMES, answers, as_markdown, score
from stillspin.inspection import SpeedSetup, inspect_speed
from stillspin.problems import ClipProblem
from stillspin.region import suggest_disc
from stillspin.video import early_images, probe

FOLDER = Path(__file__).parent
SPLITS = ("tune", "test")


def measure_row(row: dict[str, str]) -> dict[str, object]:
    path = FOLDER / "clips" / row["file"]
    found: dict[str, float | None] = dict.fromkeys((*METHOD_NAMES, COMBINED))
    try:
        info = probe(path)
        disc = suggest_disc(early_images(path, info))
        if disc is None:
            verdict, reasons = "not_sure", "fan_not_found"
        else:
            setup = SpeedSetup(
                capture_fps=float(row["capture_fps"]),
                blades=int(row["blades"]),
                disc=disc,
                top_rpm=float(row["top_rpm"]) if row["top_rpm"] else None,
                marker_colour=row["marker_colour"] or None,
            )
            result = inspect_speed(path, info, setup).result
            found = answers(result)
            verdict = str(result.verdict)
            reasons = " ".join(reason.key for reason in result.reasons)
    except ClipProblem as problem:
        verdict, reasons = "refused", problem.reason.key
    return {**row, "verdict": verdict, "reasons": reasons, **found}


def main() -> None:
    with (FOLDER / "clips.csv").open(newline="", encoding="utf-8") as file:
        rows = list(csv.DictReader(file))
    if not rows:
        print("evaluation/clips.csv has no clips yet. See docs/recording-guide.md.")
        return
    tuned, tested = ({row["machine"] for row in rows if row["split"] == split} for split in SPLITS)
    shared = tuned & tested
    if shared:
        raise SystemExit(f"These machines are in both splits: {', '.join(sorted(shared))}")

    measured = []
    for row in rows:
        measured.append(measure_row(row))
        print(f"{row['file']}: {measured[-1]['verdict']} {measured[-1]['reasons']}")

    results = FOLDER / "results"
    with (results / "real_clips.csv").open("w", newline="", encoding="utf-8") as file:
        writer = csv.DictWriter(file, fieldnames=list(measured[0]))
        writer.writeheader()
        writer.writerows(measured)
    for split in SPLITS:
        chosen = [row for row in measured if row["split"] == split]
        if not chosen:
            continue
        scores = [
            score(name, [(float(str(row["reference_rpm"])), _number(row[name])) for row in chosen])
            for name in (*METHOD_NAMES, COMBINED)
        ]
        table = as_markdown(scores)
        (results / f"real_{split}_summary.md").write_text(table, encoding="utf-8")
        print(f"\n{split}\n{table}")


def _number(value: object) -> float | None:
    return float(value) if isinstance(value, float) else None


if __name__ == "__main__":
    main()
