// A fan regulator. Drag it around, or use the arrow keys.
function makeKnob(place, { min, max, value, step, label, onChange }) {
  const SVG = "http://www.w3.org/2000/svg";
  const SWEEP = 270;
  const svg = document.createElementNS(SVG, "svg");
  svg.setAttribute("viewBox", "-60 -60 120 120");
  svg.setAttribute("role", "slider");
  svg.setAttribute("tabindex", "0");
  svg.setAttribute("aria-label", label);
  const add = (name, parts, parent = svg) => {
    const node = document.createElementNS(SVG, name);
    for (const [key, part] of Object.entries(parts)) node.setAttribute(key, part);
    parent.append(node);
    return node;
  };
  for (let mark = 0; mark <= 10; mark += 1) {
    const long = mark % 5 === 0;
    add("line", { x1: 0, x2: 0, y1: -57, y2: long ? -47 : -51, stroke: "#12211c", "stroke-width": long ? 2.5 : 1.5,
      transform: `rotate(${-SWEEP / 2 + (SWEEP * mark) / 10})` });
  }
  add("circle", { r: 43, fill: "#12211c" });
  const cap = add("g", {});
  add("circle", { r: 39, fill: "#f7b500" }, cap);
  for (let ridge = 0; ridge < 24; ridge += 1) {
    add("line", { x1: 0, x2: 0, y1: -39, y2: -34, stroke: "#12211c", "stroke-width": 1.2, transform: `rotate(${ridge * 15})` }, cap);
  }
  add("rect", { x: -4, y: -36, width: 8, height: 27, fill: "#12211c" }, cap);
  place.append(svg);

  let range = { min, max };
  let now = value;

  function show() {
    const share = (now - range.min) / (range.max - range.min);
    cap.setAttribute("transform", `rotate(${-SWEEP / 2 + SWEEP * share})`);
    svg.setAttribute("aria-valuemin", range.min.toFixed(1));
    svg.setAttribute("aria-valuemax", range.max.toFixed(1));
    svg.setAttribute("aria-valuenow", now.toFixed(1));
  }

  function set(next) {
    now = Math.min(range.max, Math.max(range.min, next));
    show();
    onChange(now);
  }

  const angleAt = (event) => {
    const box = svg.getBoundingClientRect();
    return Math.atan2(event.clientY - box.top - box.height / 2, event.clientX - box.left - box.width / 2);
  };
  let lastAngle = null;
  svg.addEventListener("pointerdown", (event) => {
    svg.setPointerCapture(event.pointerId);
    lastAngle = angleAt(event);
  });
  svg.addEventListener("pointermove", (event) => {
    if (lastAngle === null) return;
    const angle = angleAt(event);
    let moved = angle - lastAngle;
    if (moved > Math.PI) moved -= 2 * Math.PI;
    if (moved < -Math.PI) moved += 2 * Math.PI;
    lastAngle = angle;
    set(now + ((moved * 180) / Math.PI / SWEEP) * (range.max - range.min));
  });
  for (const end of ["pointerup", "pointercancel"]) svg.addEventListener(end, () => { lastAngle = null; });
  svg.addEventListener("keydown", (event) => {
    const steps = { ArrowUp: 1, ArrowRight: 1, ArrowDown: -1, ArrowLeft: -1, PageUp: 10, PageDown: -10 }[event.key];
    if (!steps) return;
    event.preventDefault();
    set(now + steps * step);
  });
  show();
  return {
    get value() { return now; },
    set,
    setRange(low, high, next) { range = { min: low, max: high }; set(next); },
  };
}
