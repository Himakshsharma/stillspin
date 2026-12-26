"""The job card as a page to print. It stands alone, without the app."""

from html import escape

from stillspin.jobcard import JobCard
from ui.parts import Mark, amount, strip_chart, stylesheet
from ui.wording import Wording

PAGE_STYLE = """
<style>
  body { margin: 0; background: #fff; color: #1c1f22; font: 400 11pt/1.4 "Barlow", "Segoe UI", Arial, sans-serif; }
  main { max-width: 180mm; margin: 0 auto; padding: 10mm 6mm; }
  h1 { font: 700 22pt/1.1 "Barlow Condensed", "Arial Narrow", sans-serif; margin: 0 0 4mm; }
  table.form { width: 100%; border-collapse: collapse; border: 2px solid #1c1f22; }
  table.form th, table.form td { border: 1px solid #8d8f88; padding: 2.5mm 3mm; text-align: left; vertical-align: top; }
  table.form th { width: 32%; font: 600 12pt/1.3 "Barlow Condensed", "Arial Narrow", sans-serif; }
  .speed { font-size: 24pt; font-weight: 600; line-height: 1.1; }
  .notes { min-height: 22mm; white-space: pre-wrap; }
  button { min-height: 46px; padding: 0 18px; margin-bottom: 6mm; font: inherit; }
  @media print { button { display: none; } .chart .paper { print-color-adjust: exact; -webkit-print-color-adjust: exact; } }
</style>
"""


def printable_sheet(say: Wording, card: JobCard) -> str:
    rows = [
        (say("sheet_machine"), f"{escape(card.machine)} ({say(card.clip_kind).lower()})"),
        (say("sheet_date"), card.taken_at.replace("T", " ")),
        (say("sheet_fps"), f"{card.capture_fps:.0f} fps"),
        (say("sheet_blades"), str(card.blades)),
        (
            say("sheet_speed"),
            f'<span class="speed">{card.rpm:.0f} RPM</span> ± {max(1, round(card.uncertainty_rpm))}',
        ),
        (say("sheet_movement"), _movement(say, card)),
    ]
    form = "".join(f"<tr><th>{name}</th><td>{value}</td></tr>" for name, value in rows)
    return (
        f'<!doctype html><html lang="{say.language}"><head><meta charset="utf-8">'
        '<meta name="viewport" content="width=device-width">'
        f"<title>{escape(card.machine)}</title>{stylesheet()}{PAGE_STYLE}</head><body><main>"
        f'<button onclick="print()">{say("sheet_print")}</button>'
        f"<h1>Stillspin: {say('sheet_title')}</h1>"
        f'<table class="form">{form}'
        f'<tr><th>{say("sheet_notes")}</th><td class="notes">{escape(card.notes)}</td></tr>'
        f"</table>{_chart(say, card)}"
        f'<p class="small-print">{say("disclaimer")}</p></main></body></html>'
    )


def _movement(say: Wording, card: JobCard) -> str:
    if not card.lines:
        return say("sheet_no_movement")
    return "<br>".join(
        f"{say('line_multiple', multiple=line.multiple)} ({line.freq_hz:.1f} Hz): "
        + (amount(say, line.amplitude_px, card.mm_per_px) if line.measurable else say("line_below"))
        for line in card.lines
    )


def _chart(say: Wording, card: JobCard) -> str:
    if not card.spectrum:
        return ""
    marks = [
        Mark(line.freq_hz, f"{line.multiple}×", line.amplitude_px)
        for line in card.lines
        if line.measurable
    ]
    return strip_chart(say("spectrum_chart"), card.spectrum, say("hertz"), say("pixels"), marks)
