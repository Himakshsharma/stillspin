# How it works

The worked example is the same throughout: a fan with 3 blades at 300 RPM.
It makes 300 / 60 = 5 turns a second, so 3 × 5 = 15 blades pass any fixed point each second.

    blade passes per second = RPM × blades / 60
    RPM = 60 × blade passes per second / blades

The pictures come from `python docs/make_diagrams.py`, which measures a generated fan at 120 fps.

## From video to signals

`video.py` reads the frame times from the file. If the clip is slow motion, the times are multiplied by
playback rate / capture rate, so everything after this step is in real seconds.

`steady.py` takes out the movement of the hand. It follows small details that do not belong to the fan and lays every frame over
the first one. Without this, the edge of a dark board that slides a few pixels changes the brightness more than a blurred blade.

`region.py` finds the fan. It takes 48 early frames and looks for the area where brightness changes most.
The outline of that area is fitted with an ellipse, because a circle seen from the side is an ellipse. The shadow of a fan
turns with it on the ceiling and makes the area too wide, so the ellipse is then moved to where the movement stops most
sharply, which is at the blade tips. If nothing moves at the start, the app looks again later in the clip, because people often
film first and then switch the fan on.

`speed/signals.py` unwraps the fan into a polar strip for each frame: one row per radius, one column per
degree. Only the strips are kept. The largest allowed clip gives about 16 MB of them.

`passes.py` draws the same strips for the page: one row per frame, averaged over the middle of the blades, with everything that
stands still taken out. Each stripe is a blade, and its slope is the speed. The part shown is the part that was measured.

## Method 1: brightness rhythm

![Brightness at one point and its spectrum](images/brightness-fft.png)

A fixed point gets dark each time a blade covers it. An FFT finds how often.

1. Take 72 points around the circle: 24 angles at 3 distances from the hub.
2. Each point is really an arc half as long as the gap between blades. A sharp blade edge contains
   frequencies above half the frame rate, and those would fold down to wrong places. Averaging along the
   arc removes most of them *before* the camera samples them. A filter in time would come too late.
3. Resample to an even time grid, multiply by a Hann window, take the FFT, and average the power.
4. Subtract the flicker seen in the background (below).
5. Take the highest peak. If half or a third of that frequency also has a strong peak, use the lower one.
6. Fit a parabola through the top three points, which gives a finer answer than the FFT's own steps.

Example: the peak is at 15 Hz. 60 × 15 / 3 = 300 RPM.

## Method 2: repeat time

![Autocorrelation](images/autocorrelation.png)

Slide a copy of the signal along itself and ask when it matches again. For the example that happens
after 1/15 s = 0.067 s, then after two blades, then after a whole turn.

The rule against double periods: among all peaks that are nearly as high as the best one, take the
shortest delay. The rule against half periods: a half-period peak is clearly lower, so it is not in that
group. The period is then refined by measuring 2, 4, 8 and more periods together. An error in one delay is
shared among all of them.

## Method 3: blade turning

![Polar strips and the angle over time](images/polar-tracking.png)

In the polar strip a turn is a sideways shift. For each pair of frames, phase correlation finds that shift.

1. Subtract the average strip. This removes everything that stands still, such as the guard and the wall. Divide by the usual
   change at each place, so that a blade counts as much in front of a dark board as in front of a white ceiling.
2. Take the Fourier parts of the strip around the circle. Only waves that repeat once per blade are used:
   3, 6, 9 and so on for 3 blades.
3. A shift changes the phase of each wave. Combine the phases and find the shift that explains them best.
   From the side the blades look unevenly spaced, and the main wave leaks into the finer ones. A wave that does not keep
   step with the main one is therefore ignored.
4. Add up the shifts and fit a line through angle against time. The slope is the speed.

**Light from one side.** A lamp beside the fan makes a blade lighter than the ceiling above the hub and darker below it. For 3
blades that moves the pattern from wave 3 into waves 2 and 4, which still turn at the blade's rate. When those neighbours are
stronger than the blade's own wave, and the picture shows the blade count that was entered, they are followed as well.

Example: at 120 fps the fan turns 1800° / 120 = 15° between frames. 15° × 120 / 6 = 300 RPM.
This method also gives the direction.

**Counting the blades.** Every place in the circle sees the same rhythm, only later or earlier. Once around the circle, the delay
adds up to exactly one beat per blade. This whole number does not depend on the angle of view or on places where a blade is
hard to see. The app fills in the form with it.

## For comparison: optical flow

Dense optical flow (Farneback) asks where each patch of the picture moved. On the polar strip, the sideways flow at the blade
edges is the turn. It is the usual first idea, so `speed/optical_flow.py` measures it next to the others.

It does not vote. It follows small movements well: at 6 degrees a frame it reads a few percent low. At more than about 40 degrees
a frame it no longer finds the blade it was following, and it gives a wrong number without noticing.

**How independent are the three?** Methods 1 and 2 read the same points and the same spectrum, so they can
share a mistake. Method 3 uses the shape of the blades and never looks for a frequency. The strongest
check is 1 and 2 against 3.

## Flicker

Lamps on a 50 Hz supply can flicker 100 times a second. At 30 fps this appears at 10 Hz, which looks
exactly like a 3-blade fan at 200 RPM.

The app measures a bright still patch outside the fan. Both signals are divided by their average level,
so they are both "percent change". Any frequency where the fan changes less than three times as much as the
wall is treated as flicker. A real blade changes the brightness by tens of percent, so it survives even when
both sit at the same frequency.

## Aliasing

![Seen speed against true speed](images/aliasing.png)

At 30 fps, a blade that moves on by 0.35 of a gap and one that moves on by 1.35 gaps give the same picture.
So do 210, 390, 810 and 990 RPM for a 3-blade fan. **The blades cannot tell them apart**, and all three
methods agree on the same wrong answer.

The highest speed that a clip can measure:

    limit = 60 × (frame rate / 2) / blades

For 3 blades at 30 fps that is 300 RPM, so the worked example sits exactly on the limit. It needs 60 fps.

The app therefore asks for the fastest speed the machine could reach. If only one candidate is below it,
that is the answer. If several are, the page lists them all. Three things can shorten the list:

- **The hub** (`speed/wobble.py`). No fan is perfectly balanced, so its hub moves a little, once per turn. That is slower than
  the blades by the blade count, and the same camera can still see it. The app finds a patch on the hub, follows it, and looks
  for movement at the once-per-turn frequency of each speed on the list. For 209 and 391 RPM these are 3.5 and 6.5 Hz. A speed is
  chosen only if its movement stands clearly above the noise and the others show none. A well-balanced hub settles nothing.
- **The direction.** 391 RPM one way looks like 209 RPM the other way at 30 fps. The user can see the real direction while
  the fan slows down.
- **A second clip** at another frame rate removes the speeds that do not fit both.

## Saying "not sure"

All of these must hold, or no speed is counted. If one fails and two methods still agree, the page shows "Maybe ... RPM" and says
that it is a guess. A guess never goes on a job card or into the accuracy figures.

| Check | Limit | Where |
|---|---|---|
| Each method finds a clear answer | peak 30 times the noise power; match above 0.3; likeness above 0.45 | the three method files |
| The three agree | within 2%, or 1.5 RPM on slow fans | `speed/compare.py` |
| The blade count matches the picture | the pattern repeats that many times around the circle | `speed/polar_tracking.py` |
| Away from the frame rate limit | below 94% of it | `speed/aliasing.py` |
| Steady speed | start, middle and end within 5% | `speed/compare.py` |
| Only one possible speed | below the stated top speed | `speed/aliasing.py` |

**Uncertainty** is the larger of two numbers: half the gap between the methods, and the largest difference
between the whole clip and its first, middle or last half. It does not cover a wrong frame rate, which would
scale every method by the same factor.

**When the speed changes.** If a check fails in a way that a change of speed can cause, the clip is read in pieces of 2 seconds.
The chart shows each piece on which two methods agree. Then the app takes the longest part of the clip (60, 40 or 25% of it, late
parts first) that passes every check in the table, and says which seconds it used. If no part passes, the page says how the speed
moved and gives no single answer.

## Vibration

1. Follow a patch on the machine body and a patch on the wall. A template search finds the nearest whole
   pixel. Lucas-Kanade steps then slide the patch until the brightness difference is smallest.
2. The wall does not move, so its apparent movement is the camera. Subtract it.
3. The wall patch is tracked as two halves. Their average is the camera shake. Their *difference* should be
   zero, so what is left is tracking error. Four times its usual level is the noise floor.
4. An FFT shows the movement at each frequency. The rotation frequency and its multiples are marked.

**Plain ceilings.** Often there is nothing behind a ceiling fan to follow. Then only the hub is followed, and the movement of the
hand stays in. The page reports movement at the rotation frequency and its multiples and nothing else. A hand moves over a broad
range of frequencies, so it raises the noise floor there but does not make a sharp line exactly once per turn.

Example: at 1440 RPM the rotation frequency is 24 Hz. Movement there usually comes from something
turning with the shaft. The app does not say what.

## Freeze check

Every frame is turned back by speed × time. For a tilted view, the ellipse is first stretched to a circle,
turned, and squeezed again. The browser does the turning (`ui/web/freeze.html`), so the slider reacts at once.
`freeze.py` holds the same arithmetic for the tests.

A speed that the camera confuses with the real one also stands still. The check catches a wrong peak or a
wrong centre. It cannot catch aliasing.
