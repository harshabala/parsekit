"""Build design/<product>.fig from design/tokens.json, design/motion.json and design/fig.json (coordinator, 2026-11-30).

Usage: python3 -I build_fig.py <repo>
Requires the openpencil CLI (0.17.0) and macOS `sips` on PATH.

design/fig.json:
  {"product": "Lively",
   "roles": {"accent": "LivelyBrand.primary", ...}          # optional: token names for bg, surface, ink, muted,
                                                            # accent, onAccent, border, danger, success
   "screens": [{"title": "Settings", "path": "assets/x.png"}],
   "states":  [{"title": "Empty library", "path": "docs/y.png"}]}

Pages: Tokens (colour and dimension variables, swatches, spacing, radius, type), Motion (an easing curve per motion
token, start/middle/end poses per @keyframes, reduced-motion coverage), States (button, field, card and toggle in
eight states drawn from the tokens, plus captured state screenshots) and Screens (captured screens).
Every token node is named after its token, and its source "file:line" is printed beside it.
"""

import base64
import json
import subprocess
import sys
import tempfile
from pathlib import Path

repo = Path(sys.argv[1]).resolve()
design = repo / "design"
tokens = json.loads((design / "tokens.json").read_text(encoding="utf-8"))
motion = json.loads((design / "motion.json").read_text(encoding="utf-8"))
cfg = json.loads((design / "fig.json").read_text(encoding="utf-8"))
slug = cfg["slug"]
fig_path = design / f"{slug}.fig"


def load_images(tmp: Path) -> list[dict]:
    out = []
    for group in ("screens", "states"):
        for i, item in enumerate(cfg.get(group, [])):
            src = (repo / item["path"]) if not item["path"].startswith("/") else Path(item["path"])
            if not src.exists():
                print(f"missing image, skipped: {item['path']}", file=sys.stderr)
                continue
            dst = tmp / f"{group}-{i}.png"
            subprocess.run(["sips", "-s", "format", "png", "-Z", "1440", str(src), "--out", str(dst)],
                           check=True, capture_output=True)
            info = subprocess.run(["sips", "-g", "pixelWidth", "-g", "pixelHeight", str(dst)],
                                  check=True, capture_output=True, text=True).stdout.split()
            w, h = int(info[info.index("pixelWidth:") + 1]), int(info[info.index("pixelHeight:") + 1])
            out.append({"group": group, "title": item["title"], "path": item["path"], "w": w, "h": h,
                        "b64": base64.b64encode(dst.read_bytes()).decode()})
    return out


JS = r"""
const T = __TOKENS__.tokens, M = __MOTION__, CFG = __CFG__, IMGS = __IMGS__;
const P = CFG.product;
await figma.loadFontAsync({ family: "Inter", style: "Regular" });
await figma.loadFontAsync({ family: "Inter", style: "Medium" });
await figma.loadFontAsync({ family: "Inter", style: "Semi Bold" });
await figma.loadFontAsync({ family: "Inter", style: "Bold" }).catch(() => {});

// ---------- colour parsing ----------
const NAMED = { white: "#ffffff", black: "#000000", transparent: "#00000000" };
function parseColor(v) {
  if (v == null || typeof v !== "string") return null;
  let s = v.trim().toLowerCase();
  if (NAMED[s]) s = NAMED[s];
  let m;
  if ((m = s.match(/^#([0-9a-f]{3,8})$/))) {
    let h = m[1];
    if (h.length === 3 || h.length === 4) h = h.split("").map(c => c + c).join("");
    if (h.length !== 6 && h.length !== 8) return null;
    return { r: parseInt(h.slice(0, 2), 16) / 255, g: parseInt(h.slice(2, 4), 16) / 255, b: parseInt(h.slice(4, 6), 16) / 255,
             a: h.length === 8 ? parseInt(h.slice(6, 8), 16) / 255 : 1 };
  }
  if ((m = s.match(/^rgba?\(\s*([\d.]+)[\s,]+([\d.]+)[\s,]+([\d.]+)(?:\s*[,/]\s*([\d.]+%?))?\s*\)$/))) {
    let a = m[4] === undefined ? 1 : (m[4].endsWith("%") ? parseFloat(m[4]) / 100 : Number(m[4]));
    return { r: m[1] / 255, g: m[2] / 255, b: m[3] / 255, a };
  }
  if ((m = s.match(/^hsla?\(\s*([\d.]+)(?:deg)?[\s,]+([\d.]+)%[\s,]+([\d.]+)%(?:\s*[,/]\s*([\d.]+%?))?\s*\)$/))) {
    const h = Number(m[1]) / 360, sat = m[2] / 100, l = m[3] / 100;
    const f = n => { const k = (n + h * 12) % 12, a2 = sat * Math.min(l, 1 - l); return l - a2 * Math.max(-1, Math.min(k - 3, 9 - k, 1)); };
    let a = m[4] === undefined ? 1 : (m[4].endsWith("%") ? parseFloat(m[4]) / 100 : Number(m[4]));
    return { r: f(0), g: f(8), b: f(4), a };
  }
  if ((m = s.match(/^oklch\(\s*([\d.]+)(%?)\s+([\d.]+)\s+([\d.]+)(?:deg)?(?:\s*\/\s*([\d.]+%?))?\s*\)$/))) {
    const L = Number(m[1]) / (m[2] ? 100 : 1), C = Number(m[3]), H = Number(m[4]) * Math.PI / 180;
    const A = C * Math.cos(H), B = C * Math.sin(H);
    const l_ = (L + 0.3963377774 * A + 0.2158037573 * B) ** 3, m_ = (L - 0.1055613458 * A - 0.0638541728 * B) ** 3,
          s_ = (L - 0.0894841775 * A - 1.2914855480 * B) ** 3;
    const lin = [4.0767416621 * l_ - 3.3077115913 * m_ + 0.2309699292 * s_, -1.2684380046 * l_ + 2.6097574011 * m_ - 0.3413193965 * s_,
                 -0.0041960863 * l_ - 0.7034186147 * m_ + 1.7076147010 * s_];
    const g = x => { x = Math.max(0, Math.min(1, x)); return x <= 0.0031308 ? 12.92 * x : 1.055 * x ** (1 / 2.4) - 0.055; };
    const a = m[5] === undefined ? 1 : (m[5].endsWith("%") ? parseFloat(m[5]) / 100 : Number(m[5]));
    return { r: g(lin[0]), g: g(lin[1]), b: g(lin[2]), a };
  }
  if ((m = s.match(/^(\d+)\s+(\d+)\s+(\d+)$/))) return { r: m[1] / 255, g: m[2] / 255, b: m[3] / 255, a: 1 };
  return null;
}
const hex = c => "#" + [c.r, c.g, c.b].map(n => Math.round(n * 255).toString(16).padStart(2, "0")).join("").toUpperCase()
  + (c.a !== undefined && c.a < 0.999 ? Math.round(c.a * 255).toString(16).padStart(2, "0").toUpperCase() : "");
const lum = c => 0.2126 * c.r + 0.7152 * c.g + 0.0722 * c.b;
const mix = (a, b, t) => ({ r: a.r + (b.r - a.r) * t, g: a.g + (b.g - a.g) * t, b: a.b + (b.b - a.b) * t, a: a.a ?? 1 });

// ---------- SwiftUI `scheme == .dark ? a : b` colours: resolve both branches ----------
function swiftColor(expr, dark, owner, depth = 0) {
  if (depth > 4 || expr == null) return null;
  let e = String(expr).trim().replace(/scheme == \.dark \? ([^:]+?) : ([^)]+)/g, (_, a, b) => (dark ? a : b).trim());
  let m, alpha = 1;
  while ((m = e.match(/^(.*)\.opacity\(([\d.]+)\)$/))) { alpha *= Number(m[2]); e = m[1].trim(); }
  let c = null;
  if ((m = e.match(/^Color\(hex: 0x([0-9A-Fa-f]{6})\)$/))) c = parseColor("#" + m[1]);
  else if (/^(Color)?\.?white$/.test(e)) c = parseColor("#ffffff");
  else if (/^(Color)?\.?black$/.test(e)) c = parseColor("#000000");
  else if (/^\w+$/.test(e) && T[`${owner}.${e}`]) {
    const t = T[`${owner}.${e}`], v = parseColor(dark ? t.$value : (t.$extensions?.modes?.light ?? t.$value));
    c = v || swiftColor(t.$value, dark, owner, depth + 1);
  }
  return c ? { ...c, a: (c.a ?? 1) * alpha } : null;
}
for (let pass = 0; pass < 3; pass++) for (const [name, tok] of Object.entries(T)) {
  if (tok.$type !== "color" || parseColor(tok.$value) || !/scheme == \.dark/.test(tok.$value)) continue;
  const owner = name.split(".").slice(0, -1).join(".");
  const d = swiftColor(tok.$value, true, owner), l = swiftColor(tok.$value, false, owner);
  if (d && l) { tok.note = `resolved from ${tok.$value}`; tok.$value = hex(d); tok.$extensions = { modes: { light: hex(l) } }; }
}

// ---------- variables ----------
const colorTokens = [], dimTokens = [], typeTokens = [], otherTokens = [];
for (const [name, tok] of Object.entries(T)) {
  const t = tok.$type;
  if (t === "color" && parseColor(tok.$value)) colorTokens.push([name, tok]);
  else if (t === "typography" || t === "fontFamily") typeTokens.push([name, tok]);
  else if (t === "dimension" && /^-?[\d.]+(px|pt|rem)?$/.test(String(tok.$value))) dimTokens.push([name, tok]);
  else otherTokens.push([name, tok]);
}
const modeKeys = [];
for (const [, tok] of colorTokens) for (const k of Object.keys(tok.$extensions?.modes || {}))
  if (!modeKeys.includes(k) && parseColor(tok.$extensions.modes[k])) modeKeys.push(k);
const forcedBg = CFG.roles?.bg && T[CFG.roles.bg] && parseColor(T[CFG.roles.bg].$value);
const baseDark = CFG.baseDark ?? (forcedBg ? lum(forcedBg) < 0.4 : null) ?? (() => { const c = colorTokens.map(([, t]) => parseColor(t.$value)).filter(c => c.a > 0.9);
  return c.length ? c.filter(x => lum(x) < 0.4).length >= c.length / 2 : true; })();

const varName = n => n.replace(/^--/, "").replace(/\./g, "/").replace(/[^\w/-]/g, "_");
const colorCol = figma.variables.createVariableCollection(`${P} / Colour`);
const baseMode = colorCol.modes[0].modeId;
colorCol.renameMode(baseMode, baseDark ? "dark (base)" : "light (base)");
const modeIds = {};
for (const k of modeKeys.slice(0, 6)) {
  const label = k.replace(/[:\[\]"=.,()]/g, " ").replace(/\s+/g, " ").trim().slice(0, 40) || "mode";
  modeIds[k] = colorCol.addMode(label);
}
const varByHex = {}, varByName = {};
for (const [name, tok] of colorTokens) {
  const v = figma.variables.createVariable(varName(name), colorCol, "COLOR");
  const base = parseColor(tok.$value);
  v.setValueForMode(baseMode, base);
  for (const [k, id] of Object.entries(modeIds)) v.setValueForMode(id, parseColor(tok.$extensions?.modes?.[k]) || base);
  v.description = `source ${tok.source}` + (tok.note ? ` · ${tok.note}` : "");
  varByName[name] = v;
  if (!varByHex[hex(base)]) varByHex[hex(base)] = v;
}
const dimCol = figma.variables.createVariableCollection(`${P} / Dimension`);
const dimMode = dimCol.modes[0].modeId;
const px = v => { const m = String(v).match(/^(-?[\d.]+)(px|pt|rem)?$/); return m ? Number(m[1]) * (m[2] === "rem" ? 16 : 1) : null; };
for (const [name, tok] of dimTokens) {
  const v = figma.variables.createVariable(varName(name), dimCol, "FLOAT");
  v.setValueForMode(dimMode, px(tok.$value));
  v.description = `source ${tok.source}`;
}

// ---------- roles ----------
function role(key, patterns, fallback) {
  const forced = CFG.roles?.[key];
  if (forced && T[forced]) return parseColor(T[forced].$value) || fallback;
  for (const re of patterns) {
    const hit = colorTokens.find(([n, t]) => re.test(n) && parseColor(t.$value).a > 0.5);
    if (hit) return parseColor(hit[1].$value);
  }
  return fallback;
}
const R = {};
R.bg = role("bg", [/(^|[.-])(canvas|background|bg)$/i, /canvas|background/i], baseDark ? parseColor("#0b0b0c") : parseColor("#f7f7f4"));
R.surface = role("surface", [/(card|surface)(-card)?$/i, /card|surface|elevated/i], mix(R.bg, baseDark ? {r:1,g:1,b:1} : {r:0,g:0,b:0}, 0.06));
R.ink = role("ink", [/(^|[.-])(ink|foreground|fg|text)$/i, /ink|foreground|text/i], baseDark ? parseColor("#ffffff") : parseColor("#16201c"));
R.muted = role("muted", [/muted|mute|secondary/i], mix(R.ink, R.bg, 0.45));
R.accent = role("accent", [/(^|[.-])(primary|accent|brand)$/i, /primary|accent|brand/i], parseColor("#2457a6"));
R.onAccent = role("onAccent", [/on-?primary|on-?accent/i], lum(R.accent) > 0.55 ? parseColor("#000000") : parseColor("#ffffff"));
R.border = role("border", [/hairline$|border$|separator|outline|line$/i], mix(R.ink, R.bg, 0.82));
R.danger = role("danger", [/danger|error|destructive|high-?risk/i], parseColor("#cf2d56"));
R.success = role("success", [/success|ok$|low-?risk/i], parseColor("#1f8a65"));

// ---------- drawing ----------
function paint(c, opacity) {
  const p = { type: "SOLID", color: { r: c.r, g: c.g, b: c.b }, opacity: opacity ?? (c.a ?? 1) };
  const v = c.__var || varByHex[hex({ ...c, a: 1 })] || varByHex[hex(c)];
  if (v) { try { return figma.variables.setBoundVariableForPaint(p, "color", v); } catch (_) {} }
  return p;
}
function frame(name, x, y, w, h, fill, stroke, radius) {
  const f = figma.createFrame(); f.name = name; f.x = Math.round(x); f.y = Math.round(y); f.resize(Math.max(1, Math.round(w)), Math.max(1, Math.round(h)));
  f.fills = fill ? [paint(fill)] : []; if (stroke) { f.strokes = [paint(stroke)]; f.strokeWeight = 1; }
  if (radius) f.cornerRadius = radius; f.clipsContent = true; return f;
}
function rect(name, x, y, w, h, fill, stroke, radius) {
  const r = figma.createRectangle(); r.name = name; r.x = Math.round(x); r.y = Math.round(y); r.resize(Math.max(1, Math.round(w)), Math.max(1, Math.round(h)));
  r.fills = fill ? [paint(fill)] : []; if (stroke) { r.strokes = [paint(stroke)]; r.strokeWeight = 1; }
  if (radius) r.cornerRadius = radius; return r;
}
const STYLE = w => ({ thin: "Regular", ultraLight: "Regular", light: "Regular", regular: "Regular", medium: "Medium",
  semibold: "Semi Bold", bold: "Bold", heavy: "Bold", black: "Bold" }[w] || (Number(w) >= 700 ? "Bold" : Number(w) >= 600 ? "Semi Bold" : Number(w) >= 500 ? "Medium" : "Regular"));
function text(name, s, x, y, size, color, style, maxW) {
  const t = figma.createText(); t.name = name; t.fontName = { family: "Inter", style: style || "Regular" };
  t.fontSize = Math.max(10, Math.round(size)); t.characters = String(s); t.fills = [paint(color || R.ink)];
  t.x = Math.round(x); t.y = Math.round(y);
  if (maxW) { t.textAutoResize = "HEIGHT"; t.resize(Math.round(maxW), t.height); }
  return t;
}
const short = (s, n) => (s = String(s)).length > n ? s.slice(0, n - 1) + "…" : s;
function header(parent, eyebrow, title, sub, w) {
  parent.appendChild(text("Eyebrow", eyebrow.toUpperCase(), 48, 40, 12, R.accent, "Semi Bold"));
  parent.appendChild(text("Title", title, 48, 62, 32, R.ink, "Semi Bold"));
  parent.appendChild(text("Subtitle", sub, 48, 108, 14, R.muted, "Regular", w - 96));
  parent.appendChild(rect("Divider", 48, 150, w - 96, 1, R.border));
}
function section(parent, label, y, w) {
  parent.appendChild(text(`Section / ${label}`, label, 48, y, 20, R.ink, "Semi Bold"));
  parent.appendChild(rect("Rule", 48, y + 34, w - 96, 1, R.border));
  return y + 56;
}

// ================= TOKENS =================
const W = 1600;
const tokensPage = figma.currentPage; tokensPage.name = "Tokens";
for (const c of [...tokensPage.children]) c.remove();
const tb = frame(`${P} — Tokens`, 0, 0, W, 4000, R.bg); tokensPage.appendChild(tb);
header(tb, `${P} design system`, "Tokens",
  `Extracted from code; every value names its source file and line. Change a colour or size in the Variables panel ` +
  `(collections "${P} / Colour" and "${P} / Dimension"), then list the change in design/CHANGES.md for the coding agent.` +
  (modeKeys.length ? ` Modes: ${modeKeys.slice(0, 6).join(" · ")}.` : ""), W);
let y = section(tb, `Colour (${colorTokens.length})`, 184, W);
const CW = 178, CH = 150, GAP = 16, PER = 8;
colorTokens.forEach(([name, tok], i) => {
  const x = 48 + (i % PER) * (CW + GAP), yy = y + Math.floor(i / PER) * (CH + GAP);
  const card = frame(`Swatch / ${name}`, x, yy, CW, CH, R.surface, R.border, 8);
  const base = parseColor(tok.$value);
  const modes = Object.entries(tok.$extensions?.modes || {}).map(([k, v]) => [k, parseColor(v)]).filter(([, c]) => c);
  card.appendChild(rect(`Fill / ${name}`, 0, 0, modes.length ? CW / 2 : CW, 76, { ...base, __var: varByName[name] }));
  if (modes.length) card.appendChild(rect(`Fill (${short(modes[0][0], 20)}) / ${name}`, CW / 2, 0, CW / 2, 76, modes[0][1]));
  card.appendChild(text("Name", short(name, 24), 10, 84, 12, R.ink, "Medium", CW - 20));
  card.appendChild(text("Value", hex(base) + (modes.length ? ` · ${hex(modes[0][1])}` : ""), 10, 102, 11, R.muted));
  card.appendChild(text("Source", short(tok.source, 30), 10, 120, 10, R.muted));
  tb.appendChild(card);
});
y += Math.ceil(colorTokens.length / PER) * (CH + GAP) + 40;

const radii = dimTokens.filter(([n]) => /radius|rounded|corner/i.test(n));
const spaces = dimTokens.filter(([n]) => !/radius|rounded|corner/i.test(n));
if (spaces.length) {
  y = section(tb, `Spacing and sizes (${spaces.length})`, y, W);
  spaces.forEach(([name, tok], i) => {
    const col = i % 2, row = Math.floor(i / 2), x = 48 + col * 760, yy = y + row * 34;
    tb.appendChild(text(`Label / ${name}`, short(name, 34), x, yy + 4, 12, R.ink, "Medium"));
    tb.appendChild(text("Value", `${tok.$value}`, x + 260, yy + 4, 12, R.muted));
    tb.appendChild(rect(`Bar / ${name}`, x + 340, yy + 6, Math.min(360, Math.max(2, px(tok.$value) * 3)), 14, R.accent, null, 3));
  });
  y += Math.ceil(spaces.length / 2) * 34 + 40;
}
if (radii.length) {
  y = section(tb, `Radius (${radii.length})`, y, W);
  radii.forEach(([name, tok], i) => {
    const x = 48 + i * 150;
    const r = rect(`Radius / ${name}`, x, y, 96, 72, R.surface, R.ink, Math.min(36, px(tok.$value))); tb.appendChild(r);
    tb.appendChild(text("Name", short(name, 18), x, y + 82, 11, R.ink, "Medium", 140));
    tb.appendChild(text("Value", `${tok.$value} · ${short(tok.source, 22)}`, x, y + 100, 10, R.muted, "Regular", 140));
  });
  y += 140;
}
if (typeTokens.length) {
  y = section(tb, `Type (${typeTokens.length})`, y, W);
  for (const [name, tok] of typeTokens) {
    if (tok.$type === "typography") {
      const v = tok.$value, size = Math.min(48, px(v.fontSize) || 14);
      tb.appendChild(text(`Type / ${name}`, `${name.split(".").pop()} — The quick brown fox`, 48, y, size, R.ink, STYLE(v.fontWeight)));
      tb.appendChild(text("Spec", `${v.fontSize} · ${v.fontWeight} · ${v.fontFamily}${v.textStyle ? " · ." + v.textStyle : ""} · ${tok.source}`, 900, y + 4, 11, R.muted, "Regular", 640));
      y += Math.max(size * 1.4, 28) + 10;
    } else {
      tb.appendChild(text(`Family / ${name}`, `${name}: ${short(tok.$value, 90)}`, 48, y, 14, R.ink, "Medium", 840));
      tb.appendChild(text("Source", tok.source, 900, y + 2, 11, R.muted));
      y += 34;
    }
  }
  y += 30;
}
if (otherTokens.length) {
  y = section(tb, `Other tokens (${otherTokens.length})`, y, W);
  otherTokens.slice(0, 80).forEach(([name, tok], i) => {
    const val = typeof tok.$value === "object" ? JSON.stringify(tok.$value) : tok.$value;
    tb.appendChild(text(`Token / ${name}`, short(name, 40), 48, y + i * 26, 12, R.ink, "Medium"));
    tb.appendChild(text("Value", short(val, 90), 420, y + i * 26, 12, R.muted, "Regular"));
    tb.appendChild(text("Source", short(tok.source, 40), 1160, y + i * 26, 11, R.muted));
  });
  y += Math.min(80, otherTokens.length) * 26 + 40;
}
tb.resize(W, y + 40);

// ================= MOTION =================
const motionPage = figma.createPage(); motionPage.name = "Motion";
const mb = frame(`${P} — Motion`, 0, 0, W, 3000, R.bg); motionPage.appendChild(mb);
const mtoks = Object.entries(M.motion_tokens || {}), kfs = Object.entries(M.keyframes || {});
header(mb, `${P} design system`, "Motion",
  `${mtoks.length} motion tokens, ${kfs.length} keyframe animations, and ${(M.reduced_motion_sources || M.reduced_motion_blocks || []).length ?? 0} places that honour reduced motion. ` +
  "Curves are drawn from each token's easing; keyframe cards show the start, middle and end poses on a sample box.", W);
y = 184;
const BEZ = { linear: [0, 0, 1, 1], ease: [0.25, 0.1, 0.25, 1], easeIn: [0.42, 0, 1, 1], "ease-in": [0.42, 0, 1, 1],
  easeOut: [0, 0, 0.58, 1], "ease-out": [0, 0, 0.58, 1], easeInOut: [0.42, 0, 0.58, 1], "ease-in-out": [0.42, 0, 0.58, 1] };
function curvePoints(tok) {
  const v = String(tok.$value || "") + " " + (tok.easing || "");
  let m = v.match(/cubic-bezier\(\s*([-\d.]+)\s*,\s*([-\d.]+)\s*,\s*([-\d.]+)\s*,\s*([-\d.]+)\s*\)/);
  const pts = [];
  if (/spring|snappy|bouncy|smooth/.test(v) && !m) {
    const damp = Number(tok.dampingFraction ?? (1 - Number(tok.bounce ?? 0))) || 0.85;
    for (let i = 0; i <= 40; i++) { const t = i / 40, w = 12, z = Math.min(0.999, damp);
      const wd = w * Math.sqrt(1 - z * z); pts.push([t, 1 - Math.exp(-z * w * t) * (Math.cos(wd * t) + (z * w / wd) * Math.sin(wd * t))]); }
    return pts;
  }
  const b = m ? m.slice(1).map(Number) : (BEZ[tok.easing] || BEZ[(v.match(/(ease-in-out|ease-in|ease-out|easeInOut|easeIn|easeOut|linear|ease)\b/) || [])[1]] || BEZ.ease);
  for (let i = 0; i <= 40; i++) { const s = i / 40, u = 1 - s;
    pts.push([3 * u * u * s * b[0] + 3 * u * s * s * b[2] + s * s * s, 3 * u * u * s * b[1] + 3 * u * s * s * b[3] + s * s * s]); }
  return pts;
}
if (mtoks.length) {
  y = section(mb, `Motion tokens (${mtoks.length})`, y, W);
  mtoks.forEach(([name, tok], i) => {
    const x = 48 + (i % 4) * 380, yy = y + Math.floor(i / 4) * 250;
    const card = frame(`Motion / ${name}`, x, yy, 360, 230, R.surface, R.border, 10);
    const plot = frame("Curve", 16, 16, 150, 120, R.bg, R.border, 6); card.appendChild(plot);
    for (const [t, v] of curvePoints(tok)) plot.appendChild(rect("dot", 8 + t * 130, 104 - Math.max(-0.2, Math.min(1.25, v)) * 88, 3, 3, R.accent, null, 2));
    card.appendChild(text("Name", short(name, 30), 180, 18, 13, R.ink, "Semi Bold", 165));
    const spec = [tok.easing && `easing ${tok.easing}`, tok.duration && `duration ${tok.duration}`, tok.response && `response ${tok.response}`,
      tok.dampingFraction && `damping ${tok.dampingFraction}`, tok.bounce && `bounce ${tok.bounce}`, tok.repeat && `repeat ${tok.repeat}`].filter(Boolean);
    card.appendChild(text("Spec", spec.length ? spec.join("\n") : short(tok.$value, 60), 180, 58, 11, R.muted, "Regular", 165));
    card.appendChild(text("Value", short(tok.$value, 120), 16, 148, 10, R.muted, "Regular", 328));
    card.appendChild(text("Source", tok.source, 16, 204, 10, R.muted));
    mb.appendChild(card);
  });
  y += Math.ceil(mtoks.length / 4) * 250 + 30;
}
function parseDecls(s) {
  const o = {}; for (const part of String(s).split(";")) { const [k, ...v] = part.split(":"); if (k && v.length) o[k.trim()] = v.join(":").trim(); } return o;
}
function pose(d, size) {
  const o = { opacity: d.opacity !== undefined ? Number(d.opacity) : 1, tx: 0, ty: 0, sc: 1, rot: 0 };
  const tr = (d.transform || "") + " " + (d.translate ? `translate(${d.translate.split(/\s+/).join(",")})` : "") + (d.scale ? ` scale(${d.scale})` : "");
  const len = v => { v = String(v).trim(); return v.endsWith("%") ? parseFloat(v) / 100 * size : parseFloat(v) || 0; };
  let m;
  if ((m = tr.match(/translate(?:3d)?\(\s*([^,)]+)(?:,\s*([^,)]+))?/))) { o.tx = len(m[1]); o.ty = m[2] ? len(m[2]) : 0; }
  if ((m = tr.match(/translateX\(\s*([^)]+)\)/))) o.tx = len(m[1]);
  if ((m = tr.match(/translateY\(\s*([^)]+)\)/))) o.ty = len(m[1]);
  if ((m = tr.match(/scale(?:X|Y)?\(\s*([\d.]+)/))) o.sc = Number(m[1]);
  if ((m = tr.match(/rotate\(\s*([-\d.]+)deg/))) o.rot = Number(m[1]);
  return o;
}
if (kfs.length) {
  y = section(mb, `Keyframes (${kfs.length})`, y, W);
  kfs.forEach(([name, defs], i) => {
    const def = defs[0], steps = Object.entries(def.steps || {});
    const pct = k => k.split(",").map(s => s.trim() === "from" ? 0 : s.trim() === "to" ? 100 : parseFloat(s))[0];
    steps.sort((a, b) => pct(a[0]) - pct(b[0]));
    const picks = steps.length <= 3 ? steps : [steps[0], steps.reduce((best, s) => Math.abs(pct(s[0]) - 50) < Math.abs(pct(best[0]) - 50) ? s : best), steps[steps.length - 1]];
    const x = 48 + (i % 3) * 505, yy = y + Math.floor(i / 3) * 290;
    const card = frame(`Keyframes / ${name}`, x, yy, 490, 270, R.surface, R.border, 10);
    card.appendChild(text("Name", `@keyframes ${short(name, 34)}`, 16, 14, 13, R.ink, "Semi Bold"));
    picks.forEach(([k, decl], j) => {
      const st = frame(`Pose ${k}`, 16 + j * 156, 44, 144, 120, R.bg, R.border, 6);
      const p = pose(parseDecls(decl), 40), s = 40 * p.sc;
      const box = rect("Sample", 72 - s / 2 + p.tx, 60 - s / 2 + p.ty, s, s, R.accent, null, 6);
      box.opacity = Math.max(0.05, Math.min(1, p.opacity)); if (p.rot) box.rotation = -p.rot; st.appendChild(box); card.appendChild(st);
      card.appendChild(text("Step", `${k}`, 16 + j * 156, 170, 11, R.ink, "Medium"));
      card.appendChild(text("Decl", short(decl, 70), 16 + j * 156, 186, 10, R.muted, "Regular", 144));
    });
    card.appendChild(text("Source", short(def.source, 70) + (defs.length > 1 ? `  (+${defs.length - 1} more)` : ""), 16, 246, 10, R.muted));
    mb.appendChild(card);
  });
  y += Math.ceil(kfs.length / 3) * 290 + 30;
}
const rms = M.reduced_motion_sources || [];
y = section(mb, "Reduced motion", y, W);
mb.appendChild(text("Reduced motion", rms.length ? `${rms.length} places honour reduced motion, for example:\n` + rms.slice(0, 12).join("\n")
  : (M.reduced_motion_blocks ? `${M.reduced_motion_blocks} prefers-reduced-motion blocks in the CSS.` : "No reduced-motion handling found."), 48, y, 12, R.muted, "Regular", W - 96));
y += 260;
mb.resize(W, y);

// ================= STATES =================
const statesPage = figma.createPage(); statesPage.name = "States";
const STATES = ["default", "hover", "active", "focus", "disabled", "loading", "empty", "error"];
const capStates = IMGS.filter(i => i.group === "states");
const sb = frame(`${P} — States`, 0, 0, W, 1200, R.bg); statesPage.appendChild(sb);
header(sb, `${P} design system`, "Component states",
  "The grid is drawn from this product's tokens (accent, surface, ink, border, danger), not captured from the app, so " +
  "changing a colour variable updates it. Captured screenshots of real states follow below the grid.", W);
y = section(sb, "Drawn from tokens", 184, W);
const colW = 178, rowH = 120;
STATES.forEach((s, j) => sb.appendChild(text(`Col / ${s}`, s, 200 + j * colW, y, 12, R.muted, "Semi Bold")));
const comps = ["Button", "Text field", "Card", "Toggle"];
comps.forEach((comp, i) => {
  const yy = y + 30 + i * rowH;
  sb.appendChild(text(`Row / ${comp}`, comp, 48, yy + 36, 14, R.ink, "Semi Bold"));
  STATES.forEach((s, j) => {
    const x = 200 + j * colW, cell = frame(`${comp} / ${s}`, x, yy, colW - 16, rowH - 20, null);
    const dis = s === "disabled", err = s === "error";
    if (comp === "Button") {
      const fill = s === "hover" ? mix(R.accent, R.ink, 0.12) : s === "active" ? mix(R.accent, R.bg, 0.2) : R.accent;
      const k = s === "active" ? 0.96 : 1, bw = 132 * k, bh = 40 * k;
      if (s === "focus") cell.appendChild(rect("Focus ring", 2, 22, 136, 48, null, R.accent, 11));
      const b = frame("Button", 4 + (132 - bw) / 2, 26 + (40 - bh) / 2, bw, bh, err ? R.danger : s === "empty" ? null : fill, s === "empty" ? R.border : null, 8);
      if (dis) b.opacity = 0.4;
      b.appendChild(text("Label", s === "loading" ? "Saving…" : s === "empty" ? "Add first" : err ? "Retry" : "Continue", 16, 11, 13, s === "empty" ? R.ink : R.onAccent, "Medium"));
      cell.appendChild(b);
    } else if (comp === "Text field") {
      const f = frame("Field", 4, 26, 150, 40, R.surface, err ? R.danger : s === "focus" ? R.accent : s === "hover" ? R.muted : R.border, 8);
      if (s === "focus") f.strokeWeight = 2; if (dis) f.opacity = 0.4;
      f.appendChild(text("Value", s === "empty" ? "Placeholder" : s === "loading" ? "Checking…" : "Value", 12, 11, 13, s === "empty" ? R.muted : R.ink));
      cell.appendChild(f);
      if (err) cell.appendChild(text("Error", "Explain what to fix", 4, 72, 10, R.danger));
    } else if (comp === "Card") {
      const c = frame("Card", 4, 6, 150, 84, s === "hover" ? mix(R.surface, R.ink, 0.05) : R.surface, s === "focus" ? R.accent : err ? R.danger : R.border, 10);
      if (dis) c.opacity = 0.4;
      if (s === "loading") { c.appendChild(rect("Skeleton", 12, 14, 110, 10, R.border, null, 4)); c.appendChild(rect("Skeleton", 12, 34, 80, 10, R.border, null, 4)); }
      else if (s === "empty") c.appendChild(text("Empty", "Nothing here yet", 12, 32, 12, R.muted));
      else { c.appendChild(text("Title", err ? "Couldn't load" : "Card title", 12, 12, 13, err ? R.danger : R.ink, "Semi Bold"));
             c.appendChild(text("Body", err ? "Try again" : "Supporting line", 12, 34, 11, R.muted)); }
      cell.appendChild(c);
    } else {
      const on = !["default", "empty", "disabled"].includes(s);
      const tr = frame("Track", 4, 32, 52, 30, on ? (err ? R.danger : R.accent) : R.border, s === "focus" ? R.ink : null, 15);
      if (dis) tr.opacity = 0.4;
      tr.appendChild(rect("Knob", on ? 25 : 3, 3, 24, 24, { r: 1, g: 1, b: 1, a: 1 }, null, 12)); cell.appendChild(tr);
      cell.appendChild(text("Label", s === "loading" ? "Applying…" : on ? "On" : "Off", 66, 38, 12, R.muted));
    }
    sb.appendChild(cell);
  });
});
y += 30 + comps.length * rowH + 40;
function placeImages(board, list, y0) {
  let yy = y0, col = 0, rowMax = 0;
  for (const im of list) {
    const w = 720, h = Math.round(w * im.h / im.w), x = 48 + col * 760;
    const bytes = Uint8Array.from(atob(im.b64), c => c.charCodeAt(0));
    const img = figma.createImage(bytes);
    board.appendChild(text(`Caption / ${im.title}`, im.title, x, yy, 14, R.ink, "Semi Bold"));
    board.appendChild(text("Path", im.path, x, yy + 20, 10, R.muted));
    const r = rect(`Screenshot / ${im.title}`, x, yy + 40, w, h, null, R.border, 8);
    r.fills = [{ type: "IMAGE", imageHash: img.hash, scaleMode: "FIT" }]; board.appendChild(r);
    rowMax = Math.max(rowMax, h + 70);
    if (++col === 2) { col = 0; yy += rowMax; rowMax = 0; }
  }
  return yy + rowMax;
}
if (capStates.length) { y = section(sb, `Captured states (${capStates.length})`, y, W); y = placeImages(sb, capStates, y); }
sb.resize(W, y + 60);

// ================= SCREENS =================
const screensPage = figma.createPage(); screensPage.name = "Screens";
const scr = IMGS.filter(i => i.group === "screens");
const scb = frame(`${P} — Screens`, 0, 0, W, 1200, R.bg); screensPage.appendChild(scb);
header(scb, `${P} design system`, "Key screens",
  scr.length ? "Captured from the running app. Draw over a screenshot to propose a change, and name the token or component in design/CHANGES.md."
    : "No screenshots of this product exist yet. The owning agent should capture its key screens and rebuild this file.", W);
y = scr.length ? placeImages(scb, scr, 184) : 260;
scb.resize(W, y + 60);

return { pages: figma.root.children.map(p => p.name), colours: colorTokens.length, modes: Object.keys(modeIds).length,
  dimensions: dimTokens.length, type: typeTokens.length, motion: mtoks.length, keyframes: kfs.length,
  screens: scr.length, capturedStates: capStates.length, baseDark };
"""

with tempfile.TemporaryDirectory() as tmp:
    tmp_path = Path(tmp)
    imgs = load_images(tmp_path)
    js = (JS.replace("__TOKENS__", json.dumps(tokens)).replace("__MOTION__", json.dumps(motion))
          .replace("__CFG__", json.dumps(cfg)).replace("__IMGS__", json.dumps(imgs)))
    init = tmp_path / "init.html"
    init.write_text("<div>init</div>", encoding="utf-8")
    if fig_path.exists():
        fig_path.unlink()
    subprocess.run(["openpencil", "import", "--no-icon-names", str(init), "-o", str(fig_path), "--pageName", "Tokens"],
                   check=True, capture_output=True)
    res = subprocess.run(["openpencil", "eval", str(fig_path), "-w", "--stdin"], input=js, text=True,
                         capture_output=True)
    print(res.stdout[-1500:])
    if res.returncode:
        print(res.stderr[-3000:], file=sys.stderr)
        sys.exit(res.returncode)
