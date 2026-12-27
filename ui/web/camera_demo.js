// A fan seen through a camera. It is drawn only when the camera takes a frame.
const BLADES = 3;

export default function ({ data, parentElement }) {
  if (parentElement.dataset?.ready || parentElement.ready) {
    parentElement.reword?.(data.words);
    return parentElement.stop;
  }
  parentElement.ready = true;
  const find = (selector) => parentElement.querySelector(selector);
  const canvas = find("canvas");
  const pen = canvas.getContext("2d");
  const reduced = matchMedia("(prefers-reduced-motion: reduce)").matches;
  let words = data.words;
  let fps = 30;
  let taped = false;
  let playing = !reduced;
  let turns = 0;
  let lastFrame = null;
  let timer = null;

  const slider = find(".speed input");

  function seenRpm(rpm) {
    // The blade pattern repeats every third of a turn, so only the remainder is visible.
    const perFrame = (rpm / 60 / fps) * BLADES;
    return ((perFrame - Math.round(perFrame)) * 60 * fps) / BLADES;
  }

  function report() {
    const real = Number(slider.value);
    const seen = seenRpm(real);
    const speed = Math.abs(seen);
    find(".real").textContent = `${real} RPM`;
    find(".seen").textContent = `${speed.toFixed(0)} RPM`;
    let verdict = words.same;
    if (real === 0) verdict = words.stopped;
    else if (speed < 12 && real > 30) verdict = words.frozen;
    else if (seen < 0 && real > 30) verdict = words.backwards;
    else if (Math.abs(speed - real) > 1) verdict = words.slower;
    find(".verdict").textContent = verdict;
  }

  function draw() {
    pen.setTransform(1, 0, 0, 1, 0, 0);
    pen.clearRect(0, 0, 880, 660);
    pen.translate(440, 330);
    pen.beginPath();
    pen.arc(0, 0, 262, 0, 2 * Math.PI);
    pen.fillStyle = "#24433f";
    pen.fill();
    pen.lineWidth = 12;
    pen.strokeStyle = "#102220";
    pen.stroke();
    pen.save();
    pen.rotate(turns * 2 * Math.PI);
    for (let blade = 0; blade < BLADES; blade += 1) {
      pen.save();
      pen.rotate((blade * 2 * Math.PI) / BLADES);
      pen.beginPath();
      pen.moveTo(34, -26);
      pen.lineTo(212, -50);
      pen.quadraticCurveTo(244, -44, 244, -6);
      pen.lineTo(242, 26);
      pen.quadraticCurveTo(236, 58, 210, 62);
      pen.lineTo(34, 30);
      pen.closePath();
      pen.fillStyle = "#ffffff";
      pen.fill();
      if (taped && blade === 0) {
        pen.fillStyle = "#ff5a4f";
        pen.fillRect(166, -42, 36, 96);
      }
      pen.restore();
    }
    pen.restore();
    pen.beginPath();
    pen.arc(0, 0, 50, 0, 2 * Math.PI);
    pen.fillStyle = "#ffd33d";
    pen.fill();
    drawFinder();
  }

  function drawFinder() {
    const half = 306;
    const arm = 76;
    pen.lineWidth = 8;
    pen.strokeStyle = "#ffffff";
    for (const [x, y] of [[-1, -1], [1, -1], [1, 1], [-1, 1]]) {
      pen.beginPath();
      pen.moveTo(x * (half - arm), y * half);
      pen.lineTo(x * half, y * half);
      pen.lineTo(x * half, y * (half - arm));
      pen.stroke();
    }
  }

  function tick(now) {
    if (lastFrame === null) lastFrame = now;
    // Count camera frames, not screen refreshes, so that a slow phone shows the same thing.
    const frames = Math.floor(((now - lastFrame) / 1000) * fps + 0.02);
    if (frames > 0) {
      lastFrame += (frames * 1000) / fps;
      if (now - lastFrame > 500) lastFrame = now;
      // Showing every camera frame as one step keeps the trick exact on any screen.
      turns = (turns + (slider.value / 60 / fps) * (frames > 4 ? 1 : frames)) % 1;
      draw();
    }
    timer = requestAnimationFrame(tick);
  }

  function setPlaying(on) {
    playing = on;
    cancelAnimationFrame(timer);
    lastFrame = null;
    if (on) timer = requestAnimationFrame(tick);
    find(".play").textContent = on ? words.pause : words.play;
  }

  for (const rate of [24, 30, 60]) {
    const button = document.createElement("button");
    button.type = "button";
    button.textContent = `${rate} fps`;
    button.setAttribute("aria-pressed", rate === fps);
    button.addEventListener("click", () => {
      fps = rate;
      for (const other of find(".rates").children) other.setAttribute("aria-pressed", other === button);
      report();
    });
    find(".rates").append(button);
  }
  find(".tape input").addEventListener("change", (event) => { taped = event.target.checked; draw(); });
  slider.addEventListener("input", report);
  find(".play").addEventListener("click", () => setPlaying(!playing));

  parentElement.reword = (next) => {
    words = next;
    find("h2").textContent = words.title;
    find(".speed span").textContent = words.speed;
    find(".real-name").textContent = words.real;
    find(".seen-name").textContent = words.seen;
    find(".tape span").textContent = words.tape;
    find(".rates").setAttribute("aria-label", words.rate);
    canvas.setAttribute("aria-label", words.picture);
    find(".play").textContent = playing ? words.pause : words.play;
    report();
  };
  parentElement.reword(words);
  find(".play").hidden = !reduced;
  draw();
  setPlaying(playing);
  parentElement.stop = () => { cancelAnimationFrame(timer); parentElement.ready = false; find(".rates").replaceChildren(); };
  return parentElement.stop;
}
