// Field art shared by the game viewer and the end zone check page.
// Coordinates: viewBox 0 0 1200 533, 10 px per yard. The home team defends the left end zone all game.

const NS = "http://www.w3.org/2000/svg";
export const el = (tag, attrs = {}, parent) => {
  const e = document.createElementNS(NS, tag);
  for (const [k, v] of Object.entries(attrs)) e.setAttribute(k, v);
  if (parent) parent.appendChild(e);
  return e;
};
export const logo = (c) => `logos/${c}.png`;
export const KIND_COLORS = { run: "#3fb950", pass: "#58a6ff", inc: "#9aa4ae", neg: "#f85149", kick: "#bc8cff", td: "#f2cc60" };
export const absX = (side, yl) => 100 + (side === "home" ? 100 - yl : yl) * 10;

// End zone layout (along the 533 px width of the field): a logo near each sideline, the nickname between them.
const EZ_LOGO = 70;                       // logo size
const EZ_LOGO_CY = [58, 475];             // logo centers
const EZ_TEXT_MAX = 290;                  // nickname may use y = 121..411, clear of both logos with ~12 px to spare
const EZ_FONT = 58;

function lum(hex) {
  const h = hex.replace("#", "");
  const [r, g, b] = [0, 2, 4].map((i) => parseInt(h.slice(i, i + 2), 16) / 255)
    .map((v) => (v <= 0.03928 ? v / 12.92 : ((v + 0.055) / 1.055) ** 2.4));
  return 0.2126 * r + 0.7152 * g + 0.0722 * b;
}
const contrast = (a, b) => (Math.max(lum(a), lum(b)) + 0.05) / (Math.min(lum(a), lum(b)) + 0.05);

// Lettering colors that read on the team's end zone color.
export function endzoneInk(team) {
  const bg = team.color;
  const fill = contrast("#ffffff", bg) >= 2.2 ? "#ffffff" : "#111111";
  const cands = [team.color2, team.color3, fill === "#ffffff" ? "#000000" : "#ffffff"].filter(Boolean);
  const stroke = cands.find((c) => contrast(c, bg) >= 1.6 && c.toLowerCase() !== fill) ?? (fill === "#ffffff" ? "#000000" : "#ffffff");
  return { fill, stroke };
}

function goalpost(svg, endX, dir) {
  // seen from above, on the end line: crossbar 18.5 ft wide (~62 px), uprights, base reaching back past the end line
  const g = el("g", {}, svg), bx = endX + dir * 7, half = 31;
  el("line", { x1: endX, y1: 266, x2: bx, y2: 266, stroke: "#e8c200", "stroke-width": 6, "stroke-linecap": "round" }, g);
  el("line", { x1: bx, y1: 266 - half, x2: bx, y2: 266 + half, stroke: "#000", "stroke-opacity": .35, "stroke-width": 9, "stroke-linecap": "round" }, g);
  el("line", { x1: bx, y1: 266 - half, x2: bx, y2: 266 + half, stroke: "#ffd60a", "stroke-width": 6, "stroke-linecap": "round" }, g);
  for (const y of [266 - half, 266 + half]) el("circle", { cx: bx, cy: y, r: 5.5, fill: "#ffd60a", stroke: "#8a7300", "stroke-width": 1.5 }, g);
}

// "McCade's Fantasy Football" field paint: football badge + stacked wordmark
function fieldMark(svg, cx, cy) {
  const g = el("g", { transform: `translate(${cx} ${cy})`, opacity: .82 }, svg);
  const fb = el("g", { transform: "translate(-78 0) rotate(-28)" }, g);
  el("ellipse", { cx: 0, cy: 0, rx: 21, ry: 13, fill: "#7a3e12", stroke: "#fff", "stroke-width": 2.5 }, fb);
  el("line", { x1: -8, y1: 0, x2: 8, y2: 0, stroke: "#fff", "stroke-width": 2 }, fb);
  for (const x of [-5, -1.7, 1.7, 5]) el("line", { x1: x, y1: -3.5, x2: x, y2: 3.5, stroke: "#fff", "stroke-width": 1.6 }, fb);
  for (const x of [-15, 15]) el("line", { x1: x, y1: -8, x2: x, y2: 8, stroke: "#fff", "stroke-width": 1.8 }, fb);
  const name = el("text", { x: -50, y: -2, fill: "#fff", "font-size": 30, "font-weight": 900, "font-style": "italic",
    "letter-spacing": 1, "font-family": "system-ui, 'Segoe UI', sans-serif", stroke: "#1d4021", "stroke-width": 1, "paint-order": "stroke" }, g);
  name.innerHTML = 'M<tspan font-size="22">c</tspan>CADE’S';
  const sub = el("text", { x: -49, y: 17, fill: "#f2cc60", "font-size": 11.5, "font-weight": 800, "letter-spacing": 3.6,
    "font-family": "system-ui, 'Segoe UI', sans-serif" }, g);
  sub.textContent = "FANTASY FOOTBALL";
  el("line", { x1: -49, y1: 4, x2: 112, y2: 4, stroke: "#f2cc60", "stroke-width": 2 }, g);
}

// Shrink a rotated nickname until it fits between the two end zone logos.
function fitNickname(t, nick) {
  let len = 0;
  try { len = t.getComputedTextLength(); } catch { /* not rendered yet */ }
  if (!len) len = nick.length * EZ_FONT * 0.78 + (nick.length - 1) * 6;   // estimate when not measurable
  if (len > EZ_TEXT_MAX) {
    const k = EZ_TEXT_MAX / len;
    t.setAttribute("font-size", (EZ_FONT * k).toFixed(1));
    t.setAttribute("letter-spacing", (6 * k).toFixed(1));
  }
}

export function drawField(svg, T, home) {
  svg.innerHTML = "";
  const team = T[home];
  const defs = el("defs", {}, svg);
  for (const [k, c] of Object.entries(KIND_COLORS)) {
    const m = el("marker", { id: `ah-${k}`, viewBox: "0 0 10 10", refX: 8, refY: 5, markerWidth: 4.5, markerHeight: 4.5, orient: "auto-start-reverse" }, defs);
    el("path", { d: "M0,0 L10,5 L0,10 z", fill: c }, m);
  }
  // white sticker outline so a logo never disappears into its own team color
  const f = el("filter", { id: "logo-outline", x: "-20%", y: "-20%", width: "140%", height: "140%" }, defs);
  el("feMorphology", { in: "SourceAlpha", operator: "dilate", radius: 3, result: "grow" }, f);
  el("feFlood", { "flood-color": "#ffffff", result: "white" }, f);
  el("feComposite", { in: "white", in2: "grow", operator: "in", result: "outline" }, f);
  const mg = el("feMerge", {}, f);
  el("feMergeNode", { in: "outline" }, mg);
  el("feMergeNode", { in: "SourceGraphic" }, mg);

  for (let i = 0; i < 20; i++) el("rect", { x: 100 + i * 50, y: 0, width: 50, height: 533, fill: i % 2 ? "#2a6130" : "#2f6b35" }, svg);

  // end zones: both painted for the home team (color, nickname, two logos), goalposts on the end lines
  const ink = endzoneInk(team);
  const nick = team.nick.toUpperCase();
  for (const [x0, rot] of [[0, -90], [1100, 90]]) {
    el("rect", { x: x0, y: 0, width: 100, height: 533, fill: team.color }, svg);
    el("rect", { x: x0 + (x0 === 0 ? 96 : 0), y: 0, width: 4, height: 533, fill: "#fff", opacity: .85 }, svg);   // goal line
    const cx = x0 + 50;
    const t = el("text", { x: cx, y: 266, fill: ink.fill, stroke: ink.stroke, "stroke-width": 2.5, "paint-order": "stroke",
      "font-size": EZ_FONT, "font-weight": 900, "text-anchor": "middle", "dominant-baseline": "central",
      transform: `rotate(${rot} ${cx} 266)`, "letter-spacing": 6, "font-family": "system-ui, 'Segoe UI', sans-serif" }, svg);
    t.textContent = nick;
    fitNickname(t, nick);
    for (const cy of EZ_LOGO_CY) el("image", { href: logo(home), x: cx - EZ_LOGO / 2, y: cy - EZ_LOGO / 2, width: EZ_LOGO, height: EZ_LOGO,
      filter: "url(#logo-outline)", transform: `rotate(${rot} ${cx} ${cy})` }, svg);
    goalpost(svg, x0 === 0 ? 0 : 1200, x0 === 0 ? 1 : -1);
  }
  el("image", { href: logo(home), x: 600 - 85, y: 266 - 85, width: 170, height: 170, opacity: .95, filter: "url(#logo-outline)" }, svg);

  for (let y = 5; y <= 95; y += 5) el("line", { x1: 100 + y * 10, x2: 100 + y * 10, y1: 0, y2: 533, stroke: "#fff", "stroke-opacity": y % 10 ? .25 : .55, "stroke-width": y === 50 ? 3 : 2 }, svg);
  for (let y = 1; y < 100; y++) for (const hy of [12, 210, 323, 521]) el("line", { x1: 100 + y * 10, x2: 100 + y * 10, y1: hy - 5, y2: hy + 5, stroke: "#fff", "stroke-opacity": .3 }, svg);
  for (let y = 10; y <= 90; y += 10) {
    for (const ty of [62, 494]) el("text", { x: 100 + y * 10, y: ty, fill: "#fff", "fill-opacity": .55, "font-size": 34, "font-weight": 700, "text-anchor": "middle" }, svg).textContent = y <= 50 ? y : 100 - y;
  }
  fieldMark(svg, 100 + 75 * 10, 140);   // top right 25
  fieldMark(svg, 100 + 25 * 10, 393);   // bottom left 25
  return {
    drive: el("g", {}, svg),
    fd: el("line", { y1: 0, y2: 533, stroke: "#f2cc60", "stroke-width": 4, opacity: 0 }, svg),
    los: el("line", { y1: 0, y2: 533, stroke: "#4aa3ff", "stroke-width": 4, opacity: 0 }, svg),
    ball: el("ellipse", { cx: 600, cy: 266, rx: 14, ry: 9, fill: "#8b4513", stroke: "#fff", "stroke-width": 2, opacity: 0 }, svg),
  };
}
