# Stillspin

Point a phone at a fan or a motor, record a few seconds, and Stillspin works out how fast it turns and how much
its body shakes. Nothing touches the machine.

![The same fan as filmed, turned back at 215 RPM and turned back at 218 RPM](docs/images/freeze-check.webp)

This is the check that gives the project its name. Each frame is turned back by the measured angle. At the right
speed (middle) the blades stand still. At 3 RPM too much (right) they drift. The fan in this picture is generated.

**Live app:** https://stillspin.streamlit.app

## The problem

A fan, motor or pump often vibrates more before it fails. Small workshops rarely own a tachometer or a vibration
sensor, but everyone has a phone. Stillspin answers three questions:

1. How fast is this machine turning?
2. How much is its body shaking, and at which frequencies?
3. What has changed since the last reading of this same machine?

It does not say whether a machine is healthy. When a clip cannot settle the speed, it says "Not sure" and what to
record instead.

## Run it

Python 3.12 or newer.

    python -m venv .venv
    source .venv/bin/activate        # Windows: .venv\Scripts\activate
    pip install -r requirements.txt
    streamlit run streamlit_app.py

The first screen has a fan to play with, which shows how a camera gets fooled. Five generated samples open with one
click. For your own clip, read the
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
- the speed did not change during the clip,
- and no other possible speed would look the same to this camera.

The last one matters most. At 30 fps, a 3-blade fan at 210, 390 or 810 RPM gives the same video. No method can tell,
so the app asks for the fastest speed the machine could reach and lists what remains.
Details with a worked example are in [how it works](docs/how-it-works.md).

## Results

### Real machines

Not measured yet. The script, the sheet and the recording guide are ready: see
[docs/evaluation.md](docs/evaluation.md).

### Generated clips

| Method | Clips | Answered | Not sure | Confidently wrong | Median error | Worst error |
|---|---|---|---|---|---|---|
| brightness fft | 120 | 104 | 16 | 51 | 0.60% | 99.10% |
| autocorrelation | 120 | 104 | 16 | 51 | 0.67% | 99.75% |
| polar tracking | 120 | 87 | 33 | 35 | 0.41% | 98.86% |
| combined | 120 | 46 | 74 | 0 | 0.00% | 0.06% |

| True speed | Clips | One speed | Several listed | True speed on the list | Not sure |
|---|---|---|---|---|---|
| below the limit of the clip | 52 | 46 | 3 | 3 | 3 |
| above the limit | 68 | 0 | 26 | 26 | 42 |

A stated speed more than 3% from the truth counts as confidently wrong. Each method alone falls for aliasing. The
combined check does not, because it refuses to choose. The app was given the right blade count and a true top speed.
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

    streamlit_app.py    the page, top to bottom
    stillspin/          the measuring, without Streamlit
      video.py            decoding, frame times, limits
      region.py           finding the fan
      speed/              three methods, aliasing, agreement
      vibration.py        tracking and noise floor
      freeze.py           turning frames back
      inspection.py       the whole job for one clip
      jobcard.py          saved readings and comparison
      store.py            the machine log, plain SQL
    ui/                 page parts, wording in two languages
      web/                camera demo, freeze check, shapes to drag (plain JavaScript)
    synth/              generated clips with known answers
    evaluation/         scripts and result files
    docs/               how it works, recording guide, evaluation, decisions

## Hosting on Streamlit Community Cloud

The live app runs there. To host your own copy, push the repository, choose `streamlit_app.py` as the main file and Python 3.13. Nothing else is needed. The hosted app keeps the
log only while the page is open, so visitors download their job card. Uploads stay in memory and are never written to
disk.

The typeface is Anek Latin by Ek Type, under the SIL Open Font License (`static/Anek-LICENSE.txt`).
