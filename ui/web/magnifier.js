// Plays the measured movement on the picture of the machine, larger and slower than life.
const SLOWER = 10;
const CANVAS_WIDTH = 900;

export default function ({ data, parentElement }) {
  parentElement.stop?.();
  const { width, height, box, shifts, stepMs, words } = data;
  const canvas = parentElement.querySelector("canvas");
  const slider = parentElement.querySelector("input");
  const text = parentElement.querySelector(".text");
  const button = parentElement.querySelector("button");
  const zoom = CANVAS_WIDTH / width;
  canvas.width = CANVAS_WIDTH;
  canvas.height = Math.round(height * zoom);
  canvas.setAttribute("aria-label", words.picture);
  const pen = canvas.getContext("2d");
  const picture = new Image();
  let playing = !matchMedia("(prefers-reduced-motion: reduce)").matches;
  let started = performance.now();
  let request = null;

  function draw(step) {
    if (!picture.complete) return;
    const [left, top, wide, high] = box.map((value) => value * zoom);
    const enlarge = Number(slider.value);
    const dx = shifts[step][0] * enlarge * zoom;
    const dy = shifts[step][1] * enlarge * zoom;
    pen.globalAlpha = 1;
    pen.drawImage(picture, 0, 0, canvas.width, canvas.height);
    pen.fillStyle = "rgb(0 0 0 / 55%)";
    pen.fillRect(0, 0, canvas.width, canvas.height);
    // The dashed frame stays where the machine rests, so that the movement has a reference.
    pen.setLineDash([10, 8]);
    pen.lineWidth = 3;
    pen.strokeStyle = "#ffffff";
    pen.strokeRect(left, top, wide, high);
    pen.setLineDash([]);
    const sharper = picture.width / width;
    pen.drawImage(picture, ...box.map((value) => value * sharper), left + dx, top + dy, wide, high);
    pen.lineWidth = 5;
    pen.strokeStyle = "#ff9333";
    pen.strokeRect(left + dx, top + dy, wide, high);
  }

  function tick(now) {
    // The first frame can carry a time from just before the start.
    draw(Math.floor(Math.max(0, now - started) / (stepMs * SLOWER)) % shifts.length);
    if (playing) request = requestAnimationFrame(tick);
  }

  function setPlaying(on) {
    playing = on;
    button.textContent = on ? words.pause : words.play;
    cancelAnimationFrame(request);
    if (on) request = requestAnimationFrame(tick);
  }

  function label() {
    text.textContent = words.enlarged.replace("{times}", slider.value);
  }

  slider.max = data.most;
  if (parentElement.shown !== data.picture) slider.value = data.enlarge;
  parentElement.shown = data.picture;
  slider.oninput = () => { label(); if (!playing) draw(0); };
  button.onclick = () => setPlaying(!playing);
  picture.onload = () => { draw(0); setPlaying(playing); };
  picture.src = data.picture;
  label();
  parentElement.stop = () => cancelAnimationFrame(request);
  return parentElement.stop;
}
