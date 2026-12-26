"""Draw the diagrams in how-it-works.md from real signals: python docs/make_diagrams.py"""

import sys
from pathlib import Path

import matplotlib.pyplot as plt
import numpy as np

sys.path.insert(0, str(Path(__file__).parent.parent))

from stillspin.speed import collect
from stillspin.speed.autocorrelation import _self_match
from stillspin.speed.polar_tracking import follow
from stillspin.speed.signals import point_signals
from stillspin.speed.spectrum import blade_spectrum
from synth.fan import FanScene, render

IMAGES = Path(__file__).parent / "images"
INK, ORANGE, RULE = "#1c1f22", "#d9540a", "#cfcdc0"
# The worked example: 3 blades at 300 RPM is 15 blade passes a second.
SCENE = FanScene(rpm=300, capture_fps=120, duration_s=4)


def sheet(title: str, x_name: str, y_name: str):
    figure, axes = plt.subplots(figsize=(8, 3), layout="constrained")
    axes.set_title(title, loc="left", color=INK, fontsize=12)
    axes.set_xlabel(x_name)
    axes.set_ylabel(y_name)
    axes.grid(color=RULE, linewidth=0.6)
    axes.spines[["top", "right"]].set_visible(False)
    return figure, axes


def save(figure, name: str) -> None:
    figure.savefig(IMAGES / f"{name}.png", dpi=130, facecolor="white")
    plt.close(figure)


def main() -> None:
    signals = collect(render(SCENE), SCENE.disc)
    points, _, fps = point_signals(signals, SCENE.blades)
    spectrum = blade_spectrum(signals, SCENE.blades)

    figure, (left, right) = plt.subplots(1, 2, figsize=(8, 3), layout="constrained")
    shown = 48
    left.plot(np.arange(shown) / fps, 100 * points[:shown, 0], color=INK)
    left.set(xlabel="seconds", ylabel="change of brightness, %")
    left.set_title("One point on the blade circle", loc="left", fontsize=12)
    level = np.sqrt(spectrum.power / spectrum.power.max())
    right.plot(spectrum.freqs_hz, level, color=INK)
    right.annotate("15 Hz\n60 × 15 / 3 = 300 RPM", (15, 1), (22, 0.75), color=ORANGE)
    right.set(xlabel="Hz", ylabel="share of the peak", xlim=(0, 60))
    right.set_title("Its spectrum", loc="left", fontsize=12)
    for axes in (left, right):
        axes.grid(color=RULE, linewidth=0.6)
        axes.spines[["top", "right"]].set_visible(False)
    save(figure, "brightness-fft")

    match, steps_per_s = _self_match(spectrum)
    lags_s = np.arange(len(match)) / steps_per_s
    shown = lags_s < 0.3
    figure, axes = sheet("Match between the signal and a delayed copy", "delay, seconds", "match")
    axes.plot(lags_s[shown], match[shown], color=INK)
    for count, name in enumerate(("one blade", "two blades", "one turn"), start=1):
        axes.annotate(name, (count / 15, 1.05), color=ORANGE, ha="center")
    axes.set_ylim(-1.1, 1.3)
    save(figure, "autocorrelation")

    figure, (left, right) = plt.subplots(
        1, 2, figsize=(8, 3), layout="constrained", width_ratios=[3, 2]
    )
    middle = signals.strips.shape[1] // 2
    left.imshow(signals.strips[:36, middle], cmap="gray", aspect="auto", interpolation="nearest")
    left.set(xlabel="angle around the circle, degrees", ylabel="frame")
    left.set_title("One ring of the polar strip, frame by frame", loc="left", fontsize=12)
    turning = follow(signals, SCENE.blades)
    assert turning is not None
    right.plot(turning.frame_times_s, turning.angle_deg / 360, color=INK)
    right.annotate("slope = 5 turns a second\n= 300 RPM", (0.3, 15), color=ORANGE)
    right.set(xlabel="seconds", ylabel="turns so far")
    right.grid(color=RULE, linewidth=0.6)
    right.spines[["top", "right"]].set_visible(False)
    save(figure, "polar-tracking")

    figure, axes = sheet("What a 30 fps camera reports for a 3-blade fan", "true RPM", "seen RPM")
    true_rpm = np.linspace(0, 1200, 2000)
    axes.plot(true_rpm, np.abs((true_rpm + 300) % 600 - 300), color=INK)
    for rpm in (210, 390, 810, 990):
        axes.plot([rpm], [210], "o", color=ORANGE)
        axes.annotate(f"{rpm}", (rpm, 243), color=ORANGE, ha="center")
    axes.set_ylim(0, 340)
    save(figure, "aliasing")


if __name__ == "__main__":
    main()
