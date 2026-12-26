"""Power spectrum of the blade signals with lamp flicker taken out."""

from dataclasses import dataclass

import numpy as np
from numpy.typing import NDArray
from scipy import signal as dsp

from stillspin.speed.signals import FanSignals, point_signals

# Finer frequency steps so that a parabola fits the top of the peak well.
ZERO_PADDING = 4
# Dark blades on a light wall change the brightness by tens of percent. Lamp
# flicker reaches the fan about as strongly as the wall, so anything less than
# three times the wall's own change is treated as flicker.
FLICKER_MARGIN = 3.0
# Pure noise averaged over the points stays under about ten times the median.
CLEAR_PEAK_RATIO = 30.0


@dataclass(frozen=True)
class BladeSpectrum:
    freqs_hz: NDArray[np.float64]
    power: NDArray[np.float64]
    """Average over all points, flicker removed."""
    usual_power: float
    """Median before the flicker was removed. This is the noise level."""
    window: NDArray[np.float64]
    fft_size: int
    fps: float

    @property
    def has_clear_peak(self) -> bool:
        return bool(self.power.max() > CLEAR_PEAK_RATIO * self.usual_power)


def blade_spectrum(signals: FanSignals, blades: int) -> BladeSpectrum:
    points, light, fps = point_signals(signals, blades)
    # A Hann window keeps a strong peak from leaking over its neighbours.
    window = dsp.windows.hann(len(points), sym=False)
    fft_size = ZERO_PADDING * 2 ** int(np.ceil(np.log2(len(points))))
    raw_power = _mean_power(points, window, fft_size)
    light_power = _mean_power(light, window, fft_size)
    freqs_hz = np.fft.rfftfreq(fft_size, 1 / fps)
    net_power = (raw_power - FLICKER_MARGIN**2 * light_power).clip(0)
    # Slow brightness drift is not a blade.
    net_power[freqs_hz < signals.slowest_hz] = 0
    return BladeSpectrum(freqs_hz, net_power, float(np.median(raw_power)), window, fft_size, fps)


def _mean_power(
    values: NDArray[np.float64], window: NDArray[np.float64], fft_size: int
) -> NDArray[np.float64]:
    level = dsp.detrend(values, axis=0) * window[:, None]
    power: NDArray[np.float64] = np.mean(np.abs(np.fft.rfft(level, fft_size, axis=0)) ** 2, axis=1)
    return power
