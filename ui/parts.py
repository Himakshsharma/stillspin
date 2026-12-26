"""Pieces of the inspection sheet, as HTML."""

import base64
from collections.abc import Sequence
from dataclasses import dataclass
from html import escape
from pathlib import Path

import cv2
import numpy as np
from numpy.typing import NDArray

from stillspin.region import Area, Disc
from stillspin.speed import SpeedResult, Verdict
from stillspin.vibration import MovementLine
from stillspin.video import Image
from ui.wording import Wording

ORANGE_BGR = (19, 106, 255)
INK_BGR = (34, 31, 28)
PAPER_BGR = (250, 254, 255)


def stylesheet() -> str:
    return f"<style>{(Path(__file__).parent / 'style.css').read_text()}</style>"


def sheet_head(say: Wording, date: str) -> str:
    return (
        '<div class="sheet-head"><div><div class="name">Stillspin</div>'
        f'<div class="about">{say("title_line")}</div></div>'
        f'<div class="stamp-box"><div class="field-label">{say("date")}</div>'
        f'<div class="stamp">{date}</div></div></div>'
    )


def step(number: int, title: str) -> str:
    return f'<div class="step"><b>{number}</b><h2>{title}</h2></div>'


def clip_line(title: str, detail: str, kind: str) -> str:
    return (
        f'<div class="clip-name">{escape(title)}</div>'
        f'<div class="clip-detail">{escape(detail)} <span class="kind">{kind}</span></div>'
    )


def remark(*sentences: str, heading: str | None = None) -> str:
    lines = [f"<strong>{heading}</strong>"] if heading else []
    lines += [escape(sentence) for sentence in sentences]
    return '<div class="remark">' + "".join(f"<p>{line}</p>" for line in lines) + "</div>"


def small_print(sentence: str) -> str:
    return f'<p class="small-print">{escape(sentence)}</p>'


def rating_plate(
    say: Wording, result: SpeedResult, blades: int, marker_mode: bool, settled_rpm: float | None
) -> str:
    if settled_rpm is None:
        figure = f'<span class="unsure">{say("not_sure")}</span>'
    else:
        # Rounded up, so the plate never looks more exact than the reading is.
        margin = max(1, int(np.ceil(result.uncertainty_rpm or 0)))
        figure = (
            f'<span class="digits">{settled_rpm:.0f}</span><span class="unit">RPM ± {margin}</span>'
        )
    turning = "–"
    if result.verdict is Verdict.AGREED and result.clockwise is not None:
        turning = say("clockwise" if result.clockwise else "anticlockwise")
    cells = [
        (say("plate_mark"), "1") if marker_mode else (say("plate_blades"), str(blades)),
        (say("plate_fps"), f"{result.fps:.0f} fps"),
        (say("plate_direction"), turning),
        (say("plate_limit"), f"{result.limit_rpm:.0f} RPM"),
    ]
    rows = "".join(f"<div><dt>{name}</dt><dd>{value}</dd></div>" for name, value in cells)
    return (
        f'<div class="plate"><div class="field-label">{say("plate_speed")}</div>'
        f'<div class="rpm">{figure}</div><dl>{rows}</dl></div>'
    )


def methods_table(say: Wording, result: SpeedResult) -> str:
    rows = ""
    for reading in result.readings:
        answer = say("no_answer") if reading.rpm is None else f"{reading.rpm:.1f} RPM"
        rows += (
            f"<tr><th scope='row'>{say(f'method_{reading.method}')}</th>"
            f"<td>{say(f'method_{reading.method}_how')}</td>"
            f"<td class='figure'>{answer}</td></tr>"
        )
    return f'<table class="ruled"><caption>{say("methods_heading")}</caption>{rows}</table>'


def movement_table(say: Wording, lines: Sequence[MovementLine], mm_per_px: float | None) -> str:
    rows = ""
    for line in lines:
        size = amount(say, line.amplitude_px, mm_per_px) if line.measurable else say("line_below")
        rows += (
            f"<tr><th scope='row'>{say('line_multiple', multiple=line.multiple)}</th>"
            f"<td class='figure'>{line.freq_hz:.1f} Hz</td><td class='figure'>{size}</td>"
            f"<td class='figure'>{amount(say, line.floor_px, mm_per_px)}</td></tr>"
        )
    return (
        f"<table class='ruled'><thead><tr><th></th><th class='figure'>{say('hertz')}</th>"
        f"<th class='figure'>{say('line_amount')}</th>"
        f"<th class='figure'>{say('line_floor')}</th></tr></thead>{rows}</table>"
    )


def amount(say: Wording, movement_px: float, mm_per_px: float | None) -> str:
    if mm_per_px is not None:
        return f"{movement_px * mm_per_px:.3f} mm"
    return f"{movement_px:.2f} {say('pixels')}"


@dataclass(frozen=True)
class Mark:
    """A label tied to one x position, with an optional line down the paper."""

    x: float
    text: str
    y: float | None = None
    ruled: bool = False


def strip_chart(
    title: str,
    points: Sequence[tuple[float, float]],
    x_unit: str,
    y_unit: str = "",
    marks: Sequence[Mark] = (),
    floor: Sequence[tuple[float, float]] = (),
    floor_name: str = "",
) -> str:
    """One ink line on recorder paper, labelled on the line itself.

    The drawing stretches with the page. The labels are HTML, so they keep
    their size on a phone.
    """
    xs = np.array([x for x, _ in points])
    ys = np.array([y for _, y in points])
    x_low, x_high = float(xs.min()), float(xs.max())
    y_low, y_high = float(ys.min()), float(ys.max())
    if floor:
        y_low = 0.0
    room = (y_high - y_low) or 1.0
    y_high += 0.28 * room
    y_low -= 0.0 if floor else 0.12 * room

    def across(x: float) -> float:
        return 100 * (x - x_low) / ((x_high - x_low) or 1)

    def down(y: float) -> float:
        return 100 - 100 * (min(y, y_high) - y_low) / (y_high - y_low)

    def path(line: Sequence[tuple[float, float]]) -> str:
        return " ".join(f"{across(x):.2f},{down(y):.2f}" for x, y in line)

    drawing, tags = "", ""
    if floor:
        drawing += (
            f'<polyline points="{path(floor)}" fill="none" stroke="#5b5f5c" '
            'stroke-width="1" stroke-dasharray="4 3" vector-effect="non-scaling-stroke"/>'
        )
        tags += f'<span class="tag quiet" style="right:4px;bottom:4px">- - {floor_name}</span>'
    for mark in marks:
        left = across(mark.x)
        if mark.ruled:
            drawing += (
                f'<line x1="{left:.2f}" x2="{left:.2f}" y1="0" y2="100" stroke="#ff6a13" '
                'stroke-width="1.5" vector-effect="non-scaling-stroke"/>'
            )
        # Labels in the right half hang to the left of their point, so none is cut off.
        side = (
            f"left:calc({left:.2f}% + 5px)" if left < 55 else f"right:calc({100 - left:.2f}% + 5px)"
        )
        height = "4px" if mark.y is None else f"max(4px, calc({down(mark.y):.2f}% - 24px))"
        tags += f'<span class="tag" style="{side};top:{height}">{mark.text}</span>'
    drawing += (
        f'<polyline points="{path(points)}" fill="none" stroke="#1c1f22" stroke-width="1.6" '
        'stroke-linejoin="round" vector-effect="non-scaling-stroke"/>'
    )
    heading = f"{title} ({y_unit})" if y_unit else title
    svg = (
        '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 100 100" '
        f'preserveAspectRatio="none">{drawing}</svg>'
    )
    # Streamlit removes inline SVG, but a picture made from the same text is allowed.
    ink = f"data:image/svg+xml;base64,{base64.b64encode(svg.encode()).decode()}"
    return (
        f'<figure class="chart"><figcaption>{heading}</figcaption>'
        f'<div class="paper"><img src="{ink}" alt="">{tags}</div>'
        f'<div class="axis"><span>{x_low:.3g}</span><span>{x_high:.3g} {x_unit}</span></div>'
        "</figure>"
    )


def thin_out(
    xs: NDArray[np.float64], ys: NDArray[np.float64], most: int = 300
) -> list[tuple[float, float]]:
    """Fewer points for drawing. Keeps the highest of each group so no peak is lost."""
    group = max(1, int(np.ceil(len(xs) / most)))
    kept = [start + int(np.argmax(ys[start : start + group])) for start in range(0, len(xs), group)]
    return [(float(xs[index]), float(ys[index])) for index in kept]


def draw_disc(image: Image, disc: Disc) -> Image:
    picture = image.copy()
    centre = (round(disc.cx), round(disc.cy))
    axes = (round(disc.radius), round(disc.radius * disc.squash))
    cv2.ellipse(picture, centre, axes, disc.tilt_deg, 0, 360, PAPER_BGR, 5, cv2.LINE_AA)
    cv2.ellipse(picture, centre, axes, disc.tilt_deg, 0, 360, ORANGE_BGR, 2, cv2.LINE_AA)
    cv2.drawMarker(picture, centre, PAPER_BGR, cv2.MARKER_CROSS, 18, 5)
    cv2.drawMarker(picture, centre, ORANGE_BGR, cv2.MARKER_CROSS, 18, 2)
    return picture


def draw_areas(
    image: Image, disc: Disc, areas: dict[str, Area], ruler: tuple[float, float, float] | None
) -> Image:
    picture = draw_disc(image, disc)
    for name, area in areas.items():
        top_left = (round(area.x), round(area.y))
        bottom_right = (round(area.x + area.width), round(area.y + area.height))
        cv2.rectangle(picture, top_left, bottom_right, PAPER_BGR, 4)
        cv2.rectangle(picture, top_left, bottom_right, INK_BGR, 2)
        _tag(picture, name, (top_left[0], top_left[1] - 6))
    if ruler is not None:
        left, right, height = (round(value) for value in ruler)
        cv2.line(picture, (left, height), (right, height), PAPER_BGR, 5)
        cv2.line(picture, (left, height), (right, height), ORANGE_BGR, 2)
        for end in (left, right):
            cv2.line(picture, (end, height - 8), (end, height + 8), ORANGE_BGR, 2)
    return picture


def _tag(picture: Image, text: str, corner: tuple[int, int]) -> None:
    font, size = cv2.FONT_HERSHEY_SIMPLEX, 0.45
    (width, height), _ = cv2.getTextSize(text, font, size, 1)
    left, base = corner
    cv2.rectangle(picture, (left, base - height - 5), (left + width + 8, base + 4), PAPER_BGR, -1)
    cv2.putText(picture, text, (left + 4, base - 1), font, size, INK_BGR, 1, cv2.LINE_AA)
