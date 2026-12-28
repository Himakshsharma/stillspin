# Recording guide

## Safety first

- Stay clear of the moving parts. Never reach towards a running machine.
- Put on a marker only when the machine is switched off and disconnected. Use light tape, press it down well,
  and stand to the side when you start the machine.
- Do not take the guard off a fan to get a better picture. The app removes still things such as a guard.
- Do not film in a company without permission.

## Frame rate

Pick the row for your fan. Below this rate several speeds fit the clip. The hub or the direction may still settle it.

| Machine | Fastest speed | 3 blades | 4 blades | 5 blades |
|---|---|---|---|---|
| Ceiling fan | 400 RPM | 60 fps | 60 fps | 120 fps |
| Table, pedestal, exhaust fan | 1500 RPM | 240 fps | 240 fps | 480 fps, or a mark |
| Motor on 50 Hz | 3000 RPM | 480 fps, or a mark | 480 fps, or a mark | 960 fps, or a mark |

With one coloured mark the signal repeats once per turn, so 3000 RPM needs only 120 fps. Choose a tape colour
that the fan does not have: red, yellow, green or blue.

## Setting up

1. Rest the phone on something solid that does not touch the machine.
   Holding it by hand works too, if something with edges that stands still is in the picture.
2. Face the fan as directly as you can. A slant up to about 45° works.
3. Let the fan fill about half of the picture, with some still background around it.
4. Use daylight or a bright lamp. More light means a shorter exposure and sharper blades.
5. Wait until the speed is steady, then record 5 to 10 seconds. If the fan is still speeding up, keep recording for
   10 seconds after it settles, and the app will use that part.
6. Upload the original file. Chat apps change the frame rate and compress the picture.

For a ceiling fan, keep the cap in the middle in view and sharp. Its small movement can settle the speed.

For vibration, keep a part of the body with some detail in view (a screw, a label), and a still background
with detail that does not touch the machine. Use the highest quality setting, because compression smooths out
small movements.

## Clips for the evaluation

Aim for about 50 clips of 5 or 6 machines. Change the speed, light, angle and distance, and include some that
should fail.

1. Measure the reference speed with a tachometer while you record. Without one, count a marked blade by hand
   in a slow-motion clip: note the frame numbers of the first and last pass, and
   RPM = 60 × turns × frame rate / frames between them. This shares the camera's clock with the app, so it cannot
   show a wrong frame rate. Write `hand count` as the method.
2. Copy the clips into `evaluation/clips/`. Git ignores this folder.
3. Add one line for each clip to `evaluation/clips.csv`:

| Column | Example | Meaning |
|---|---|---|
| file | table01.mp4 | name inside `evaluation/clips/` |
| machine | bedroom table fan | the same name for every clip of one machine |
| split | tune or test | all clips of one machine go in the same split |
| capture_fps | 240 | the real rate while recording |
| blades | 3 | |
| top_rpm | 1500 | leave empty if not known |
| marker_colour | red | leave empty if there is no mark |
| reference_rpm | 1236 | 0 for a stopped machine |
| reference_method | tachometer or hand count | |
| light, angle, distance_m, notes | daylight, 20 deg, 1.5 | for explaining failures |

4. Run `python -m evaluation.real`.

Or skip steps 2 to 4 and enter each clip in the app: Speed page, "Check with a tachometer".

Change thresholds only by looking at the `tune` machines. Report the `test` machines.
