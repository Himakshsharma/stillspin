# Stillspin

Point a phone at a fan or a motor, record a few seconds, and Stillspin works out how fast it turns and how much
its body shakes. Nothing touches the machine.

![The same fan as filmed, turned back at 215 RPM and turned back at 218 RPM](docs/images/freeze-check.webp)

This is the check that gives the project its name. Each frame is turned back by the measured angle. At the right
speed (middle) the blades stand still. At 3 RPM too much (right) they drift. The fan in this picture is generated.

**Live app:** https://stillspin.streamlit.app

![The Speed page: the fan, the stripes its blades leave over time, and the answer](docs/images/app.png)

## The problem

A fan, motor or pump often vibrates more before it fails. Small workshops rarely own a tachometer or a vibration
sensor, but everyone has a phone. Stillspin answers three questions:

1. How fast is this machine turning?
2. How much is its body shaking, and at which frequencies?
3. What has changed since the last reading of this same machine?

It does not say whether a machine is healthy. When a clip cannot settle the speed, it says "Not sure" and what to
record instead.

## Four pages

- **Speed:** the RPM, the stripes that the blades leave over time, and the freeze check to see the speed with your own eyes.
- **Shaking:** how far the body moves, played back enlarged and slowed down.
- **Changes:** a reading from before next to one from now, of the same machine.
- **Accuracy:** real tests against a tachometer, and a comparison of the methods.

## Run it

Python 3.12 or newer.

    python -m venv .venv
    source .venv/bin/activate        # Windows: .venv\Scripts\activate
    pip install -r requirements.txt
    streamlit run streamlit_app.py

Five generated samples open with one click, and the home page has a fan to play with that shows how a camera gets
fooled. You can upload a clip or film one in the browser. Read the
[recording guide](docs/recording-guide.md) first. The frame rate matters more than anything else.

Tests and checks:

    pip install -r requirements-dev.txt
    ruff check . && mypy && pytest

Three of the tests need `ffmpeg` on the path.

## How it decides

Three methods measure the speed: the rhythm of the brightness, the time until the pattern repeats, and the angle the
blades turn between frames. The app gives a speed only if

- all three have an answer and agree within 2%,
- the number of blades matches the picture,
- the speed held steady, or there is a long enough part of the clip in which it did,
- and no other possible speed would look the same to this camera.

The last one matters most. At 30 fps, a 3-blade fan at 210, 390 or 810 RPM gives the same video. No method can tell,
so the app asks for the fastest speed the machine could reach and lists what remains. If the hub is in view, its small
movement once per turn often settles which one is real. If not, the app asks which way the fan turns.
Details with a worked example are in [how it works](docs/how-it-works.md).

## Results

### Real machines

Not measured yet. The goal is 50 videos of 6 machines, in different light and from different angles, each checked against a
tachometer. The Accuracy page counts them and works out the average error. See
[docs/evaluation.md](docs/evaluation.md).

Four real fan videos found online were read as a trial. Two gave a speed, which a second way of reading the same video matched
within 1 RPM. One fan was still speeding up and one clip was too poor, and the app said so. This shows consistency, not accuracy.

### Generated clips

Below the limit of the clip (52 clips)

| Method | Clips | Answered | Not sure | Confidently wrong | Average error | Median error | Worst error |
|---|---|---|---|---|---|---|---|
| brightness fft | 52 | 52 | 0 | 0 | 0.00% | 0.00% | 0.01% |
| autocorrelation | 52 | 52 | 0 | 0 | 0.01% | 0.00% | 0.16% |
| polar tracking | 52 | 52 | 0 | 0 | 0.03% | 0.01% | 0.23% |
| optical flow | 52 | 52 | 0 | 46 | 15.30% | 7.16% | 93.30% |
| combined | 52 | 48 | 4 | 0 | 0.01% | 0.00% | 0.11% |

Above the limit (68 clips)

| Method | Clips | Answered | Not sure | Confidently wrong | Average error | Median error | Worst error |
|---|---|---|---|---|---|---|---|
| brightness fft | 68 | 45 | 23 | 44 | 70.05% | 78.86% | 98.95% |
| autocorrelation | 68 | 45 | 23 | 44 | 70.06% | 78.86% | 99.40% |
| polar tracking | 68 | 43 | 25 | 42 | 68.82% | 77.66% | 98.34% |
| optical flow | 68 | 41 | 27 | 41 | 74.93% | 83.78% | 98.57% |
| combined | 68 | 0 | 68 | 0 | none | none | none |

| True speed | Clips | One speed | Several listed | True speed on the list | Not sure |
|---|---|---|---|---|---|
| below the limit of the clip | 52 | 48 | 3 | 3 | 1 |
| above the limit | 68 | 0 | 36 | 36 | 32 |

A stated speed more than 3% from the truth counts as confidently wrong. "Combined" is what the app shows: a speed only when
three methods agree and nothing else fits. Above the limit every single method falls for aliasing, and the combined check
does not, because it refuses to choose. Optical flow is measured for comparison and has no vote. The app was given the right blade count and a true top speed.
On 40 more clips that imitate a phone held in the hand at 30 fps, it gave a speed for 24, all right, and listed two speeds or said
"not sure" for the other 16.

Vibration results and the failures are in [docs/evaluation.md](docs/evaluation.md).

Generated clips prove the arithmetic, not the real world. Real light, dirt, lenses and compression are worse.

## Limits

- A wrong frame rate or a wrong top speed gives a wrong result, and the clip cannot reveal it.
- Video compression smooths out small movements, so vibration below about one pixel reads low.
- Vibration in the direction of the camera is invisible.
- Camera shake is removed only if there is a still, textured background in view.
- Methods 1 and 2 share their input, so they are not fully independent.
- This is a learning project. It is not a certified instrument or a safety device.

## Similar tools

The idea is not new. [Video tachometer](https://apps.apple.com/us/app/-/id1492583587) and
[TachoCamera](https://apps.apple.com/app/id6784467470) use the iPhone camera, and TachoCamera describes automatic RPM
detection. [Strobe tachometer](https://apps.apple.com/us/app/id831460940) freezes the part with the phone's light. They
have not been tested next to this app yet.

What this project adds: three methods that must agree, a clear "not sure", vibration with camera shake removed,
comparison with an earlier reading of the same machine, and published errors.

## Where things are

    streamlit_app.py    name, language and menu
    stillspin/          the measuring, without Streamlit
      video.py            decoding, frame times, limits
      region.py           finding the fan
      steady.py           taking out the movement of the hand
      places.py           finding the hub and something still to follow
      speed/              three methods, optical flow to compare, aliasing, agreement
      vibration.py        tracking and noise floor
      freeze.py           turning frames back
      passes.py           the blade circle unrolled over time
      inspection.py       the whole job for one clip
      jobcard.py          saved readings and comparison
      store.py            the machine log, plain SQL
    ui/                 page parts, one dark style, wording in two languages
      flow/               one file for each page
      web/                camera demo, recorder, freeze check, magnifier, shapes to drag (plain JavaScript)
    synth/              generated clips with known answers (make_test_videos.py draws 12 to try by hand)
    evaluation/         scripts and result files
    docs/               how it works, recording guide, evaluation, decisions

## Hosting on Streamlit Community Cloud

The live app runs there. To host your own copy, push the repository, choose `streamlit_app.py` as the main file and
Python 3.13. Nothing else is needed. The hosted app keeps the log only while the page is open, so visitors download
their job card and their test log. Uploads stay in memory and are never written to disk.

The typeface is IBM Plex Sans, under the SIL Open Font License (`static/IBMPlexSans-LICENSE.txt`).
