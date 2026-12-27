"""Keep a reading: for the comparison, in the log, as a file or on paper."""

from datetime import datetime
from zoneinfo import ZoneInfo

import streamlit as st

from stillspin.inspection import SpeedSetup
from stillspin.jobcard import JobCard, SavedLine
from stillspin.speed import SpeedResult
from ui import parts
from ui.flow.clip import file_name
from ui.print_sheet import printable_sheet
from ui.visit import LoadedClip, Visit, go_to
from ui.wording import Wording


def keep_reading(
    say: Wording,
    visit: Visit,
    clip: LoadedClip,
    setup: SpeedSetup,
    result: SpeedResult,
    rpm: float | None,
) -> None:
    if rpm is None:
        st.write(say("card_unsettled"))
        return
    if visit.vibration is None:
        st.html(parts.remark(say("keep_no_shaking")))
    # The same name is needed on both sides of a comparison, so offer the one in use.
    known = clip.sample.machine if clip.sample else (visit.before.machine if visit.before else "")
    machine = st.text_input(
        say("card_machine"),
        known,
        max_chars=80,
        help=say("card_machine_help"),
        key=f"machine-{clip.key}",
    ).strip()
    if not machine:
        st.write(say("card_name_missing"))
        return
    notes = st.text_area(say("card_notes"), max_chars=2000, height=80, key=f"notes-{clip.key}")
    card = make_card(visit, clip, setup, result, rpm, machine, notes)
    with st.container(horizontal=True):
        if st.button(say("keep_before"), type="primary"):
            visit.before = card
            go_to("changed")
        if st.button(say("keep_after"), type="primary"):
            visit.after = card
            go_to("changed")
        if st.button(say("card_save")):
            visit.log.add(card)
            st.toast(say("card_saved"))
        name = file_name(machine, card.taken_at)
        st.download_button(say("card_download"), card.to_json(), f"{name}.json", "application/json")
        st.download_button(
            say("card_print"), printable_sheet(say, card), f"{name}.html", "text/html"
        )
    if visit.log_path is None:
        st.html(parts.small_print(say("log_session")))
    else:
        st.html(parts.small_print(say("log_local", path=visit.log_path)))


def make_card(
    visit: Visit,
    clip: LoadedClip,
    setup: SpeedSetup,
    result: SpeedResult,
    rpm: float,
    machine: str,
    notes: str = "",
) -> JobCard:
    reading = visit.vibration
    lines, spectrum = [], []
    if reading is not None:
        lines = [
            SavedLine(line.multiple, line.freq_hz, line.amplitude_px, line.floor_px)
            for line in reading.lines
        ]
        spectrum = [
            (round(freq_hz, 2), round(size_px, 4))
            for freq_hz, size_px in parts.thin_out(reading.freqs_hz, reading.amplitude_px, 150)
        ]
    return JobCard(
        machine=machine,
        taken_at=now().replace(tzinfo=None).isoformat(timespec="minutes"),
        capture_fps=result.fps,
        blades=setup.blades,
        rpm=rpm,
        uncertainty_rpm=result.uncertainty_rpm or 0.0,
        fan_radius_px=setup.disc.radius / clip.info.analysis_scale,
        squash=setup.disc.squash,
        clip_kind=clip.kind,
        mm_per_px=visit.vibration_mm_per_px,
        lines=lines,
        spectrum=spectrum,
        notes=notes,
    )


def now() -> datetime:
    # The server may be in another country. The browser knows the visitor's time zone.
    zone = st.context.timezone
    return datetime.now(ZoneInfo(zone) if zone else None)
