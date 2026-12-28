"""Pieces of the page: text blocks, tables and charts."""

import base64
from collections.abc import Sequence
from html import escape
from pathlib import Path
from typing import cast

import altair as alt
import numpy as np
from numpy.typing import NDArray

from evaluation.field_log import ANGLES, LIGHTS, FieldTest
from evaluation.scoring import Score
from stillspin.jobcard import JobCard
from stillspin.passes import PassPicture
from stillspin.speed import SpeedResult
from stillspin.speed.aliasing import as_the_real_speed
from stillspin.vibration import MovementLine, VibrationReading
from ui.wording import Wording

WHITE = "#eceded"
PAGE = "#0f1113"
SOFT = "#b9bdc1"
GRID = "#3a3e42"
GREY = "#8d9398"
ORANGE = "#ff9333"
DRIFT_BELOW_HZ = 2.0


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


def passes(say: Wording, picture: PassPicture) -> str:
    source = base64.b64encode(picture.png).decode()
    middle_s = (picture.start_s + picture.end_s) / 2
    times = "".join(
        f"<span>{time_s:.2f} s</span>" for time_s in (picture.start_s, middle_s, picture.end_s)
    )
    return (
        f'<div class="passes"><div class="times">{times}</div>'
        f'<img src="data:image/png;base64,{source}" alt="{escape(say("passes_picture"))}">'
        '<div class="angles"><span>0°</span><span>180°</span><span>360°</span></div></div>'
    )


def headline(title: str, line: str) -> str:
    return f'<h1 class="question">{escape(title)}</h1><p class="lead">{escape(line)}</p>'


def answer(say: Wording, settled_rpm: float | None, result: SpeedResult, *sentences: str) -> str:
    if settled_rpm is None:
        figure = f'<span class="unsure">{_unsettled(say, result)}</span>'
    else:
        # Rounded up, so the page never looks more exact than the reading is.
        margin = max(1, int(np.ceil(result.uncertainty_rpm or 0)))
        figure = (
            f'<span class="digits">{settled_rpm:.0f}</span><span class="unit">RPM ± {margin}</span>'
        )
    lines = "".join(f"<p>{escape(sentence)}</p>" for sentence in sentences)
    return f'<div class="answer">{figure}{lines}</div>'


def _unsettled(say: Wording, result: SpeedResult) -> str:
    """The most that can be said without a settled speed."""
    speeds = [f"{speed.rpm:.0f}" for speed in result.possible]
    if len(speeds) == 2:
        return say("one_or_other", first=speeds[0], second=speeds[1])
    if any(reason.key == "speed_moving" for reason in result.reasons):
        return say("not_steady")
    if result.guess_rpm is not None:
        return say("guess", rpm=result.guess_rpm)
    return say("not_sure")


def movement_answer(
    say: Wording, size_px: float | None, mm_per_px: float | None, *sentences: str
) -> str:
    if size_px is None:
        figure = f'<span class="unsure">{say("too_small")}</span>'
    else:
        size, unit = amount(say, size_px, mm_per_px).split(" ")
        figure = f'<span class="digits">{size}</span>'
        figure += f'<span class="unit">{say("each_way", unit=unit)}</span>'
    lines = "".join(f"<p>{escape(sentence)}</p>" for sentence in sentences)
    return f'<div class="answer">{figure}{lines}</div>'


def real_speeds(say: Wording, result: SpeedResult, repeats: int, settled_rpm: float) -> str:
    """Each method's answer after the choice between speeds that look the same."""
    read = [reading.rpm for reading in result.readings if reading.rpm is not None]
    usual = float(np.median(read))
    rows = ""
    for reading in result.readings:
        if reading.rpm is not None:
            rpm = as_the_real_speed(reading.rpm, settled_rpm, usual, result.fps, repeats)
            rows += (
                f"<tr><th scope='row'>{say(f'method_{reading.method}')}</th>"
                f"<td class='figure'>{rpm:.1f}</td></tr>"
            )
    return f'<table class="ruled"><tbody>{rows}</tbody></table>'


def methods_table(say: Wording, result: SpeedResult) -> str:
    rows = ""
    others = [result.compared] if result.compared else []
    for reading in [*result.readings, *others]:
        answer = say("no_answer") if reading.rpm is None else f"{reading.rpm:.1f} RPM"
        voice = "vote_no" if reading in others else "vote_yes"
        rows += (
            f"<tr><th scope='row'>{say(f'method_{reading.method}')}</th>"
            f"<td>{say(f'method_{reading.method}_how')}</td>"
            f"<td>{say(voice)}</td><td class='figure'>{answer}</td></tr>"
        )
    return f'<table class="ruled"><tbody>{rows}</tbody></table>'


def turn_count(say: Wording, multiple: int) -> str:
    return say({1: "line_once", 2: "line_twice", 3: "line_thrice"}[multiple])


def movement_table(say: Wording, lines: Sequence[MovementLine], mm_per_px: float | None) -> str:
    rows = ""
    for line in lines:
        size = amount(say, line.amplitude_px, mm_per_px) if line.measurable else say("line_below")
        rows += (
            f"<tr><th scope='row'>{turn_count(say, line.multiple)}</th>"
            f"<td class='figure'>{line.freq_hz:.1f} Hz</td><td class='figure'>{size}</td>"
            f"<td class='figure'>{amount(say, line.floor_px, mm_per_px)}</td></tr>"
        )
    return (
        f"<table class='ruled'><thead><tr><th></th><th class='figure'>{say('hertz')}</th>"
        f"<th class='figure'>{say('line_amount')}</th>"
        f"<th class='figure'>{say('line_floor')}</th></tr></thead><tbody>{rows}</tbody></table>"
    )


def card_summary(say: Wording, card: JobCard) -> str:
    main = next((line for line in card.lines if line.multiple == 1), None)
    if main is None:
        movement = say("sheet_no_movement")
    elif main.measurable:
        movement = amount(say, main.amplitude_px, card.mm_per_px)
    else:
        movement = say("line_below")
    rows = "".join(
        f"<tr><th scope='row'>{name}</th><td>{escape(value)}</td></tr>"
        for name, value in (
            (say("sheet_machine"), card.machine),
            (say("sheet_date"), card.taken_at.replace("T", " ")),
            (say("sheet_speed"), f"{card.rpm:.0f} RPM"),
            (say("sheet_movement"), movement),
        )
    )
    return f'<table class="ruled"><tbody>{rows}</tbody></table>'


def progress(name: str, done: int, wanted: int) -> str:
    share = min(100, 100 * done / wanted)
    return (
        f'<div class="count"><div class="count-line"><span>{name}</span>'
        f"<b>{done} / {wanted}</b></div>"
        f'<div class="count-track"><div style="width:{share:.0f}%"></div></div></div>'
    )


def scores_table(say: Wording, scores: Sequence[Score]) -> str:
    rows = "".join(
        f"<tr><th scope='row'>{say(f'method_{one.method}')}</th>"
        f"<td class='figure'>{_percent(one.average_error_percent)}</td>"
        f"<td class='figure'>{_percent(one.worst_error_percent)}</td></tr>"
        for one in scores
    )
    return (
        f"<table class='ruled'><thead><tr><th></th><th class='figure'>{say('score_average')}</th>"
        f"<th class='figure'>{say('score_worst')}</th></tr></thead><tbody>{rows}</tbody></table>"
    )


def tests_table(say: Wording, tests: Sequence[FieldTest]) -> str:
    rows = "".join(
        f"<tr><th scope='row'>{escape(test.machine)}</th>"
        f"<td>{_choice(say, 'light', test.light)}</td><td>{_choice(say, 'angle', test.angle)}</td>"
        f"<td class='figure'>{test.reference_rpm:.0f}</td>"
        f"<td class='figure'>{say('not_sure') if test.combined is None else f'{test.combined:.0f}'}"
        f"</td><td class='figure'>{_percent(test.error_percent)}</td></tr>"
        for test in tests
    )
    heads = "".join(
        f"<th{style}>{say(key)}</th>"
        for key, style in (
            ("sheet_machine", ""),
            ("check_light", ""),
            ("check_angle", ""),
            ("test_real", " class='figure'"),
            ("test_measured", " class='figure'"),
            ("test_error", " class='figure'"),
        )
    )
    return (
        "<div class='wide'><table class='ruled'>"
        f"<thead><tr>{heads}</tr></thead><tbody>{rows}</tbody></table></div>"
    )


def _choice(say: Wording, group: str, value: str) -> str:
    """The wording of a choice, or the text itself if a log was written by hand."""
    known = {"light": LIGHTS, "angle": ANGLES}[group]
    return say(f"{group}_{value}") if value in known else escape(value)


def _percent(value: float | None) -> str:
    return "–" if value is None else f"{value:.1f}%"


def amount(say: Wording, movement_px: float, mm_per_px: float | None) -> str:
    if mm_per_px is not None:
        return f"{movement_px * mm_per_px:.3f} mm"
    return f"{movement_px:.2f} {say('pixels')}"


def chart(
    points: Sequence[tuple[float, float]],
    x_name: str,
    y_name: str,
    marks: Sequence[tuple[float, str]] = (),
    floor: Sequence[tuple[float, float]] = (),
    height: int = 260,
) -> alt.LayerChart:
    """A line that shows its value under the pointer. `marks` are labelled places on the x axis."""
    line_data = _rows(points)
    x_axis = alt.X("x:Q", title=x_name, scale=alt.Scale(nice=False), axis=alt.Axis(grid=False))
    y_axis = alt.Y("y:Q", title=y_name, scale=alt.Scale(zero=bool(floor)))
    nearest = alt.selection_point(nearest=True, on="pointermove", fields=["x"], empty=False)
    base = alt.Chart(line_data).encode(x=x_axis, y=y_axis)
    touched = base.mark_point(size=90, filled=True, color=ORANGE).encode(
        opacity=alt.condition(nearest, alt.value(1), alt.value(0)),
        tooltip=[
            alt.Tooltip("x:Q", title=x_name, format=".3~r"),
            alt.Tooltip("y:Q", title=y_name, format=".3~r"),
        ],
    )
    layers = [base.mark_line(color=WHITE, strokeWidth=1.75, strokeJoin="round")]
    if floor:
        floor_data = _rows(floor)
        dashes = alt.Chart(floor_data).mark_line(color=SOFT, strokeDash=[5, 4], strokeWidth=1.3)
        layers += [dashes.encode(x="x:Q", y="y:Q")]
    if marks:
        places = alt.Chart(alt.InlineData([{"x": x, "name": name} for x, name in marks]))
        layers += [places.mark_rule(color=ORANGE, strokeWidth=1.5).encode(x="x:Q")]
        names = places.mark_text(align="left", dx=6, fontSize=14, color=ORANGE)
        layers += [names.encode(x="x:Q", y=alt.value(8), text="name:N")]
    layers += [touched.add_params(nearest)]
    return _styled(alt.layer(*layers).properties(height=height))


def movement_chart(
    say: Wording,
    reading: VibrationReading,
    marks: Sequence[tuple[float, str]],
    mm_per_px: float | None = None,
    height: int = 260,
) -> alt.LayerChart:
    """Movement at each frequency, with the noise as a dashed line."""
    # The slow drift of a hand is far larger than any vibration and would flatten the rest.
    lowest_hz = min([DRIFT_BELOW_HZ, *(0.6 * freq_hz for freq_hz, _ in marks)])
    shown = reading.freqs_hz >= lowest_hz
    freqs_hz = reading.freqs_hz[shown]
    scale = mm_per_px or 1.0
    size, floor = reading.amplitude_px[shown] * scale, reading.floor_px[shown] * scale
    top = 1.4 * max(float(size.max()), float(np.median(floor)))
    return chart(
        thin_out(freqs_hz, size),
        say("hertz"),
        "mm" if mm_per_px else say("pixels"),
        marks,
        thin_out(freqs_hz, floor.clip(None, top)),
        height,
    )


def before_after_chart(say: Wording, before: JobCard, after: JobCard) -> alt.LayerChart:
    """Movement of both readings side by side, as a share of the size of the fan."""
    earlier = {line.multiple: line for line in before.lines}
    names = [say("slot_before"), say("slot_after")]
    rows = []
    for line in after.lines:
        old = earlier.get(line.multiple)
        if old is None or not (old.measurable or line.measurable):
            continue
        # Bringing both to the size of the later fan cancels a small change of distance.
        sizes = (old.amplitude_px * after.fan_radius_px / before.fan_radius_px, line.amplitude_px)
        for name, size, known in zip(names, sizes, (old, line), strict=True):
            rows.append(
                {
                    "line": turn_count(say, line.multiple),
                    "when": name,
                    "size": size,
                    "label": f"{size:.2f}" if known.measurable else say("line_below"),
                }
            )
    base = alt.Chart(alt.InlineData(rows)).encode(
        x=alt.X("line:N", title=None, sort=None, axis=alt.Axis(labelAngle=0)),
        xOffset=alt.XOffset("when:N", sort=names),
        y=alt.Y("size:Q", title=say("pixels"), axis=alt.Axis(tickCount=4)),
    )
    colours = alt.Scale(domain=names, range=[GREY, ORANGE])
    bars = base.mark_bar().encode(
        color=alt.Color("when:N", scale=colours, legend=alt.Legend(title=None, orient="top")),
        tooltip=[
            alt.Tooltip("when:N", title=" "),
            alt.Tooltip("label:N", title=say("line_amount")),
        ],
    )
    labels = base.mark_text(dy=-9, fontSize=14, color=WHITE).encode(text="label:N")
    return _styled(alt.layer(bars, labels).properties(height=300))


def scores_chart(say: Wording, scores: Sequence[Score]) -> alt.LayerChart:
    """How often each method was right, unsure or wrong."""
    kinds = [say("score_right"), say("score_unsure"), say("score_wrong")]
    rows = []
    for one in scores:
        counts = (one.answered - one.confidently_wrong, one.not_sure, one.confidently_wrong)
        for place, (kind, count) in enumerate(zip(kinds, counts, strict=True)):
            rows.append(
                {
                    "method": say(f"method_{one.method}"),
                    "kind": kind,
                    "place": place,
                    "count": count,
                    # A zero would sit on the border between two bars.
                    "label": str(count) if count else "",
                }
            )
    names = [say(f"method_{one.method}") for one in scores]
    base = alt.Chart(alt.InlineData(rows)).encode(
        y=alt.Y("method:N", title=None, sort=names, axis=alt.Axis(labelLimit=220)),
        order=alt.Order("place:Q"),
    )
    colours = alt.Scale(domain=kinds, range=[WHITE, GREY, ORANGE])
    bars = base.mark_bar(size=30).encode(
        x=alt.X("count:Q", title=say("score_clips"), axis=alt.Axis(tickMinStep=1, grid=False)),
        color=alt.Color(
            "kind:N", scale=colours, sort=kinds, legend=alt.Legend(title=None, orient="top")
        ),
        tooltip=[
            alt.Tooltip("method:N", title=" "),
            alt.Tooltip("kind:N", title=" "),
            alt.Tooltip("count:Q", title=say("score_clips")),
        ],
    )
    labels = base.mark_text(fontSize=15, fontWeight=600, color=PAGE).encode(
        x=alt.X("count:Q", stack="zero", bandPosition=0.5),
        text="label:N",
    )
    layers = alt.layer(bars, labels)
    return _styled(layers.properties(height=50 * len(names) + 60))


def _styled(drawing: alt.LayerChart | alt.FacetChart) -> alt.LayerChart:
    plain = (
        drawing.configure(background="transparent")
        .configure_view(stroke=None)
        .configure_legend(labelFontSize=14, labelColor=WHITE)
    )
    styled = plain.configure_axis(
        gridColor=GRID,
        domainColor=SOFT,
        labelColor=SOFT,
        titleColor=SOFT,
        labelFontSize=14,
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
