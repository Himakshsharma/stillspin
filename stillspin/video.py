"""Decoding, timestamps and upload limits."""

from collections.abc import Iterable, Iterator
from dataclasses import dataclass
from io import BytesIO
from pathlib import Path

import av
import av.error
import numpy as np
from av.video.frame import VideoFrame
from numpy.typing import NDArray

from stillspin.problems import ClipProblem

ClipSource = Path | BytesIO
Image = NDArray[np.uint8]

MAX_UPLOAD_MB = 100
# Ten seconds at 240 fps. The polar strips of a clip this long take about 20 MB.
MAX_FRAMES = 2400
# Two seconds at 30 fps. Shorter clips hold too few turns to check a result.
MIN_FRAMES = 60
# Blade edges are still several pixels wide at this size, and decoding stays light.
ANALYSIS_SIDE_PX = 480
# Phones that say "30 fps" really store 29.97 or 30.02. Inside this margin the
# file's own timestamps are better than the round number.
SAME_RATE_MARGIN = 0.03
# A gap this many times the usual interval means at least one frame is missing.
DROPPED_FRAME_RATIO = 1.5


@dataclass(frozen=True)
class ClipInfo:
    width_px: int
    height_px: int
    frame_count: int
    playback_fps: float
    tagged_capture_fps: float | None
    dropped_frames: int

    @property
    def playback_s(self) -> float:
        return self.frame_count / self.playback_fps

    @property
    def likely_capture_fps(self) -> float:
        return self.tagged_capture_fps or self.playback_fps

    @property
    def analysis_scale(self) -> float:
        return min(1.0, ANALYSIS_SIDE_PX / max(self.width_px, self.height_px))

    def time_scale(self, capture_fps: float) -> float:
        """Factor that turns playback seconds into real seconds."""
        ratio = self.playback_fps / capture_fps
        return 1.0 if abs(ratio - 1) < SAME_RATE_MARGIN else ratio


@dataclass(frozen=True)
class Frame:
    time_s: float
    image: Image


def probe(source: ClipSource) -> ClipInfo:
    """Read size, frame times and slow-motion tags without decoding the whole clip."""
    _rewind(source)
    try:
        with av.open(source, "r") as container:
            if not container.streams.video:
                raise ClipProblem("not_a_video")
            stream = container.streams.video[0]
            first = next(container.decode(stream), None)
            if first is None:
                raise ClipProblem("not_a_video")
            height_px, width_px = _upright(_pixels(first, "gray"), first).shape
            tagged_fps = _tagged_capture_fps({**container.metadata, **stream.metadata})
            container.seek(0)
            packet_times = [
                float(packet.pts * packet.time_base)
                for packet in container.demux(stream)
                if packet.pts is not None and packet.time_base is not None
            ]
    except av.error.FFmpegError as error:
        raise ClipProblem("not_a_video") from error

    if len(packet_times) < MIN_FRAMES:
        raise ClipProblem("clip_too_short", frames=len(packet_times), least=MIN_FRAMES)
    if len(packet_times) > MAX_FRAMES:
        raise ClipProblem("clip_too_long", frames=len(packet_times), most=MAX_FRAMES)

    # Packets arrive in decoding order, which differs from display order.
    gaps_s = np.diff(np.sort(packet_times))
    usual_gap_s = float(np.median(gaps_s))
    if usual_gap_s <= 0:
        raise ClipProblem("bad_timestamps")
    long_gaps = gaps_s[gaps_s > DROPPED_FRAME_RATIO * usual_gap_s]
    normal_gaps = gaps_s[gaps_s <= DROPPED_FRAME_RATIO * usual_gap_s]
    return ClipInfo(
        width_px=width_px,
        height_px=height_px,
        frame_count=len(packet_times),
        playback_fps=1.0 / float(normal_gaps.mean()),
        tagged_capture_fps=tagged_fps,
        dropped_frames=int(np.sum(np.round(long_gaps / usual_gap_s) - 1)),
    )


def iter_frames(
    source: ClipSource, time_scale: float = 1.0, side_px: int | None = ANALYSIS_SIDE_PX
) -> Iterator[Frame]:
    """Yield upright BGR frames one at a time, with real time in seconds.

    `side_px` limits the longer side. Pass None to keep the original size.
    """
    first_time_s: float | None = None
    for decoded in _decode(source):
        if decoded.time is None:
            raise ClipProblem("bad_timestamps")
        if first_time_s is None:
            first_time_s = decoded.time
        width, height = _fit(decoded.width, decoded.height, side_px)
        image = _pixels(decoded, "bgr24", width, height)
        yield Frame((decoded.time - first_time_s) * time_scale, _upright(image, decoded))


def iter_grey_frames(source: ClipSource, time_scale: float = 1.0) -> Iterator[Frame]:
    """Yield upright full-size grey frames, for sub-pixel tracking."""
    first_time_s: float | None = None
    for decoded in _decode(source):
        if decoded.time is None:
            raise ClipProblem("bad_timestamps")
        if first_time_s is None:
            first_time_s = decoded.time
        image = _pixels(decoded, "gray")
        yield Frame((decoded.time - first_time_s) * time_scale, _upright(image, decoded))


def early_images(source: ClipSource, info: ClipInfo, count: int = 48) -> list[Image]:
    """A few small frames from the start, spread out so that a slow fan still moves."""
    # 48 frames at 30 per second is 1.6 s, about two turns of a slow ceiling fan.
    step = max(1, min(round(info.likely_capture_fps / 30), info.frame_count // count))
    # Evenly spaced frames would act as a strobe: at 1200 RPM every eighth frame of a
    # 240 fps clip shows the blades in the same place. So the spacing varies.
    wanted = {turn * step + turn % step for turn in range(count)}
    images = []
    for index, frame in enumerate(iter_frames(source)):
        if index in wanted:
            images.append(frame.image)
        if len(images) == count:
            break
    return images


def _decode(source: ClipSource) -> Iterable[VideoFrame]:
    _rewind(source)
    try:
        with av.open(source, "r") as container:
            stream = container.streams.video[0]
            stream.codec_context.thread_type = "AUTO"
            yield from container.decode(stream)
    except av.error.FFmpegError as error:
        raise ClipProblem("damaged_video") from error


def _rewind(source: ClipSource) -> None:
    if not isinstance(source, Path):
        source.seek(0)


def _tagged_capture_fps(tags: dict[str, str]) -> float | None:
    """Android writes the real rate of a slow-motion clip into this tag."""
    try:
        fps = float(tags.get("com.android.capture.fps", ""))
    except ValueError:
        return None
    return fps if fps > 0 else None


def _fit(width: int, height: int, side_px: int | None) -> tuple[int, int]:
    if side_px is None or max(width, height) <= side_px:
        return width, height
    scale = side_px / max(width, height)
    return round(width * scale), round(height * scale)


def _pixels(
    decoded: VideoFrame, layout: str, width: int | None = None, height: int | None = None
) -> Image:
    return decoded.to_ndarray(format=layout, width=width, height=height).astype(
        np.uint8, copy=False
    )


def _upright(image: Image, decoded: VideoFrame) -> Image:
    # Phones store portrait clips sideways and add a rotation instruction.
    quarter_turns = round(decoded.rotation / 90) % 4
    return np.ascontiguousarray(np.rot90(image, quarter_turns)) if quarter_turns else image
