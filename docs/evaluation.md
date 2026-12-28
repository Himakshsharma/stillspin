# Evaluation

Every number here comes from a file in `evaluation/results/`, written by the command named next to it.

## Real machines

No clip has been checked against a tachometer yet, so there is no error to report.

One real clip has been tried: a 3-blade ceiling fan, held in the hand, 1080p at 30 fps, seen from the side in low light. All three
methods agree on 208.5 RPM, which on this camera is the same picture as 391.5. The hub moves 6.5 times a second, which is once per
turn at 391.5, and nothing moves at 3.5, so the app answers 391 RPM. The clip shows a private room and is not in the repository.

### Videos found online

Four real clips from public repositories, listed with their sources in `evaluation/web_clips.csv`. They carry no licence, so they are
not copied here. `python -m evaluation.web FOLDER` measures them and writes `web_clips.csv`. Nobody measured these fans, so this
shows whether the readings are consistent and not whether they are accurate. The one-spot check reads the rhythm of a small
spot in the full-size frames, without finding the fan.

| Clip | App | One spot | Hub |
|---|---|---|---|
| White, 3 blades, speeding up | 304.0 RPM from 17.5 to 23.3 s | 303.9 RPM | moves 0.29 px at 303.4 RPM |
| Fan motor with 2 arms | 85.3 RPM from 2.5 to 4.5 s | 84.8 RPM | none in view |
| Dark, 3 blades, switched on while filming | "Speed changing", 55 to 138 RPM | none | too plain |
| Grey, 3 blades, 2.7 s and heavily compressed | "Not sure" | none | too plain |

Before these clips the app answered none of the first three. It missed a fan that starts late, took the shadow of the white
fan for part of it, and gave up when the speed changed. The app did not count the 2 arms by itself, so the count was entered.

What is ready:

- [recording-guide.md](recording-guide.md) says what to record.
- `evaluation/clips.csv` is the empty sheet for the reference speeds.
- The "How accurate" page of the app counts tests. Open a clip on the Speed page, go to "Check with a tachometer", and enter
  the real speed, the light and the angle. The page then shows the average error, the number of clips and machines, and how
  each method did. Run the app on your own computer for this, because the hosted one forgets the tests when the page closes.
  Save the downloaded log as `evaluation/results/real_clips.csv` and commit it, and the live app shows the same figures.
- `python -m evaluation.real` measures every clip in the sheet. It writes `real_clips.csv` with one row per clip, and one
  summary each for the `tune` and the `test` machines. It stops if a machine is in both.

The report will give, for each method and for the combined check: the median error, the worst error, how often it was
not sure, and how often it was confidently wrong (more than 3% from the reference). Failures go in the section below
with an explanation.

## Generated clips: speed

`python -m evaluation.generated` draws 120 clips and measures them from the encoded file, including finding the fan. Machine,
speed, blade count (3 to 7), frame rate (30 to 240), blur, rolling shutter, noise, light, flicker, viewing angle and camera
shake are random with a fixed seed. More than half of the clips are too slow for their fan on purpose.
The app was given the right blade count and a true top speed.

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

Reading the tables:

- Optical flow reads a few percent low, because still parts of the strip hold the flow back. It loses the blades when they
  turn more than about 40 degrees between two frames, and a table fan easily does. That is why it has no vote.
- Above the limit the single methods look bad because of aliasing. They follow the picture correctly, but the picture is ambiguous.
- Above the limit of the clip the app never stated a single speed.
- Below the limit, "several listed" means that the speed was measurable but a faster one below the machine's top speed would
  look the same.

### Measurable clips that got no single speed

Four clips were below their limit and still got no single speed (rows 25, 37, 38 and 75 of `generated_speed.csv`). In the first
three, a faster speed below the machine's top speed fitted as well, and the page listed both. Row 75 is 217.7 RPM with a limit of
225, too near the limit, which is the intended behaviour.

An earlier version also refused rows 54 and 81, because polar tracking read about 3% low on blades that move only a few degrees
between frames. Balancing the contrast of the strip fixed both.

## Generated clips: filmed by hand

The same command draws 40 clips of a 3-blade ceiling fan at 30 fps, seen from the side, with long exposure, a hand that shakes and
drifts by 5 to 40 px, and dark boards behind half of the fans. The hub has a cap that moves by 0 to 1 px once per turn.
Rows are in `generated_hand_held.csv`.

| Result | Clips |
|---|---|
| One speed, and right | 24 |
| One speed, and wrong | 0 |
| Two speeds listed, the true one among them | 5 |
| Not sure, too near the limit of 300 RPM | 11 |

In 17 of the 24 the blades fitted two speeds and the hub settled it. In three of the five that stayed open the hub hardly
moves. In the other two it does, but one speed is almost twice the other, or its movement is not clear enough.

## Generated clips: vibration

The same command moves the machine body by a known amount at 1200 RPM and 120 fps, while the camera shakes by 2 px. CRF is the
compression setting of H.264: a higher number means a smaller file and less detail.

| True movement, px | CRF 14 | CRF 20 | CRF 26 |
|---|---|---|---|
| 0 | below the floor | below the floor | below the floor |
| 0.1 | 0.06 | 0.04 | 0.04 |
| 0.25 | 0.19 | 0.14 | 0.09 |
| 0.5 | 0.43 | 0.36 | 0.28 |
| 1 | 0.98 | 0.88 | 0.72 |
| 2 | 1.99 | 1.98 | 1.72 |

(`generated_vibration.csv`)

Compression makes small movements read low, and the effect grows with the CRF. Tests on frames that were never compressed recover
0.1, 0.5 and 1.5 px within 5% (`tests/test_vibration.py`), so the loss is in the video file and not in the tracker. Two clips
recorded in the same way can still be compared.

## Memory

`python -m evaluation.memory` runs speed and vibration on the largest allowed clip in a separate process, without
Streamlit itself.

Clip: 1920x1080, 2400 frames, 83 MB

Speed verdict: agreed

Peak memory of the process: 356 MB

Time for speed: 10 s. Time for speed and vibration: 29 s
