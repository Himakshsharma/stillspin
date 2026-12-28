# Decisions

**Let the hub speak, but only when it is clear.** The first real clip was a hand-held ceiling fan at 30 fps. The blades fitted
209 and 391 RPM equally well. Its hub moved 6.5 times a second, which is once per turn at 391 and nothing at 209. The rule asks
for a peak 1.5 times above the noise floor and for silence at the other speeds, because a wrong choice here would look
certain. One real clip is not proof, so it was also tried on 40 generated ones.

**The rolling shutter was tried and dropped.** A phone reads its picture line by line, so the blades bend a little, and the bend
depends on the true direction. On the real clip the bend could not be separated from perspective. It is not used.

**Ask for the fastest possible speed.** A clip can never rule out faster speeds that look the same. The choice
was between hiding that, always answering "not sure", or asking for one fact that is printed on most rating
plates. If the user enters a wrong top speed, the result can still be wrong. This is the largest remaining risk.

**All three methods must answer.** A majority vote would answer more often. But methods 1 and 2 share their input,
so two against one would often be one mistake counted twice.

**Optical flow is compared, not trusted.** With default settings it saw almost nothing move. One picture column per 5
degrees made it usable for slow fans, and it still loses fast ones. Letting it vote would turn many good answers into
"not sure". Leaving it out would hide why it was not chosen.

**One page for each question.** Speed, shaking and change used to be tabs under one result, and visitors did not find the last
two. Each now has its own page with one large answer. Details sit in tabs below it.

**No confidence percentage.** There is no honest way to calculate one here. The uncertainty is two differences
that anyone can check from the table on the page.

**Average along an arc, instead of filtering in time.** The first version read single points. A 2-blade fan at
400 RPM filmed at 30 fps then gave 100 RPM with autocorrelation, because folded harmonics made the pattern repeat only
every fourth blade. Averaging over half a blade gap fixed the cause.

**Lucas-Kanade instead of phase correlation for vibration.** Phase correlation over a small patch tends to pull
towards whole pixels. The tracker here recovers a 0.5 px movement within 5% on uncompressed frames.

**Noise floor from two halves of the wall.** A fixed threshold in pixels would be wrong for every other phone.
Splitting the still area measures the error of this clip, with its own light and compression.

**The ruler for millimetres is a line placed by hand.** Guessing the scale from the fan's size would be wrong
whenever the body is not in the same plane.

**Turn the frames in the browser.** Making a new video on the server for each step of the slider took seconds. Sending 90
small pictures once costs about 1.5 MB, and the slider then reacts at once.

**Drag shapes on the picture.** The first interface had five sliders for the circle and three for each box. Nobody thinks
about a fan as "centre, 48.5%". `ui/web/placer.js` draws the shapes over the first frame, and each handle also moves with the
arrow keys. It uses Streamlit's own component system, so there is no extra package and no build step.

**A fan to play with on the first screen.** Aliasing is the reason for most "not sure" answers and hard to explain in
words. The demo draws a frame only when its camera would take one, so the fan really does seem to stop or run backwards.

**Filming in the page, with a warning.** The recorder uses the browser's own camera and `MediaRecorder`, so there is no extra
package. Browsers usually give 30 frames a second and never slow motion, which is enough for a slow ceiling fan only. The
page says so next to the button, and the frame rate check still applies.

**Marks that turn at the trial speed.** `ui/web/freeze.html` finds one blade in the first frame and draws a short mark on the rim
for each blade, moving at the speed on the slider. In the plain film a wrong speed shows at once, because the marks leave the blades.

**One dark look, with the evidence in the middle.** The page is laid out like the software of a measuring camera: the fan, what
was made of it, and the answer. The middle picture is the polar strip that the methods really read, so a user can see the blades
pass and see a change of speed as a bend in the stripes. There is no second theme, because the pictures are judged by eye and
a bright page around them makes that harder. The printed sheet turns black on white to save ink.

**The kind of machine has to be chosen.** It used to start at "I do not know", and most first readings then ended in a list of
possible speeds. Now the button waits until the user has picked one, and "I do not know" is still among the choices.

**No temporary files.** PyAV can read the upload from memory, so there is nothing to clean up after a crash. The cost
is that an upload stays in memory while its page is open. That is why the limit is 100 MB.

**Job card files instead of accounts.** The hosted app forgets everything on restart. A file that the user keeps
needs no login and no database. Locally the log is an SQLite file.

**Sentences live in one TOML file.** The package returns short keys such as `methods_disagree`. This keeps the package
free of Streamlit and makes a second language possible without touching the code.

**Classical methods only.** A trained model would need many labelled clips and could not explain a wrong answer.
