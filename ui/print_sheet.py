"""The job card as a page to print. It stands alone, without the app."""

from html import escape

from stillspin.jobcard import JobCard
from ui.parts import amount, turn_count
from ui.wording import Wording

PAGE_STYLE = """
<style>
  /* Dark on the screen like the app. On paper it turns black on white, which saves ink. */
  :root { --page: #0f1113; --text: #eceded; --soft: #b9bdc1; --line: #4b5055; }
  body { margin: 0; background: var(--page); color: var(--text); font: 400 11pt/1.45 "IBM Plex Sans", "Segoe UI", Arial, sans-serif; }
  main { max-width: 180mm; margin: 0 auto; padding: 10mm 6mm; }
  h1 { font-size: 20pt; line-height: 1.15; margin: 0 0 5mm; }
  h2 { font-size: 13pt; margin: 7mm 0 2mm; }
  table { width: 100%; border-collapse: collapse; border-top: 2pt solid var(--text); }
  th, td { border-bottom: 1px solid var(--line); padding: 2.5mm 3mm 2.5mm 0; text-align: left; vertical-align: top; }
  th { width: 32%; font-weight: 600; }
  .speed { font-size: 26pt; font-weight: 600; line-height: 1.1; }
  .notes { min-height: 22mm; white-space: pre-wrap; }
  svg { display: block; width: 100%; height: auto; }
  .small { color: var(--soft); margin-top: 6mm; }
  button { min-height: 46px; padding: 0 18px; margin-bottom: 6mm; font: inherit; }
  @media print {
    :root { --page: #fff; --text: #000; --soft: #444; --line: #aaa; }
    button { display: none; }
  }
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
        f"<title>{escape(card.machine)}</title>{PAGE_STYLE}</head><body><main>"
        f'<button onclick="print()">{say("sheet_print")}</button>'
        f"<h1>Stillspin: {say('sheet_title')}</h1>"
        f"<table>{form}"
        f'<tr><th>{say("sheet_notes")}</th><td class="notes">{escape(card.notes)}</td></tr>'
        f"</table>{_chart(say, card)}"
        f'<p class="small">{say("disclaimer")}</p></main></body></html>'
    )


def _movement(say: Wording, card: JobCard) -> str:
    if not card.lines:
        return say("sheet_no_movement")
    return "<br>".join(
        f"{turn_count(say, line.multiple)} ({line.freq_hz:.1f} Hz): "
        + (amount(say, line.amplitude_px, card.mm_per_px) if line.measurable else say("line_below"))
        for line in card.lines
    )


def _chart(say: Wording, card: JobCard) -> str:
    """The spectrum as plain SVG, because the page must work without the app."""
    if not card.spectrum:
        return ""
    width, height, base = 700.0, 190.0, 160.0
    last_hz = max(freq_hz for freq_hz, _ in card.spectrum)
    tallest = max(size for _, size in card.spectrum) or 1.0

    def place(freq_hz: float, size: float) -> tuple[float, float]:
        return width * freq_hz / last_hz, base - 130 * min(size / tallest, 1)

    line = " ".join(f"{x:.1f},{y:.1f}" for x, y in (place(*point) for point in card.spectrum))
    labels = ""
    for peak in card.lines:
        if peak.measurable:
            x, y = place(peak.freq_hz, peak.amplitude_px)
            labels += (
                f'<text x="{x + 6:.1f}" y="{y + 4:.1f}" font-weight="600">{peak.multiple}×</text>'
            )
    return (
        f"<h2>{say('spectrum_chart')}</h2>"
        f'<svg viewBox="0 0 {width:.0f} {height:.0f}" font-size="14" fill="currentColor">'
        f'<path d="M0 {base}H{width}" stroke="currentColor" stroke-opacity=".5"/>'
        f'<polyline points="{line}" fill="none" stroke="currentColor" stroke-width="1.6"/>{labels}'
        f'<text y="{height - 8}">0</text>'
        f'<text x="{width}" y="{height - 8}" text-anchor="end">{last_hz:.0f} Hz</text></svg>'
    )
