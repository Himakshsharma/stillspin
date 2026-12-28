"""Take the movement of a hand-held phone out of the pictures.

Every frame is laid over the first one, using details that do not belong to the
fan. Without this, the edge of a dark board sliding past a few pixels changes
the brightness more than a blurred blade does.
"""

from collections.abc import Iterable, Iterator, Sequence
from dataclasses import replace

import cv2
import numpy as np
from numpy.typing import NDArray

from stillspin.region import Disc
from stillspin.video import Frame, Image

MOST_DETAILS = 200
DETAIL_SPACING_PX = 6
WINDOW_PX = 21
# Fewer matching details than this could be chance, or the fan itself.
LEAST_DETAILS = 8
LEAST_MATCHING_SHARE = 0.5
MATCH_PX = 1.0
# Moving a picture blurs it a little, so leave it alone when it is already in place.
IN_PLACE_PX = 0.25
STAY: NDArray[np.float64] = np.array([[1.0, 0.0, 0.0], [0.0, 1.0, 0.0]])


class Steadier:
    """Lays pictures over the first one. Without enough still detail it changes nothing."""

    def __init__(self, first: Image, disc: Disc | None) -> None:
        self.first = cv2.cvtColor(first, cv2.COLOR_BGR2GRAY)
        found = cv2.goodFeaturesToTrack(
            self.first, MOST_DETAILS, 0.01, DETAIL_SPACING_PX, mask=_away_from_fan(first, disc)
        )
        self.details = np.empty((0, 1, 2), np.float32) if found is None else found
        self.back = STAY

    def lay_over(self, image: Image) -> Image:
        if len(self.details) >= LEAST_DETAILS:
            self._follow(image)
        height, width = image.shape[:2]
        corners = np.array([[0, 0, 1], [width, 0, 1], [0, height, 1], [width, height, 1]])
        if np.abs(corners @ (self.back - STAY).T).max() < IN_PLACE_PX:
            return image
        return cv2.warpAffine(
            image, self.back, (width, height), borderMode=cv2.BORDER_REPLICATE
        ).astype(np.uint8)

    def _follow(self, image: Image) -> None:
        grey = cv2.cvtColor(image, cv2.COLOR_BGR2GRAY)
        # A hand drifts slowly, so each detail is close to where it was a frame ago.
        guess = cv2.transform(self.details, cv2.invertAffineTransform(self.back))
        seen, followed, _ = cv2.calcOpticalFlowPyrLK(
            self.first,
            grey,
            self.details,
            guess.astype(np.float32),
            winSize=(WINDOW_PX, WINDOW_PX),
            flags=cv2.OPTFLOW_USE_INITIAL_FLOW,
        )
        kept = followed[:, 0] == 1
        if kept.sum() < LEAST_DETAILS:
            return
        back, matching = cv2.estimateAffinePartial2D(
            seen[kept], self.details[kept], ransacReprojThreshold=MATCH_PX
        )
        least = max(LEAST_DETAILS, LEAST_MATCHING_SHARE * len(self.details))
        if back is not None and matching.sum() >= least:
            self.back = back


def steady_frames(frames: Iterable[Frame], disc: Disc) -> Iterator[Frame]:
    steadier: Steadier | None = None
    for frame in frames:
        if steadier is None:
            steadier = Steadier(frame.image, disc)
        yield Frame(frame.time_s, steadier.lay_over(frame.image))


def steady_images(images: Sequence[Image]) -> list[Image]:
    """For the first look at a clip, before anyone knows where the fan is."""
    steadier = Steadier(images[0], None)
    return [steadier.lay_over(image) for image in images]


def _away_from_fan(image: Image, disc: Disc | None) -> NDArray[np.uint8] | None:
    if disc is None:
        return None
    rows, columns = np.mgrid[0 : image.shape[0], 0 : image.shape[1]].astype(np.float64)
    near = replace(disc, radius=1.1 * disc.radius).contains(columns, rows)
    return np.where(near, 0, 255).astype(np.uint8)
