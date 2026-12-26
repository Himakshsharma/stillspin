// A ceiling fan seen through a camera. It is drawn only when the camera takes a frame.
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

  const knob = makeKnob(find(".knob"), {
    min: 0, max: 700, value: 190, step: 5, label: words.knob, onChange: report,
  });

  function seenRpm(rpm) {
    // The blade pattern repeats every third of a turn, so only the remainder is visible.
    const perFrame = (rpm / 60 / fps) * BLADES;
    return ((perFrame - Math.round(perFrame)) * 60 * fps) / BLADES;
  }

  function report() {
    const real = Math.round(knob.value);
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
    pen.clearRect(0, 0, 880, 880);
    pen.translate(440, 440);
    pen.save();
    pen.rotate(turns * 2 * Math.PI);
    for (let blade = 0; blade < BLADES; blade += 1) {
      pen.save();
      pen.rotate((blade * 2 * Math.PI) / BLADES);
      pen.fillStyle = "#12211c";
      pen.fillRect(60, -16, 90, 32);
      pen.beginPath();
      pen.moveTo(135, -36);
      pen.lineTo(392, -66);
      pen.quadraticCurveTo(428, -60, 428, -20);
      pen.lineTo(424, 34);
      pen.quadraticCurveTo(420, 60, 392, 60);
      pen.lineTo(135, 36);
      pen.closePath();
      pen.fillStyle = "#ffffff";
      pen.fill();
      pen.lineWidth = 5;
      pen.strokeStyle = "#0f5a47";
      pen.stroke();
      pen.beginPath();
      pen.moveTo(150, 0);
      pen.lineTo(400, -2);
      pen.lineWidth = 3;
      pen.stroke();
      if (taped && blade === 0) {
        pen.fillStyle = "#c92a22";
        pen.fillRect(318, -57, 44, 114);
      }
      pen.restore();
    }
    pen.restore();
    pen.beginPath();
    pen.arc(0, 0, 88, 0, 2 * Math.PI);
    pen.fillStyle = "#0f5a47";
    pen.fill();
    pen.beginPath();
    pen.arc(0, 0, 58, 0, 2 * Math.PI);
    pen.lineWidth = 4;
    pen.strokeStyle = "#c6dfcd";
    pen.stroke();
  }

  function tick(now) {
    if (lastFrame === null) lastFrame = now;
    // Count camera frames, not screen refreshes, so that a slow phone shows the same thing.
    const frames = Math.floor(((now - lastFrame) / 1000) * fps + 0.02);
    if (frames > 0) {
      lastFrame += (frames * 1000) / fps;
      if (now - lastFrame > 500) lastFrame = now;
      // Showing every camera frame as one step keeps the trick exact on any screen.
      turns = (turns + (knob.value / 60 / fps) * (frames > 4 ? 1 : frames)) % 1;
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
  find(".play").addEventListener("click", () => setPlaying(!playing));

  parentElement.reword = (next) => {
    words = next;
    find("h1").textContent = words.title;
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
  parentElement.stop = () => { cancelAnimationFrame(timer); parentElement.ready = false; find(".knob").replaceChildren(); find(".rates").replaceChildren(); };
  return parentElement.stop;
}
