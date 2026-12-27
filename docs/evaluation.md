# Evaluation

Every number here comes from a file in `evaluation/results/`, written by the command named next to it.

## Real machines

Not measured yet.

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
| brightness fft | 52 | 52 | 0 | 0 | 0.00% | 0.00% | 0.00% |
| autocorrelation | 52 | 52 | 0 | 0 | 0.01% | 0.00% | 0.17% |
| polar tracking | 52 | 52 | 0 | 1 | 0.31% | 0.12% | 3.03% |
| optical flow | 52 | 52 | 0 | 47 | 14.78% | 6.86% | 93.42% |
| combined | 52 | 46 | 6 | 0 | 0.00% | 0.00% | 0.06% |

Above the limit (68 clips)

| Method | Clips | Answered | Not sure | Confidently wrong | Average error | Median error | Worst error |
|---|---|---|---|---|---|---|---|
| brightness fft | 68 | 52 | 16 | 51 | 74.04% | 84.75% | 99.10% |
| autocorrelation | 68 | 52 | 16 | 51 | 74.20% | 84.75% | 99.75% |
| polar tracking | 68 | 35 | 33 | 34 | 64.26% | 75.00% | 98.86% |
| optical flow | 68 | 41 | 27 | 41 | 74.63% | 83.99% | 98.23% |
| combined | 68 | 0 | 68 | 0 | none | none | none |

| True speed | Clips | One speed | Several listed | True speed on the list | Not sure |
|---|---|---|---|---|---|
| below the limit of the clip | 52 | 46 | 3 | 3 | 3 |
| above the limit | 68 | 0 | 26 | 26 | 42 |

Reading the tables:

- Optical flow reads a few percent low, because still parts of the strip hold the flow back. It loses the blades when they
  turn more than about 40 degrees between two frames, and a table fan easily does. That is why it has no vote.
- Above the limit the single methods look bad because of aliasing. They follow the picture correctly, but the picture is ambiguous.
- Above the limit of the clip the app never stated a single speed.
- Below the limit, "several listed" means that the speed was measurable but a faster one below the machine's top speed would
  look the same.

### Measurable clips that got no answer

Three clips were below their limit and still got "not sure" (rows 54, 75 and 81 of `generated_speed.csv`).

- **54 and 81, methods disagree.** The true speeds were 160.7 and 226.7 RPM. Polar tracking read 156.7 and 218.9, about 2.5% to 3.5%
  low, while the other two were within 0.2%. The likely cause is that the blades move only a few degrees between frames, and
  whatever stands still in the strip then pulls the measured shift towards zero. Comparing frames further apart should help
  and has not been tried.
- **75, too near the limit.** 217.7 RPM with a limit of 225. This is the intended behaviour.

Among the clips above the limit, the fan could not be found in 16. The app would have asked for the circle by hand.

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
