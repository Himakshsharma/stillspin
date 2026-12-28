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
    pen.fillStyle = "#17191c";
    pen.fillRect(0, 0, 880, 600);
    pen.translate(440, 300);
    pen.scale(0.93, 0.93);
    pen.save();
    pen.rotate(turns * 2 * Math.PI);
    for (let blade = 0; blade < BLADES; blade += 1) {
      pen.save();
      pen.rotate((blade * 2 * Math.PI) / BLADES);
      pen.beginPath();
      pen.moveTo(40, -22);
      pen.lineTo(238, -40);
      pen.quadraticCurveTo(270, -36, 272, -4);
      pen.lineTo(270, 22);
      pen.quadraticCurveTo(264, 48, 236, 50);
      pen.lineTo(40, 26);
      pen.closePath();
      pen.fillStyle = "#c4c8cb";
      pen.fill();
      if (taped && blade === 0) {
        pen.fillStyle = "#d8352a";
        pen.fillRect(184, -35, 34, 82);
      }
      pen.restore();
    }
    pen.restore();
    pen.beginPath();
    pen.arc(0, 0, 54, 0, 2 * Math.PI);
    pen.fillStyle = "#6d7277";
    pen.fill();
    pen.beginPath();
    pen.arc(0, 0, 20, 0, 2 * Math.PI);
    pen.fillStyle = "#2a2d31";
    pen.fill();
    // The circle that the app draws around a real fan.
    pen.beginPath();
    pen.arc(0, 0, 288, 0, 2 * Math.PI);
    pen.lineWidth = 3;
    pen.strokeStyle = "#ff9333";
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
