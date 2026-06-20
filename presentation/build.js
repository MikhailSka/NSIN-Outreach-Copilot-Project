/* Outreach Copilot — NSI 2025/26 final presentation
 * pptxgenjs builder. Run with NODE_PATH set to the global modules dir:
 *   NODE_PATH="$(npm root -g)" node build.js
 */
const fs = require("fs");
const path = require("path");
const pptxgen = require("pptxgenjs");
const sharp = require("sharp");
const React = require("react");
const ReactDOMServer = require("react-dom/server");
const FA = require("react-icons/fa");

const ASSETS = path.join(__dirname, "assets");
if (!fs.existsSync(ASSETS)) fs.mkdirSync(ASSETS, { recursive: true });

// ---------------------------------------------------------------- palette
const C = {
  bgDark: "13101F",
  cardDark: "1E1730",
  cardDark2: "241B38",
  borderDark: "372D52",
  purple: "8B5CF6",
  purpleBright: "A78BFA",
  purpleDeep: "6D28D9",
  light: "F5F3FA",
  darkBox: "17122A",
  white: "FFFFFF",
  mutedD: "A99FC2",
  mutedL: "6A6280",
  ink: "1A1426",
  green: "34D399",
  yellow: "FBBF24",
  red: "F87171",
  footD: "6E648C",
  footL: "9A93AD",
};
const FONT = "Segoe UI";

// ---------------------------------------------------------------- glow bg
async function makeBg(file, base, glows) {
  const W = 2000, H = 1125;
  const defs = glows.map((g, i) =>
    `<radialGradient id="g${i}" cx="${g.cx}" cy="${g.cy}" r="${g.r}" gradientUnits="userSpaceOnUse">
      <stop offset="0%" stop-color="#${g.color}" stop-opacity="${g.op}"/>
      <stop offset="50%" stop-color="#${g.color}" stop-opacity="${(g.op * 0.28).toFixed(3)}"/>
      <stop offset="100%" stop-color="#${g.color}" stop-opacity="0"/>
    </radialGradient>`).join("");
  const rects = glows.map((_, i) => `<rect width="${W}" height="${H}" fill="url(#g${i})"/>`).join("");
  const svg = `<svg width="${W}" height="${H}" xmlns="http://www.w3.org/2000/svg"><defs>${defs}</defs>
    <rect width="${W}" height="${H}" fill="#${base}"/>${rects}</svg>`;
  await sharp(Buffer.from(svg)).png().toFile(file);
}

async function buildBackgrounds() {
  await makeBg(path.join(ASSETS, "bg-title.png"), C.bgDark, [
    { cx: 1480, cy: 320, r: 950, color: C.purple, op: 0.60 },
    { cx: 280, cy: 1020, r: 760, color: C.purpleDeep, op: 0.40 },
  ]);
  await makeBg(path.join(ASSETS, "bg-dark-r.png"), C.bgDark, [
    { cx: 1740, cy: 240, r: 820, color: C.purple, op: 0.50 },
    { cx: 1520, cy: 1140, r: 520, color: C.purpleDeep, op: 0.22 },
  ]);
  await makeBg(path.join(ASSETS, "bg-dark-l.png"), C.bgDark, [
    { cx: 250, cy: 980, r: 880, color: C.purple, op: 0.46 },
    { cx: 1880, cy: 150, r: 480, color: C.purpleBright, op: 0.18 },
  ]);
  await makeBg(path.join(ASSETS, "bg-dark-c.png"), C.bgDark, [
    { cx: 1420, cy: 560, r: 940, color: C.purple, op: 0.46 },
    { cx: 620, cy: 560, r: 520, color: C.purpleDeep, op: 0.22 },
  ]);
  await makeBg(path.join(ASSETS, "bg-light.png"), C.light, [
    { cx: 1760, cy: 1010, r: 720, color: C.purple, op: 0.20 },
    { cx: 140, cy: 110, r: 520, color: C.purpleBright, op: 0.14 },
  ]);
}

// ---------------------------------------------------------------- icons
async function icon(IconComponent, color = "#FFFFFF", size = 256) {
  const svg = ReactDOMServer.renderToStaticMarkup(
    React.createElement(IconComponent, { color, size: String(size) })
  );
  const png = await sharp(Buffer.from(svg)).png().toBuffer();
  return "image/png;base64," + png.toString("base64");
}
let I = {};
async function buildIcons() {
  const w = "#FFFFFF";
  I = {
    chat: await icon(FA.FaCommentDots, w),
    puzzle: await icon(FA.FaPuzzlePiece, w),
    clock: await icon(FA.FaRegClock, w),
    brain: await icon(FA.FaBrain, w),
    inbox: await icon(FA.FaInbox, w),
    search: await icon(FA.FaSearch, w),
    pen: await icon(FA.FaPenNib, w),
    chart: await icon(FA.FaChartLine, w),
    plug: await icon(FA.FaPlug, w),
    shield: await icon(FA.FaShieldAlt, w),
    wallet: await icon(FA.FaWallet, w),
    check: await icon(FA.FaCheckCircle, w),
    checkP: await icon(FA.FaCheckCircle, "#A78BFA"),
    swap: await icon(FA.FaExchangeAlt, w),
    doc: await icon(FA.FaRegFileAlt, w),
    warn: await icon(FA.FaExclamationTriangle, w),
    play: await icon(FA.FaPlay, w),
    lock: await icon(FA.FaLock, w),
    server: await icon(FA.FaServer, w),
    db: await icon(FA.FaDatabase, w),
    users: await icon(FA.FaUsers, w),
    bolt: await icon(FA.FaBolt, w),
  };
}

// ---------------------------------------------------------------- helpers
const sh = (o = {}) => ({ type: "outer", color: "000000", blur: 14, offset: 5, angle: 90, opacity: 0.28, ...o });
const shLight = (o = {}) => ({ type: "outer", color: "6D28D9", blur: 16, offset: 6, angle: 90, opacity: 0.14, ...o });
const M = 0.7;            // page margin
const CW = 13.333 - 2 * M; // content width (~11.93)

function plus(slide, onDark) {
  slide.addText("+ + +", {
    x: 11.4, y: 0.42, w: 1.6, h: 0.4, align: "right", margin: 0,
    fontFace: FONT, fontSize: 16, bold: true, charSpacing: 1,
    color: onDark ? C.purpleBright : C.purpleDeep,
  });
}
function kicker(slide, text, onDark) {
  slide.addShape("rect", { x: M, y: 0.66, w: 0.26, h: 0.26, fill: { color: C.purple } });
  slide.addText(text.toUpperCase(), {
    x: M + 0.4, y: 0.6, w: 9, h: 0.4, margin: 0, align: "left", valign: "middle",
    fontFace: FONT, fontSize: 13, bold: true, charSpacing: 3,
    color: onDark ? C.purpleBright : C.purpleDeep,
  });
}
function title(slide, text, onDark, opt = {}) {
  slide.addText(text, {
    x: M, y: opt.y || 1.12, w: opt.w || CW, h: opt.h || 1.0, margin: 0,
    fontFace: FONT, fontSize: opt.size || 33, bold: true, align: "left", valign: "top",
    color: onDark ? C.white : C.ink, lineSpacing: opt.size ? opt.size * 1.05 : 35,
  });
}
function footer(slide, n, onDark) {
  const col = onDark ? C.footD : C.footL;
  slide.addText("OUTREACH COPILOT", {
    x: M, y: 7.04, w: 5, h: 0.32, margin: 0, valign: "middle",
    fontFace: FONT, fontSize: 9, bold: true, charSpacing: 2, color: col,
  });
  slide.addText(n ? `${n} / 10` : "NSI 2025/26", {
    x: 13.333 - M - 5, y: 7.04, w: 5, h: 0.32, margin: 0, align: "right", valign: "middle",
    fontFace: FONT, fontSize: 9, bold: true, charSpacing: 2, color: col,
  });
}
function bgDark(slide, variant) { slide.background = { path: path.join(ASSETS, `bg-dark-${variant}.png`) }; }

// icon inside a purple circle
function iconCircle(slide, data, cx, cy, d, fill = C.purple) {
  slide.addShape("ellipse", { x: cx - d / 2, y: cy - d / 2, w: d, h: d, fill: { color: fill }, shadow: sh({ blur: 10, offset: 3, opacity: 0.35 }) });
  const id = d * 0.5;
  slide.addImage({ data, x: cx - id / 2, y: cy - id / 2, w: id, h: id });
}

// ================================================================ BUILD
async function build() {
  await buildBackgrounds();
  await buildIcons();

  const p = new pptxgen();
  p.defineLayout({ name: "WIDE", width: 13.333, height: 7.5 });
  p.layout = "WIDE";
  p.author = "Mikhail Skarakhodau";
  p.title = "Outreach Copilot — NSI 2025/26";

  // ---------------------------------------------------------- 0 · TITLE
  {
    const s = p.addSlide();
    s.background = { path: path.join(ASSETS, "bg-title.png") };
    plus(s, true);
    // logo lockup
    s.addShape("roundRect", { x: M, y: 0.9, w: 0.62, h: 0.62, rectRadius: 0.16, fill: { color: C.purple }, shadow: sh({ blur: 12, offset: 4, opacity: 0.4 }) });
    s.addImage({ data: I.chat, x: M + 0.16, y: 1.06, w: 0.3, h: 0.3 });
    s.addText("OUTREACH COPILOT", { x: M + 0.8, y: 0.9, w: 8, h: 0.62, margin: 0, valign: "middle", fontFace: FONT, fontSize: 14, bold: true, charSpacing: 3, color: C.mutedD });

    s.addText("Outreach\nCopilot", {
      x: M, y: 2.5, w: 9.6, h: 2.4, margin: 0, fontFace: FONT, fontSize: 78, bold: true,
      color: C.white, lineSpacing: 74,
    });
    s.addText("A local-first AI copilot for inbound recruiter outreach", {
      x: M, y: 5.05, w: 9.8, h: 0.6, margin: 0, fontFace: FONT, fontSize: 22, color: C.purpleBright,
    });
    s.addText([
      { text: "Mikhail Skarakhodau", options: { bold: true, color: C.white } },
      { text: "   ·   PJATK · Narzędzia Sztucznej Inteligencji · 2025/26", options: { color: C.mutedD } },
    ], { x: M, y: 5.75, w: 11, h: 0.4, margin: 0, fontFace: FONT, fontSize: 14 });
    footer(s, null, true);
  }

  // ---------------------------------------------------------- 1 · PROBLEM
  {
    const s = p.addSlide();
    bgDark(s, "r");
    plus(s, true);
    kicker(s, "The problem", true);
    title(s, "Being head-hunted is a pipeline problem", true);

    const cards = [
      { ic: I.puzzle, h: "Fragmented", b: "Inbox + LinkedIn — no single source of truth for who reached out." },
      { ic: I.clock, h: "Expensive per message", b: "Research + a tailored reply takes ~90 min and doesn't scale." },
      { ic: I.brain, h: "No memory, no metrics", b: "Forgotten threads; no data on what actually converts." },
    ];
    const gap = 0.45, cw = (CW - 2 * gap) / 3, cy0 = 3.15, chh = 3.0;
    cards.forEach((c, i) => {
      const x = M + i * (cw + gap);
      s.addShape("roundRect", { x, y: cy0, w: cw, h: chh, rectRadius: 0.1, fill: { color: C.cardDark }, line: { color: C.borderDark, width: 1 }, shadow: sh() });
      iconCircle(s, c.ic, x + 0.85, cy0 + 0.9, 0.95);
      s.addText(c.h, { x: x + 0.35, y: cy0 + 1.55, w: cw - 0.7, h: 0.7, margin: 0, fontFace: FONT, fontSize: 20, bold: true, color: C.white, valign: "top" });
      s.addText(c.b, { x: x + 0.35, y: cy0 + 2.15, w: cw - 0.7, h: 0.75, margin: 0, fontFace: FONT, fontSize: 14.5, color: C.mutedD, lineSpacing: 19 });
    });
    footer(s, "01", true);
  }

  // ---------------------------------------------------------- 2 · NUMBERS
  {
    const s = p.addSlide();
    s.background = { path: path.join(ASSETS, "bg-light.png") };
    plus(s, false);
    kicker(s, "Why it matters", false);
    title(s, "~90 min per message · ~15 h every week", false);

    const stats = [
      { big: "90 → 5", unit: "min", lab: "per message", accent: false },
      { big: "15h → 50m", unit: "", lab: "per week", accent: false },
      { big: "95%", unit: "", lab: "less time", accent: true },
    ];
    const gap = 0.45, cw = (CW - 2 * gap) / 3, cy0 = 3.0, chh = 2.55;
    stats.forEach((st, i) => {
      const x = M + i * (cw + gap);
      s.addShape("roundRect", { x, y: cy0, w: cw, h: chh, rectRadius: 0.1, fill: { color: st.accent ? C.purpleDeep : C.darkBox }, shadow: shLight() });
      s.addText([
        { text: st.big, options: { fontSize: 46, bold: true, color: st.accent ? C.white : C.purpleBright } },
        { text: st.unit ? " " + st.unit : "", options: { fontSize: 22, bold: true, color: C.mutedD } },
      ], { x: x + 0.1, y: cy0 + 0.5, w: cw - 0.2, h: 1.1, margin: 0, align: "center", valign: "middle", fontFace: FONT });
      s.addText(st.lab.toUpperCase(), { x: x + 0.1, y: cy0 + 1.72, w: cw - 0.2, h: 0.5, margin: 0, align: "center", fontFace: FONT, fontSize: 14, bold: true, charSpacing: 2, color: st.accent ? C.purpleBright : C.mutedD });
    });
    s.addText([
      { text: "Worked from one real pipeline — ", options: { color: C.mutedL } },
      { text: "~10 recruiter messages a week, ~33% progress.", options: { bold: true, color: C.ink } },
    ], { x: M, y: 5.95, w: CW, h: 0.5, margin: 0, align: "left", fontFace: FONT, fontSize: 16 });
    footer(s, "02", false);
  }

  // ---------------------------------------------------------- 3 · MARKET GAP
  {
    const s = p.addSlide();
    bgDark(s, "l");
    plus(s, true);
    kicker(s, "The market gap", true);
    title(s, "20 tools scanned. None do the inbound job.", true);

    const rows = [
      ["", "Inbound\ncapture", "AI reply to\nrecruiter", "Local &\nfree"],
      ["Teal / Huntr", "✗", "✗", "~"],
      ["Jobscan / Rezi", "✗", "✗", "✗"],
      ["Final Round AI", "✗", "✗", "~"],
      ["Outreach Copilot", "✓", "✓", "✓"],
    ];
    const tx = M, ty = 2.6, tw = 7.1, colW = [3.1, 1.333, 1.333, 1.333];
    const tbl = rows.map((r, ri) => r.map((cell, ci) => {
      const isHead = ri === 0, isOurs = ri === rows.length - 1, isLabel = ci === 0;
      let fill = isHead ? C.cardDark2 : (isOurs ? C.purpleDeep : C.cardDark);
      let color = C.white, bold = false;
      if (isHead) { color = C.mutedD; bold = true; }
      if (!isHead && !isLabel) { color = cell === "✓" ? C.green : (cell === "~" ? C.yellow : C.footD); bold = true; }
      if (isLabel && !isHead) { bold = isOurs; color = isOurs ? C.white : C.mutedD; }
      return { text: cell, options: { fill: { color }, color, bold, align: isLabel ? "left" : "center", valign: "middle", fontSize: isHead ? 12 : 17, fontFace: FONT, margin: isLabel ? [0, 0, 0, 8] : 0 } };
    }));
    // fix: fill must be the cell bg not text color — rebuild properly
    const tbl2 = rows.map((r, ri) => r.map((cell, ci) => {
      const isHead = ri === 0, isOurs = ri === rows.length - 1, isLabel = ci === 0;
      const fill = isHead ? C.cardDark2 : (isOurs ? C.purpleDeep : C.cardDark);
      let color = C.white, bold = false, size = 17;
      if (isHead) { color = C.mutedD; bold = true; size = 11.5; }
      else if (isLabel) { color = isOurs ? C.white : C.mutedD; bold = isOurs; size = 15; }
      else { color = cell === "✓" ? C.green : (cell === "~" ? C.yellow : C.footD); bold = true; }
      return { text: cell, options: { fill: { color: fill }, color, bold, fontFace: FONT, fontSize: size, align: isLabel ? "left" : "center", valign: "middle", margin: isLabel ? [2, 2, 2, 10] : 2 } };
    }));
    s.addTable(tbl2, { x: tx, y: ty, w: tw, colW, rowH: [0.62, 0.6, 0.6, 0.6, 0.66], border: { type: "solid", color: C.bgDark, pt: 3 } });

    // right column commentary
    const rx = tx + tw + 0.55, rw = 13.333 - M - rx;
    s.addText([
      { text: "Inbound capture + a grounded reply", options: { bold: true, color: C.white } },
      { text: " is built by ", options: { color: C.mutedD } },
      { text: "no one", options: { bold: true, color: C.purpleBright } },
      { text: ".", options: { color: C.mutedD } },
    ], { x: rx, y: 2.7, w: rw, h: 1.0, margin: 0, fontFace: FONT, fontSize: 18, lineSpacing: 24 });
    s.addText("Every incumbent is cloud-only & paid ($8–50/mo).", { x: rx, y: 3.75, w: rw, h: 0.7, margin: 0, fontFace: FONT, fontSize: 15, color: C.mutedD, lineSpacing: 20 });

    // white-space banner
    s.addShape("roundRect", { x: rx, y: 4.7, w: rw, h: 1.2, rectRadius: 0.1, fill: { color: C.cardDark }, line: { color: C.purple, width: 1.25 } });
    s.addText("WHITE SPACE", { x: rx + 0.35, y: 4.92, w: rw - 0.6, h: 0.35, margin: 0, fontFace: FONT, fontSize: 11, bold: true, charSpacing: 2, color: C.purpleBright });
    s.addText("inbound-first · local / private · IT-focused", { x: rx + 0.35, y: 5.28, w: rw - 0.7, h: 0.55, margin: 0, fontFace: FONT, fontSize: 16.5, bold: true, color: C.white });
    footer(s, "03", true);
  }

  // ---------------------------------------------------------- 4 · AI PIPELINE
  {
    const s = p.addSlide();
    s.background = { path: path.join(ASSETS, "bg-light.png") };
    plus(s, false);
    kicker(s, "How AI solves it", false);
    title(s, "One message → five AI steps", false);

    const steps = [
      { ic: I.inbox, h: "Capture", b: "email auto-caught or pasted" },
      { ic: I.brain, h: "Understand", b: "extract company, role, comp" },
      { ic: I.search, h: "Research", b: "company + role brief" },
      { ic: I.pen, h: "Draft", b: "tailored reply from your CV" },
      { ic: I.chart, h: "Track", b: "stored + analytics" },
    ];
    const n = steps.length, colW = CW / n, cyc = 3.35, d = 1.18;
    // connector line behind
    const first = M + colW * 0.5, last = M + colW * (n - 0.5);
    s.addShape("line", { x: first, y: cyc, w: last - first, h: 0, line: { color: C.purple, width: 2, dashType: "dash" } });
    steps.forEach((st, i) => {
      const cx = M + colW * (i + 0.5);
      iconCircle(s, st.ic, cx, cyc, d, C.purpleDeep);
      s.addShape("ellipse", { x: cx + 0.28, y: cyc - 0.74, w: 0.4, h: 0.4, fill: { color: C.purple }, line: { color: C.light, width: 2 } });
      s.addText(String(i + 1), { x: cx + 0.28, y: cyc - 0.74, w: 0.4, h: 0.4, margin: 0, align: "center", valign: "middle", fontFace: FONT, fontSize: 13, bold: true, color: C.white });
      s.addText(st.h, { x: cx - colW / 2 + 0.1, y: cyc + 0.78, w: colW - 0.2, h: 0.4, margin: 0, align: "center", fontFace: FONT, fontSize: 18, bold: true, color: C.ink });
      s.addText(st.b, { x: cx - colW / 2 + 0.12, y: cyc + 1.2, w: colW - 0.24, h: 0.8, margin: 0, align: "center", fontFace: FONT, fontSize: 13, color: C.mutedL, lineSpacing: 17 });
    });
    s.addText([
      { text: "AI does the three slow things: ", options: { color: C.mutedL } },
      { text: "parsing, researching, and first-draft writing.", options: { bold: true, color: C.ink } },
    ], { x: M, y: 5.95, w: CW, h: 0.5, margin: 0, fontFace: FONT, fontSize: 16 });
    footer(s, "04", false);
  }

  // ---------------------------------------------------------- 5 · AI TOOLING
  {
    const s = p.addSlide();
    bgDark(s, "r");
    plus(s, true);
    kicker(s, "The AI tooling choice", true);
    title(s, "One provider port, swappable adapters", true);

    // port box (center top)
    const pbw = 3.2, pbx = (13.333 - pbw) / 2, pby = 2.55;
    s.addShape("roundRect", { x: pbx, y: pby, w: pbw, h: 0.92, rectRadius: 0.1, fill: { color: C.cardDark }, line: { color: C.purple, width: 1.5 }, shadow: sh() });
    s.addImage({ data: I.plug, x: pbx + 0.34, y: pby + 0.27, w: 0.38, h: 0.38 });
    s.addText("LLM PROVIDER PORT", { x: pbx + 0.85, y: pby, w: pbw - 1, h: 0.92, margin: 0, valign: "middle", fontFace: FONT, fontSize: 16, bold: true, color: C.white });

    // three adapter chips
    const chips = ["Claude", "Google Gemini", "Local Ollama"];
    const cgap = 0.4, cw = (CW - 2 * cgap) / 3, cy = 4.0;
    chips.forEach((ch, i) => {
      const x = M + i * (cw + cgap);
      s.addShape("line", { x: 13.333 / 2, y: pby + 0.92, w: x + cw / 2 - 13.333 / 2, h: cy - (pby + 0.92), line: { color: "5E4E8C", width: 1.75 } });
      s.addShape("roundRect", { x, y: cy, w: cw, h: 0.72, rectRadius: 0.36, fill: { color: C.cardDark2 }, line: { color: C.purple, width: 1 } });
      s.addText(ch, { x, y: cy, w: cw, h: 0.72, margin: 0, align: "center", valign: "middle", fontFace: FONT, fontSize: 16, bold: true, color: C.purpleBright });
    });

    // three reasons
    const reasons = [
      { ic: I.wallet, h: "Cost", b: "run a local model at €0 — or reuse a subscription you already have" },
      { ic: I.shield, h: "Privacy", b: "the local Ollama option keeps everything fully on-device" },
      { ic: I.swap, h: "Adaptable", b: "swap to a paid cloud model — Claude or Gemini — for more power" },
    ];
    const ry = 5.15, rw = (CW - 2 * cgap) / 3;
    reasons.forEach((r, i) => {
      const x = M + i * (rw + cgap);
      iconCircle(s, r.ic, x + 0.4, ry + 0.4, 0.66, C.purple);
      s.addText(r.h, { x: x + 0.85, y: ry + 0.06, w: rw - 0.9, h: 0.42, margin: 0, fontFace: FONT, fontSize: 16, bold: true, color: C.white });
      s.addText(r.b, { x: x + 0.85, y: ry + 0.46, w: rw - 0.9, h: 0.9, margin: 0, fontFace: FONT, fontSize: 13, color: C.mutedD, lineSpacing: 17 });
    });
    s.addText("ADR-001", { x: 13.333 - M - 2, y: 1.2, w: 2, h: 0.35, margin: 0, align: "right", fontFace: FONT, fontSize: 12, bold: true, charSpacing: 1, color: C.purpleBright });
    footer(s, "05", true);
  }

  // ---------------------------------------------------------- 6 · ARCHITECTURE
  {
    const s = p.addSlide();
    s.background = { path: path.join(ASSETS, "bg-light.png") };
    plus(s, false);
    kicker(s, "Architecture", false);
    title(s, "All local — one command: docker compose up", false);

    // three-tier row
    const tiers = [
      { h: "Next.js", s: "Dashboard", d: "all the UI · no business logic", fill: C.purple, fg: C.white },
      { h: "FastAPI", s: "Backend (Python)", d: "AI pipeline · only DB writer", fill: C.darkBox, fg: C.white },
      { h: "PostgreSQL", s: "System of record", d: "conversations · drafts · stages", fill: C.cardDark2, fg: C.white },
    ];
    const gap = 0.5, tw = (CW - 2 * gap) / 3, ty = 2.85, th = 1.7;
    tiers.forEach((t, i) => {
      const x = M + i * (tw + gap);
      s.addShape("roundRect", { x, y: ty, w: tw, h: th, rectRadius: 0.1, fill: { color: t.fill }, shadow: shLight() });
      s.addText(t.h, { x: x + 0.3, y: ty + 0.25, w: tw - 0.6, h: 0.5, margin: 0, fontFace: FONT, fontSize: 22, bold: true, color: t.fg });
      s.addText(t.s, { x: x + 0.3, y: ty + 0.78, w: tw - 0.6, h: 0.35, margin: 0, fontFace: FONT, fontSize: 13.5, bold: true, color: t.fill === C.purple ? C.white : C.purpleBright });
      s.addText(t.d, { x: x + 0.3, y: ty + 1.12, w: tw - 0.6, h: 0.5, margin: 0, fontFace: FONT, fontSize: 12.5, color: t.fill === C.purple ? "EDE9FE" : C.mutedD });
      if (i < 2) s.addText("→", { x: x + tw, y: ty, w: gap, h: th, margin: 0, align: "center", valign: "middle", fontFace: FONT, fontSize: 26, bold: true, color: C.purpleDeep });
    });
    // external dependencies strip
    s.addText("EXTERNAL (behind hexagonal ports — swappable, testable)", { x: M, y: 4.85, w: CW, h: 0.35, margin: 0, fontFace: FONT, fontSize: 11.5, bold: true, charSpacing: 1.5, color: C.mutedL });
    const ext = ["Gmail — read-only", "Free web — research", "LLM — API or local"];
    const eg = 0.4, ew = (CW - 2 * eg) / 3, ey = 5.25;
    ext.forEach((e, i) => {
      const x = M + i * (ew + eg);
      s.addShape("roundRect", { x, y: ey, w: ew, h: 0.7, rectRadius: 0.08, fill: { color: C.white }, line: { color: C.purple, width: 1 }, shadow: shLight({ blur: 8, offset: 3, opacity: 0.1 }) });
      s.addText(e, { x, y: ey, w: ew, h: 0.7, margin: 0, align: "center", valign: "middle", fontFace: FONT, fontSize: 14, bold: true, color: C.ink });
    });
    s.addText("Modular monolith · hexagonal ports · feature-based modules", { x: M, y: 6.2, w: CW, h: 0.4, margin: 0, fontFace: FONT, fontSize: 14, italic: true, color: C.mutedL });
    footer(s, "06", false);
  }

  // ---------------------------------------------------------- 7 · ASYNC WIRING
  {
    const s = p.addSlide();
    bgDark(s, "l");
    plus(s, true);
    kicker(s, "How AI is wired in", true);
    title(s, "Capture is instant — AI runs in the background", true);

    const steps = [
      { n: "1", h: "Capture", b: "persist the message + mark it “Analyzing…” → return immediately" },
      { n: "2", h: "Background task", b: "extract → research → draft, off the request, on its own session" },
      { n: "3", h: "Poll & refresh", b: "the dashboard polls status; the badge clears when it's ready" },
    ];
    const ty = 3.0, th = 1.05, gap = 0.3;
    steps.forEach((st, i) => {
      const y = ty + i * (th + gap);
      s.addShape("roundRect", { x: M, y, w: 8.4, h: th, rectRadius: 0.1, fill: { color: C.cardDark }, line: { color: C.borderDark, width: 1 }, shadow: sh({ blur: 10, offset: 3 }) });
      s.addShape("ellipse", { x: M + 0.28, y: y + (th - 0.66) / 2, w: 0.66, h: 0.66, fill: { color: C.purpleDeep } });
      s.addText(st.n, { x: M + 0.28, y: y + (th - 0.66) / 2, w: 0.66, h: 0.66, margin: 0, align: "center", valign: "middle", fontFace: FONT, fontSize: 22, bold: true, color: C.white });
      s.addText(st.h, { x: M + 1.2, y: y + 0.14, w: 7, h: 0.4, margin: 0, fontFace: FONT, fontSize: 17, bold: true, color: C.white });
      s.addText(st.b, { x: M + 1.2, y: y + 0.52, w: 7.0, h: 0.5, margin: 0, fontFace: FONT, fontSize: 13.5, color: C.mutedD, lineSpacing: 17 });
    });
    // side note card
    const nx = M + 8.4 + 0.5, nw = 13.333 - M - nx;
    s.addShape("roundRect", { x: nx, y: ty, w: nw, h: th * 3 + gap * 2, rectRadius: 0.1, fill: { color: C.purpleDeep }, shadow: sh() });
    s.addImage({ data: I.shield, x: nx + 0.4, y: ty + 0.45, w: 0.5, h: 0.5 });
    s.addText("Graceful degradation", { x: nx + 0.4, y: ty + 1.15, w: nw - 0.8, h: 0.5, margin: 0, fontFace: FONT, fontSize: 18, bold: true, color: C.white });
    s.addText("Any AI stage may fail — the captured message is never rolled back.", { x: nx + 0.4, y: ty + 1.7, w: nw - 0.8, h: 1.4, margin: 0, fontFace: FONT, fontSize: 14.5, color: "EDE9FE", lineSpacing: 20 });
    footer(s, "07", true);
  }

  // ---------------------------------------------------------- 8 · DOCUMENTATION / TOGAF
  {
    const s = p.addSlide();
    s.background = { path: path.join(ASSETS, "bg-light.png") };
    plus(s, false);
    kicker(s, "Engineering & documentation", false);
    title(s, "Documented like a real system — TOGAF", false);

    const docs = [
      ["Vision & business case", "problem economics · 20-product market scan"],
      ["15 Functional Requirements", "what the system does — IEEE-830 / Wiegers"],
      ["8 Non-Functional Requirements", "quality targets — ISO 25010"],
      ["11 Architecture Decision Records", "every choice justified vs alternatives"],
      ["C4 + data model", "application & data architecture"],
      ["Risk register + maintenance docs", "14 risks · run / extend / hand-over"],
    ];
    const cols = 2, gap = 0.5;
    const cw = (CW - gap) / cols, chh = 0.92, gy = 2.7, rg = 0.26;
    docs.forEach((e, i) => {
      const r = Math.floor(i / cols), c = i % cols;
      const x = M + c * (cw + gap), y = gy + r * (chh + rg);
      s.addShape("roundRect", { x, y, w: cw, h: chh, rectRadius: 0.09, fill: { color: C.white }, line: { color: "E3DEF2", width: 1 }, shadow: shLight({ blur: 8, offset: 3, opacity: 0.1 }) });
      iconCircle(s, I.doc, x + 0.58, y + chh / 2, 0.56, C.purple);
      s.addText(e[0], { x: x + 1.0, y: y + 0.16, w: cw - 1.2, h: 0.4, margin: 0, valign: "middle", fontFace: FONT, fontSize: 16, bold: true, color: C.ink });
      s.addText(e[1], { x: x + 1.0, y: y + 0.52, w: cw - 1.15, h: 0.32, margin: 0, valign: "middle", fontFace: FONT, fontSize: 12.5, color: C.mutedL });
    });
    // delivered strip
    const fy = 6.05;
    s.addShape("roundRect", { x: M, y: fy, w: CW, h: 0.72, rectRadius: 0.09, fill: { color: C.darkBox }, shadow: shLight() });
    s.addText([
      { text: "Delivered:  ", options: { bold: true, color: C.purpleBright } },
      { text: "all 15 requirements built · dockerized · backend + web + E2E tests green", options: { color: C.white } },
    ], { x: M + 0.4, y: fy, w: CW - 0.8, h: 0.72, margin: 0, valign: "middle", fontFace: FONT, fontSize: 14.5 });
    footer(s, "08", false);
  }

  // ---------------------------------------------------------- 9 · DEMO
  {
    const s = p.addSlide();
    bgDark(s, "c");
    plus(s, true);
    kicker(s, "See it work", true);
    iconCircle(s, I.play, M + 0.55, 2.0, 1.1, C.purple);
    s.addText("Live demo", { x: M + 1.35, y: 1.45, w: 9, h: 1.1, margin: 0, valign: "middle", fontFace: FONT, fontSize: 52, bold: true, color: C.white });

    const items = [
      "Paste a real recruiter message → watch it analyze",
      "Brief + tailored draft appear; conversation tracked",
      "Out-of-scope message → it declines instead of inventing",
      "Analytics dashboard — the before / after, on real data",
    ];
    const gx = 0.5, gw = (CW - gx) / 2, gh = 1.0, gyy = 3.15, gyg = 0.3;
    items.forEach((t, i) => {
      const c = i % 2, r = Math.floor(i / 2);
      const x = M + c * (gw + gx), y = gyy + r * (gh + gyg);
      s.addShape("roundRect", { x, y, w: gw, h: gh, rectRadius: 0.1, fill: { color: C.cardDark }, line: { color: C.borderDark, width: 1 }, shadow: sh({ blur: 10, offset: 3 }) });
      s.addText(String(i + 1), { x: x + 0.25, y: y, w: 0.8, h: gh, margin: 0, align: "center", valign: "middle", fontFace: FONT, fontSize: 34, bold: true, color: C.purpleBright });
      s.addText(t, { x: x + 1.1, y, w: gw - 1.35, h: gh, margin: 0, valign: "middle", fontFace: FONT, fontSize: 15.5, color: C.white, lineSpacing: 19 });
    });
    s.addText("If the live run hiccups, a 2–3 min recording is the backup — the rubric ignores a technical failure when a recording exists.", { x: M, y: 6.35, w: CW, h: 0.5, margin: 0, fontFace: FONT, fontSize: 12.5, italic: true, color: C.mutedD });
    footer(s, "09", true);
  }

  // ---------------------------------------------------------- 10 · RISKS
  {
    const s = p.addSlide();
    s.background = { path: path.join(ASSETS, "bg-light.png") };
    plus(s, false);
    kicker(s, "Critical analysis", false);
    title(s, "Risks, limitations & mitigations", false);

    const risks = [
      { h: "Hallucination", b: "schema-validated, gap-flagged, human-reviewed" },
      { h: "Live-demo failure", b: "a recorded 2–3 min backup video" },
      { h: "Scope vs deadline", b: "Must-have core first; paste-first intake" },
    ];
    const gap = 0.45, cw = (CW - 2 * gap) / 3, cy0 = 2.95, chh = 2.15;
    risks.forEach((r, i) => {
      const x = M + i * (cw + gap);
      s.addShape("roundRect", { x, y: cy0, w: cw, h: chh, rectRadius: 0.1, fill: { color: C.white }, line: { color: "E3DEF2", width: 1 }, shadow: shLight({ blur: 8, offset: 3, opacity: 0.1 }) });
      s.addShape("rect", { x, y: cy0, w: cw, h: 0.12, fill: { color: C.red } });
      iconCircle(s, I.warn, x + 0.62, cy0 + 0.78, 0.7, C.red);
      s.addText(r.h, { x: x + 0.3, y: cy0 + 1.2, w: cw - 0.6, h: 0.4, margin: 0, fontFace: FONT, fontSize: 18, bold: true, color: C.ink });
      s.addText([
        { text: "→ ", options: { bold: true, color: C.purpleDeep } },
        { text: r.b, options: { color: C.mutedL } },
      ], { x: x + 0.3, y: cy0 + 1.6, w: cw - 0.6, h: 0.5, margin: 0, fontFace: FONT, fontSize: 13.5, lineSpacing: 17 });
    });
    // limits strip
    const fy = 5.6;
    s.addShape("roundRect", { x: M, y: fy, w: CW, h: 0.95, rectRadius: 0.09, fill: { color: C.darkBox }, shadow: shLight() });
    s.addText("v1 LIMITS — DELIBERATE & DOCUMENTED", { x: M + 0.4, y: fy + 0.16, w: CW - 0.8, h: 0.35, margin: 0, fontFace: FONT, fontSize: 11.5, bold: true, charSpacing: 1.5, color: C.purpleBright });
    s.addText([
      { text: "no LinkedIn API ", options: { bold: true, color: C.white } },
      { text: "(paste-based by design)", options: { color: C.mutedD } },
      { text: "    ·    single-user, no auth ", options: { bold: true, color: C.white } },
      { text: "(local only)", options: { color: C.mutedD } },
      { text: "    ·    drafts, never auto-sends ", options: { bold: true, color: C.white } },
      { text: "(you review first)", options: { color: C.mutedD } },
    ], { x: M + 0.4, y: fy + 0.48, w: CW - 0.8, h: 0.4, margin: 0, fontFace: FONT, fontSize: 13.5 });
    footer(s, "10", false);
  }

  // ---------------------------------------------------------- 11 · CLOSING
  {
    const s = p.addSlide();
    s.background = { path: path.join(ASSETS, "bg-title.png") };
    plus(s, true);
    s.addText("Thank you", { x: M, y: 1.7, w: 11, h: 1.4, margin: 0, fontFace: FONT, fontSize: 76, bold: true, color: C.white });
    s.addText("Questions?", { x: M, y: 3.15, w: 11, h: 0.8, margin: 0, fontFace: FONT, fontSize: 30, color: C.purpleBright });

    s.addShape("roundRect", { x: M, y: 4.3, w: CW, h: 1.5, rectRadius: 0.1, fill: { color: C.cardDark }, line: { color: C.borderDark, width: 1 }, shadow: sh() });
    s.addText([
      { text: "Delivered:  ", options: { bold: true, color: C.purpleBright } },
      { text: "15 / 15 functional requirements · dockerized · tests green · full documentation", options: { color: C.white } },
    ], { x: M + 0.45, y: 4.5, w: CW - 0.9, h: 0.45, margin: 0, fontFace: FONT, fontSize: 16.5 });
    s.addText([
      { text: "90 min → 5 min ", options: { bold: true, color: C.white } },
      { text: "per message — free & local.    ", options: { color: C.mutedD } },
      { text: "Next (v2): ", options: { bold: true, color: C.purpleBright } },
      { text: "interview-prep & CV-tailoring grounded in your tracked conversations.", options: { color: C.mutedD } },
    ], { x: M + 0.45, y: 5.05, w: CW - 0.9, h: 0.7, margin: 0, fontFace: FONT, fontSize: 14, lineSpacing: 19 });

    s.addText([
      { text: "Mikhail Skarakhodau", options: { bold: true, color: C.white } },
      { text: "   ·   Outreach Copilot   ·   PJATK NSI 2025/26", options: { color: C.mutedD } },
    ], { x: M, y: 6.25, w: 11, h: 0.4, margin: 0, fontFace: FONT, fontSize: 13 });
    footer(s, null, true);
  }

  const out = path.join(__dirname, "outreach-copilot.pptx");
  await p.writeFile({ fileName: out });
  console.log("WROTE " + out);
}

build().catch((e) => { console.error(e); process.exit(1); });
