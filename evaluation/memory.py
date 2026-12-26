"""Peak memory with the largest allowed clip: python -m evaluation.memory

Runs in its own process, so the figure is the whole Python program and not only
the clip. Memory reading uses `resource`, which Windows does not have.
"""

import resource
import subprocess
import sys
import tempfile
import time
from io import BytesIO
from pathlib import Path

from stillspin.inspection import SpeedSetup, inspect_speed, inspect_vibration
from stillspin.region import Area, suggest_disc
from stillspin.video import MAX_FRAMES, early_images, probe
from synth.fan import FanScene, write_clip

RESULT = Path(__file__).parent / "results" / "memory.md"


def make_largest_clip(folder: Path) -> Path:
    """1080p, 240 fps, ten seconds. A short scene is enlarged and repeated."""
    scene = FanScene(
        rpm=1200, capture_fps=240, duration_s=1, width_px=640, height_px=360, vibration_px=0.5
    )
    short = write_clip(scene, folder / "short.mp4", crf=14)
    largest = folder / "largest.mp4"
    subprocess.run(
        ["ffmpeg", "-v", "error", "-y", "-stream_loop", "9", "-i", str(short)]
        + ["-vf", "scale=1920:1080", "-frames:v", str(MAX_FRAMES)]
        + ["-c:v", "libx264", "-preset", "ultrafast", "-b:v", "70M", str(largest)],
        check=True,
    )
    return largest


def measure(path: Path) -> None:
    upload = BytesIO(path.read_bytes())
    started = time.perf_counter()
    info = probe(upload)
    disc = suggest_disc(early_images(upload, info))
    if disc is None:
        raise SystemExit("the fan was not found")
    setup = SpeedSetup(240, 3, disc, 1500)
    result = inspect_speed(upload, info, setup).result
    speed_s = time.perf_counter() - started
    body, still = Area(200, 217, 80, 40), Area(20, 217, 80, 40)
    inspect_vibration(upload, info, setup, body, still, 1200)
    total_s = time.perf_counter() - started
    peak_mb = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024
    report = (
        f"Clip: {info.width_px}x{info.height_px}, {info.frame_count} frames, "
        f"{len(upload.getvalue()) / 1024**2:.0f} MB\n\n"
        f"Speed verdict: {result.verdict}\n\n"
        f"Peak memory of the process: {peak_mb:.0f} MB\n\n"
        f"Time for speed: {speed_s:.0f} s. Time for speed and vibration: {total_s:.0f} s\n"
    )
    RESULT.write_text(report, encoding="utf-8")
    print(report)


def main() -> None:
    if len(sys.argv) > 1:
        measure(Path(sys.argv[1]))
        return
    with tempfile.TemporaryDirectory() as folder:
        path = make_largest_clip(Path(folder))
        subprocess.run([sys.executable, "-m", "evaluation.memory", str(path)], check=True)


if __name__ == "__main__":
    main()
