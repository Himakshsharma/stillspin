"""Method 1: how often does the brightness at a fixed point repeat?"""

import numpy as np
from numpy.typing import NDArray

from stillspin.speed.reading import SpeedReading, no_reading
from stillspin.speed.signals import FanSignals
from stillspin.speed.spectrum import blade_spectrum

METHOD = "brightness_fft"
# If half or a third of the peak frequency holds this share of its power, the
# peak was a harmonic and the lower one is the real repeat.
LOWER_PEAK_SHARE = 0.25


def measure(signals: FanSignals, blades: int) -> SpeedReading:
    spectrum = blade_spectrum(signals, blades)
    power = spectrum.power
    if not spectrum.has_clear_peak:
        return no_reading(METHOD, "no_clear_repeat")
    peak = int(np.argmax(power))

    for divisor in (3, 2):
        near = round(peak / divisor)
        reach = max(1, near // 50)
        lower = near - reach + int(np.argmax(power[near - reach : near + reach + 1]))
        if power[lower] > LOWER_PEAK_SHARE * power[peak]:
            peak = lower
            break

    step_hz = spectrum.freqs_hz[1]
    top = peak + _peak_offset(np.log(power + spectrum.usual_power), peak)
    blade_pass_hz = float(top * step_hz)
    return SpeedReading(METHOD, 60 * blade_pass_hz / signals.repeats_per_turn(blades))


def _peak_offset(heights: NDArray[np.float64], peak: int) -> float:
    """Fit a parabola through the top three points. Result is within half a step."""
    if peak == 0 or peak == len(heights) - 1:
        return 0.0
    left, top, right = heights[peak - 1 : peak + 2]
    bend = left - 2 * top + right
    return float(0.5 * (left - right) / bend) if bend < 0 else 0.0
