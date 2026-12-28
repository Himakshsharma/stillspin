// Drag shapes over the first frame. Every handle also moves with the arrow keys.
const SVG = "http://www.w3.org/2000/svg";
const LOOK = {
  disc: "#ff9333",
  body: "#ffffff",
  still: "#8fc1ff",
  ruler: "#ff9333",
};

export default function ({ data, parentElement, setStateValue }) {
  const board = parentElement.querySelector(".board");
  const { width, height, picture, names } = data;
  const shapes = structuredClone(data.shapes);
  const svg = make("svg", { viewBox: `0 0 ${width} ${height}` });
  make("image", { href: picture, width, height }, svg);
  // An upright phone video at full width would be taller than the window.
  svg.style.maxWidth = `calc(78vh * ${width / height})`;
  const focused = [...board.querySelectorAll("[tabindex]")].indexOf(parentElement.activeElement);
  board.replaceChildren(svg);
  const redraws = [];

  function make(tag, parts, parent) {
    const node = document.createElementNS(SVG, tag);
    for (const [key, part] of Object.entries(parts)) node.setAttribute(key, part);
    parent?.append(node);
    return node;
  }
  const put = (node, parts) => { for (const [key, part] of Object.entries(parts)) node.setAttribute(key, part); };
  const keep = (value, low, high) => Math.min(high, Math.max(low, value));
  const redraw = () => redraws.forEach((paint) => paint());

  function save() {
    const rounded = JSON.parse(JSON.stringify(shapes, (_, value) => (typeof value === "number" ? Math.round(value * 10) / 10 : value)));
    setStateValue("shapes", rounded);
  }

  function pointIn(event) {
    const box = svg.getBoundingClientRect();
    return [((event.clientX - box.left) * width) / box.width, ((event.clientY - box.top) * height) / box.height];
  }

  // `where` gives the position of the handle, `move` takes the new one.
  function handle(node, name, where, move) {
    put(node, { tabindex: 0, role: "button", "aria-label": name });
    let grip = null;
    node.addEventListener("pointerdown", (event) => {
      event.stopPropagation();
      node.setPointerCapture(event.pointerId);
      const [x, y] = pointIn(event);
      const [atX, atY] = where();
      grip = [atX - x, atY - y];
    });
    node.addEventListener("pointermove", (event) => {
      if (!grip) return;
      const [x, y] = pointIn(event);
      move(x + grip[0], y + grip[1]);
      redraw();
    });
    node.addEventListener("pointerup", () => { if (grip) { grip = null; save(); } });
    node.addEventListener("pointercancel", () => { grip = null; });
    node.addEventListener("keydown", (event) => {
      const step = { ArrowLeft: [-1, 0], ArrowRight: [1, 0], ArrowUp: [0, -1], ArrowDown: [0, 1] }[event.key];
      if (!step) return;
      event.preventDefault();
      const size = event.shiftKey ? 10 : 2;
      const [x, y] = where();
      move(x + step[0] * size, y + step[1] * size);
      redraw();
    });
    node.addEventListener("keyup", (event) => { if (event.key.startsWith("Arrow")) save(); });
  }

  function dot(name, colour, where, move) {
    const group = make("g", { class: "handle" }, svg);
    const reach = make("circle", { r: 26, fill: "transparent" }, group);
    const face = make("circle", { class: "dot", r: 9, fill: colour, stroke: "#000", "stroke-width": 2 }, group);
    handle(group, name, where, move);
    redraws.push(() => {
      const [x, y] = where();
      for (const circle of [reach, face]) put(circle, { cx: x, cy: y });
    });
  }

  function addDisc(disc) {
    const long = () => (disc.tilt_deg * Math.PI) / 180;
    const outline = [["#000", 5], [LOOK.disc, 3]].map(([stroke, size]) => make("ellipse", { fill: "none", stroke, "stroke-width": size }, svg));
    redraws.push(() => outline.forEach((ring) => put(ring, {
      cx: disc.cx, cy: disc.cy, rx: disc.radius, ry: disc.radius * disc.squash,
      transform: `rotate(${disc.tilt_deg} ${disc.cx} ${disc.cy})`,
    })));
    if (data.fixedDisc) return;
    dot(names.centre, LOOK.disc, () => [disc.cx, disc.cy], (x, y) => {
      disc.cx = keep(x, 0, width);
      disc.cy = keep(y, 0, height);
    });
    dot(names.size, LOOK.disc,
      () => [disc.cx + disc.radius * Math.cos(long()), disc.cy + disc.radius * Math.sin(long())],
      (x, y) => {
        disc.radius = keep(Math.hypot(x - disc.cx, y - disc.cy), 15, width);
        disc.tilt_deg = (((Math.atan2(y - disc.cy, x - disc.cx) * 180) / Math.PI) % 360 + 360) % 360;
      });
    dot(names.oval, LOOK.disc,
      () => [disc.cx - disc.radius * disc.squash * Math.sin(long()), disc.cy + disc.radius * disc.squash * Math.cos(long())],
      (x, y) => {
        const across = -(x - disc.cx) * Math.sin(long()) + (y - disc.cy) * Math.cos(long());
        disc.squash = keep(Math.abs(across) / disc.radius, 0.3, 1);
      });
  }

  function addBox(kind, box) {
    const group = make("g", { class: "move" }, svg);
    const face = make("rect", { fill: LOOK[kind], "fill-opacity": 0.22, stroke: LOOK[kind], "stroke-width": 3 }, group);
    const tag = make("rect", { fill: LOOK[kind], height: 22 }, group);
    const text = make("text", {}, group);
    text.textContent = names[kind];
    handle(group, names[kind], () => [box.x, box.y], (x, y) => {
      box.x = keep(x, 0, width - 2 * box.side);
      box.y = keep(y, 0, height - box.side);
    });
    dot(`${names[kind]}: ${names.size}`, LOOK[kind], () => [box.x + 2 * box.side, box.y + box.side], (x, y) => {
      box.side = keep(Math.max((x - box.x) / 2, y - box.y), 12, Math.min((width - box.x) / 2, height - box.y));
    });
    redraws.push(() => {
      put(face, { x: box.x, y: box.y, width: 2 * box.side, height: box.side });
      put(tag, { x: box.x, y: box.y - 22, width: text.getComputedTextLength() + 14 });
      put(text, { x: box.x + 7, y: box.y - 6 });
    });
  }

  function addRuler(ruler) {
    const lines = [["#000", 6], [LOOK.ruler, 3]].map(([stroke, size]) => make("line", { stroke, "stroke-width": size }, svg));
    redraws.push(() => lines.forEach((line) => put(line, ruler)));
    for (const end of [1, 2]) {
      dot(names.ruler, LOOK.ruler, () => [ruler[`x${end}`], ruler[`y${end}`]], (x, y) => {
        ruler[`x${end}`] = keep(x, 0, width);
        ruler[`y${end}`] = keep(y, 0, height);
      });
    }
  }

  if (shapes.disc) addDisc(shapes.disc);
  if (shapes.still) addBox("still", shapes.still);
  if (shapes.body) addBox("body", shapes.body);
  if (shapes.ruler) addRuler(shapes.ruler);
  redraw();
  // Saving a move draws the board again, so put the keyboard back where it was.
  board.querySelectorAll("[tabindex]")[focused]?.focus();
  document.fonts?.ready.then(redraw);
}
