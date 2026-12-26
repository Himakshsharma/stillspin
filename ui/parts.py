"""Pieces of the page: text blocks, tables and charts."""

from collections.abc import Sequence
from html import escape
from pathlib import Path
from typing import cast

import altair as alt
import numpy as np
from numpy.typing import NDArray

from stillspin.speed import SpeedResult
from stillspin.vibration import MovementLine
from ui.wording import Wording

INK = "#12211c"
SOFT = "#48605a"
BOTTLE = "#0f5a47"
RED = "#c92a22"


def stylesheet() -> str:
    return f"<style>{(Path(__file__).parent / 'style.css').read_text()}</style>"


def clip_line(title: str, detail: str) -> str:
    name = f'<div class="clip-name">{escape(title)}</div>'
    return f'{name}<div class="clip-detail">{escape(detail)}</div>'


def remark(*sentences: str, heading: str | None = None) -> str:
    lines = [f"<strong>{heading}</strong>"] if heading else []
    lines += [escape(sentence) for sentence in sentences]
    return '<div class="remark">' + "".join(f"<p>{line}</p>" for line in lines) + "</div>"


def small_print(sentence: str) -> str:
    return f'<p class="small-print">{escape(sentence)}</p>'


def answer(say: Wording, settled_rpm: float | None, margin_rpm: float, *sentences: str) -> str:
    if settled_rpm is None:
        figure = f'<span class="unsure">{say("not_sure")}</span>'
    else:
        # Rounded up, so the page never looks more exact than the reading is.
        margin = max(1, int(np.ceil(margin_rpm)))
        figure = (
            f'<span class="digits">{settled_rpm:.0f}</span><span class="unit">RPM ± {margin}</span>'
        )
    lines = "".join(f"<p>{escape(sentence)}</p>" for sentence in sentences)
    return f'<div class="answer">{figure}{lines}</div>'


def methods_table(say: Wording, result: SpeedResult) -> str:
    rows = ""
    for reading in result.readings:
        answer = say("no_answer") if reading.rpm is None else f"{reading.rpm:.1f} RPM"
        rows += (
            f"<tr><th scope='row'>{say(f'method_{reading.method}')}</th>"
            f"<td>{say(f'method_{reading.method}_how')}</td>"
            f"<td class='figure'>{answer}</td></tr>"
        )
    caption = f"<caption>{say('methods_heading')}</caption>"
    return f'<table class="ruled">{caption}<tbody>{rows}</tbody></table>'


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
        f"<th class='figure'>{say('line_floor')}</th></tr></thead><tbody>{rows}</tbody></table>"
    )


def amount(say: Wording, movement_px: float, mm_per_px: float | None) -> str:
    if mm_per_px is not None:
        return f"{movement_px * mm_per_px:.3f} mm"
    return f"{movement_px:.2f} {say('pixels')}"


def chart(
    points: Sequence[tuple[float, float]],
    x_name: str,
    y_name: str,
    marks: Sequence[tuple[float, float, str]] = (),
    floor: Sequence[tuple[float, float]] = (),
    floor_name: str = "",
) -> alt.LayerChart:
    """A line that shows its value under the pointer. `marks` are labelled peaks."""
    line_data = _rows(points)
    x_axis = alt.X("x:Q", title=x_name, scale=alt.Scale(nice=False), axis=alt.Axis(grid=False))
    y_axis = alt.Y("y:Q", title=y_name, scale=alt.Scale(zero=bool(floor)))
    nearest = alt.selection_point(nearest=True, on="pointermove", fields=["x"], empty=False)
    base = alt.Chart(line_data).encode(x=x_axis, y=y_axis)
    touched = base.mark_point(size=110, filled=True, color=RED).encode(
        opacity=alt.condition(nearest, alt.value(1), alt.value(0)),
        tooltip=[
            alt.Tooltip("x:Q", title=x_name, format=".3~r"),
            alt.Tooltip("y:Q", title=y_name, format=".3~r"),
        ],
    )
    layers = [base.mark_line(color=BOTTLE, strokeWidth=2, strokeJoin="round")]
    if floor:
        floor_data = _rows(floor)
        dashes = alt.Chart(floor_data).mark_line(color=SOFT, strokeDash=[5, 4], strokeWidth=1.3)
        end = alt.Chart(_rows(floor[-1:])).mark_text(align="right", dy=-9, color=SOFT, fontSize=14)
        layers += [dashes.encode(x="x:Q", y="y:Q")]
        layers += [end.encode(x="x:Q", y="y:Q", text=alt.value(floor_name))]
    if marks:
        peaks = alt.Chart(
            alt.InlineData([{"x": x, "y": y, "name": name} for x, y, name in marks])
        ).encode(x="x:Q", y="y:Q")
        layers += [peaks.mark_point(size=70, filled=True, color=RED, opacity=1)]
        layers += [
            peaks.mark_text(align="left", dx=9, fontSize=15, fontWeight=600, color=INK).encode(
                text="name:N"
            )
        ]
    layers += [touched.add_params(nearest)]
    drawing = alt.layer(*layers).properties(height=260).configure_view(stroke=None)
    styled = drawing.configure_axis(
        gridColor="#dfeae2",
        domainColor=SOFT,
        labelColor=SOFT,
        titleColor=SOFT,
        labelFontSize=13,
        titleFontSize=14,
        titleFontWeight=500,
    )
    return cast(alt.LayerChart, styled)


def _rows(points: Sequence[tuple[float, float]]) -> alt.InlineData:
    return alt.InlineData([{"x": x, "y": y} for x, y in points])


def thin_out(
    xs: NDArray[np.float64], ys: NDArray[np.float64], most: int = 300
) -> list[tuple[float, float]]:
    """Fewer points for drawing. Keeps the highest of each group so no peak is lost."""
    group = max(1, int(np.ceil(len(xs) / most)))
    kept = [start + int(np.argmax(ys[start : start + group])) for start in range(0, len(xs), group)]
    return [(float(xs[index]), float(ys[index])) for index in kept]
