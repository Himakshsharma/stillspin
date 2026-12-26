"""Method 2: how long until the brightness pattern matches itself again?"""

import numpy as np
from numpy.typing import NDArray
from scipy import signal as dsp

from stillspin.speed.reading import SpeedReading, no_reading
from stillspin.speed.signals import FanSignals
from stillspin.speed.spectrum import BladeSpectrum, blade_spectrum

METHOD = "autocorrelation"
# Lags between frames are filled in this finely. A blade can pass every 2.3 frames.
STEPS_PER_FRAME = 8
# A real repeat keeps at least this much of the original pattern.
LEAST_MATCH = 0.3
# Among peaks this close to the best one, the shortest lag is the true period and
# the others are two, three or more periods. A half period scores clearly lower.
NEARLY_BEST = 0.75


def measure(signals: FanSignals, blades: int) -> SpeedReading:
    spectrum = blade_spectrum(signals, blades)
    if not spectrum.has_clear_peak:
        return no_reading(METHOD, "no_clear_repeat")
    match, steps_per_s = _self_match(spectrum)
    # Two frames per repeat is the fastest that the camera can show.
    shortest = 2 * STEPS_PER_FRAME - STEPS_PER_FRAME // 2
    peaks, _ = dsp.find_peaks(match[shortest:])
    peaks = peaks + shortest
    if len(peaks) == 0:
        return no_reading(METHOD, "no_clear_repeat")
    heights = match[peaks]
    if heights.max() < LEAST_MATCH:
        return no_reading(METHOD, "no_clear_repeat")

    first = int(peaks[heights >= NEARLY_BEST * heights.max()][0])
    period_s = _refine(match, first) / steps_per_s
    return SpeedReading(METHOD, 60 / period_s / signals.repeats_per_turn(blades))


def _self_match(spectrum: BladeSpectrum) -> tuple[NDArray[np.float64], float]:
    """Autocorrelation from 1 down to -1, for lags up to half of the clip.

    The inverse FFT of a power spectrum is the autocorrelation. Asking for a
    longer inverse fills in the values between frames.
    """
    size = spectrum.fft_size * STEPS_PER_FRAME
    match = np.fft.irfft(spectrum.power, size)
    window_power = np.abs(np.fft.rfft(spectrum.window, spectrum.fft_size)) ** 2
    # The window fades the ends of the clip, so long lags look weaker than they are.
    fade = np.fft.irfft(window_power, size)
    longest = len(spectrum.window) // 2 * STEPS_PER_FRAME
    match, fade = match[:longest], fade[:longest]
    if match[0] <= 0:
        return np.zeros(longest), spectrum.fps * STEPS_PER_FRAME
    return (match / match[0]) / (fade / fade[0]), spectrum.fps * STEPS_PER_FRAME


def _refine(match: NDArray[np.float64], first: int) -> float:
    """Measure many periods together, so that the error of one lag is shared out."""
    period = _top(match, first)
    periods = 1
    while 2 * periods * period + period / 4 < len(match) - 1:
        guess = 2 * periods * period
        reach = max(2, int(period / 4))
        low = int(guess) - reach
        peak = low + int(np.argmax(match[low : int(guess) + reach + 1]))
        # The machine changed speed too much for the longer lag to help.
        if match[peak] < match[first] / 2:
            break
        periods *= 2
        period = _top(match, peak) / periods
    return period


def _top(match: NDArray[np.float64], peak: int) -> float:
    if peak == 0 or peak == len(match) - 1:
        return float(peak)
    left, top, right = match[peak - 1 : peak + 2]
    bend = left - 2 * top + right
    return peak + (float(0.5 * (left - right) / bend) if bend < 0 else 0.0)
