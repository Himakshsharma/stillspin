import subprocess
from io import BytesIO

import numpy as np
import pytest

from stillspin import video
from stillspin.problems import ClipProblem
from stillspin.video import early_images, iter_frames, probe
from synth.fan import FanScene

SHORT = FanScene(duration_s=3, width_px=320, height_px=240)


def test_normal_clip_keeps_its_own_timing(clip_file):
    info = probe(clip_file(SHORT))
    assert (info.width_px, info.height_px, info.frame_count) == (320, 240, 90)
    assert info.playback_fps == pytest.approx(30, rel=1e-3)
    assert info.tagged_capture_fps is None
    # 29.97 typed as 30 must not stretch the timestamps.
    assert info.time_scale(30.02) == 1.0


def test_slow_motion_is_found_and_played_back_to_real_time(clip_file):
    path = clip_file(FanScene(capture_fps=240, duration_s=0.5, width_px=320), playback_fps=30)
    info = probe(path)
    assert info.playback_fps == pytest.approx(30, rel=1e-3)
    assert info.likely_capture_fps == pytest.approx(240)
    times_s = [frame.time_s for frame in iter_frames(path, info.time_scale(240))]
    assert np.diff(times_s) == pytest.approx(1 / 240, rel=0.02)


def test_missing_frames_are_counted(clip_file):
    scene = FanScene(duration_s=3, width_px=320, height_px=240, dropped_frames=(20, 21, 50))
    info = probe(clip_file(scene))
    assert info.dropped_frames == 3
    assert info.playback_fps == pytest.approx(30, rel=1e-3)


def test_clip_can_be_read_from_memory(clip_file):
    upload = BytesIO(clip_file(SHORT).read_bytes())
    info = probe(upload)
    assert len(early_images(upload, info)) == 48
    assert sum(1 for _ in iter_frames(upload)) == 90


@pytest.mark.parametrize("stored_turn", [90, 180, 270])
def test_sideways_phone_clips_are_turned_upright(clip_file, tmp_path, stored_turn):
    path = clip_file(SHORT)
    turned = tmp_path / "turned.mp4"
    subprocess.run(
        ["ffmpeg", "-v", "error", "-display_rotation", str(stored_turn), "-i", str(path)]
        + ["-c", "copy", str(turned)],
        check=True,
    )
    # ffmpeg applies the rotation itself when it decodes, so it is the reference.
    raw = subprocess.run(
        ["ffmpeg", "-v", "error", "-i", str(turned), "-frames:v", "1"]
        + ["-f", "rawvideo", "-pix_fmt", "bgr24", "-"],
        check=True,
        capture_output=True,
    ).stdout
    ours = next(iter_frames(turned)).image
    theirs = np.frombuffer(raw, np.uint8).reshape(ours.shape)
    assert np.abs(ours.astype(int) - theirs).mean() < 3
    info = probe(turned)
    assert (info.height_px, info.width_px) == ours.shape[:2]


def test_text_file_is_refused():
    with pytest.raises(ClipProblem) as caught:
        probe(BytesIO(b"this is not a video" * 100))
    assert caught.value.reason.key == "not_a_video"


def test_length_limits(clip_file, monkeypatch):
    path = clip_file(SHORT)
    monkeypatch.setattr(video, "MAX_FRAMES", 80)
    with pytest.raises(ClipProblem) as caught:
        probe(path)
    assert caught.value.reason.key == "clip_too_long"
    monkeypatch.setattr(video, "MIN_FRAMES", 100)
    with pytest.raises(ClipProblem) as caught:
        probe(path)
    assert caught.value.reason.key == "clip_too_short"


def test_truncated_file_gives_a_reason_not_a_crash(clip_file):
    whole = clip_file(SHORT).read_bytes()
    with pytest.raises(ClipProblem):
        probe(BytesIO(whole[: len(whole) // 2]))
