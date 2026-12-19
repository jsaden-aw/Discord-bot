// Shared look and helpers for the newer Nebulizer pages (trade, crafting, structures, leaders):
// the starfield, the panel styles, small helpers and loading JSON with the login check.
"use strict";
const $ = id => document.getElementById(id);
const rgb = (c, a = 1) => `rgba(${c[0]},${c[1]},${c[2]},${a})`;
const esc = t => String(t ?? "").replace(/[&<>"]/g, ch => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" })[ch]);
const fmt = (n, d = 0) => typeof n !== "number" ? n : n.toLocaleString(undefined, { maximumFractionDigits: d, minimumFractionDigits: 0 });
const until = ts => {
  if (!ts) return "";
  const m = Math.round((ts * 1000 - Date.now()) / 60000);
  if (m <= 0) return "now";
  if (m < 60) return `${m} min`;
  const h = Math.floor(m / 60);
  return h < 48 ? `${h} h ${m % 60} min` : `${Math.floor(h / 24)} days`;
};

(function () {
  const css = `
  :root { --panel: rgba(12,16,32,.82); --edge: rgba(110,125,190,.35); --text: #eef2ff; --muted: #96a0bf; --accent: #7c8cff;
          --good: #6ee7b7; --warn: #fbbf24; --bad: #f87171; --font: "Bahnschrift", "Segoe UI", system-ui, sans-serif; }
  * { box-sizing: border-box; }
  html, body { margin: 0; min-height: 100%; background: #05060f; color: var(--text); font-family: var(--font); }
  #bg { position: fixed; inset: 0; z-index: -1; }
  main { max-width: 1320px; margin: 0 auto; padding: 84px 20px 90px; }
  .panel { background: var(--panel); border: 1px solid var(--edge); border-radius: 16px; backdrop-filter: blur(6px);
           box-shadow: 0 10px 40px rgba(0,0,0,.4); }
  .head { display: flex; flex-wrap: wrap; gap: 18px; align-items: center; justify-content: space-between; padding: 22px 26px; }
  .head h1 { margin: 0; font-size: 34px; letter-spacing: .5px; }
  .head p { margin: 4px 0 0; color: var(--muted); font-size: 14px; max-width: 720px; line-height: 1.5; }
  .chip { padding: 5px 14px; border-radius: 999px; font-size: 15px; font-weight: 700; border: 1px solid; white-space: nowrap;
          color: #c4f1ff; border-color: #78dcff; background: rgba(120,220,255,.1); }
  .bar { display: flex; flex-wrap: wrap; gap: 8px; margin: 16px 0 6px; align-items: center; }
  .pill { font-family: var(--font); font-weight: 700; font-size: 13px; border-radius: 99px; padding: 7px 14px; cursor: pointer;
          border: 1px solid var(--edge); background: rgba(12,16,32,.7); color: var(--muted); transition: all .2s; }
  .pill:hover { color: var(--text); border-color: var(--accent); }
  .pill.on { background: var(--accent); color: #0a0c18; border-color: var(--accent); }
  input.search, select.pick { font-family: var(--font); font-size: 14px; padding: 8px 14px; border-radius: 99px; border: 1px solid var(--edge);
          background: rgba(12,16,32,.8); color: var(--text); outline: none; }
  input.search:focus, select.pick:focus { border-color: var(--accent); }
  .sect { padding: 16px 18px; margin-top: 18px; }
  .sect h2 { margin: 0 0 12px; font-size: 18px; display: flex; gap: 10px; align-items: baseline; flex-wrap: wrap; }
  .sect h2 span { color: var(--muted); font-size: 13px; font-weight: 600; }
  table { width: 100%; border-collapse: collapse; font-size: 14px; }
  th, td { padding: 8px 10px; text-align: left; border-bottom: 1px solid rgba(255,255,255,.06); font-variant-numeric: tabular-nums; }
  th { color: var(--muted); font-size: 11px; letter-spacing: 1.2px; text-transform: uppercase; font-weight: 800; }
  tr.hot td { background: rgba(124,140,255,.06); }
  .num { text-align: right; }
  .good { color: var(--good); font-weight: 800; } .bad { color: var(--bad); font-weight: 800; } .warn { color: var(--warn); font-weight: 800; }
  .muted { color: var(--muted); }
  .dot { display: inline-block; width: 10px; height: 10px; border-radius: 50%; margin-right: 8px; vertical-align: -1px; }
  .scroll { overflow-x: auto; }
  .err { text-align: center; color: var(--muted); padding: 120px 20px; font-size: 18px; line-height: 1.6; }
  .tag { display: inline-block; font-size: 12px; font-weight: 700; padding: 3px 9px; border-radius: 99px; margin: 2px 4px 2px 0;
         background: rgba(255,255,255,.05); border: 1px solid rgba(255,255,255,.08); }
  @media (max-width: 700px) { main { padding: 24px 10px 140px; } .head h1 { font-size: 26px; } th, td { padding: 7px 6px; } }`;
  const style = document.createElement("style");
  style.textContent = css;
  document.head.appendChild(style);

  // drifting starfield
  const bg = document.createElement("canvas");
  bg.id = "bg";
  document.body.prepend(bg);
  const bx = bg.getContext("2d");
  let stars = [];
  function size() {
    const d = devicePixelRatio || 1; bg.width = innerWidth * d; bg.height = innerHeight * d; bx.setTransform(d, 0, 0, d, 0, 0);
    stars = Array.from({ length: Math.round(innerWidth * innerHeight / 1600) }, () => ({ x: Math.random() * innerWidth,
      y: Math.random() * innerHeight, r: Math.random() < .9 ? .7 : 1.5, a: .2 + Math.random() * .8, v: .03 + Math.random() * .12, p: Math.random() * 6.28 }));
  }
  function sky(t) {
    const W = innerWidth, H = innerHeight, g = bx.createLinearGradient(0, 0, W, H);
    g.addColorStop(0, "#070917"); g.addColorStop(1, "#0d1226"); bx.fillStyle = g; bx.fillRect(0, 0, W, H);
    const glow = window.PAGE_GLOW || [124, 140, 255];
    const rg = bx.createRadialGradient(W * .8, H * .15, 0, W * .8, H * .15, W * .6);
    rg.addColorStop(0, rgb(glow, .13)); rg.addColorStop(1, rgb(glow, 0)); bx.fillStyle = rg; bx.fillRect(0, 0, W, H);
    for (const s of stars) {
      s.x -= s.v; if (s.x < 0) s.x += W;
      bx.fillStyle = `rgba(220,225,255,${s.a * (.6 + .4 * Math.sin(t / 900 + s.p))})`; bx.fillRect(s.x, s.y, s.r, s.r);
    }
    requestAnimationFrame(sky);
  }
  size(); addEventListener("resize", size); requestAnimationFrame(sky);
})();

// Load a page's JSON, or show why it can't (login expired, no character, bot unreachable).
async function loadJSON(url, from) {
  try {
    const r = await fetch(url, { credentials: "same-origin" });
    const j = await r.json();
    if (r.status === 200) return j;
    $("main").innerHTML = `<div class="err">${j.error === "login"
      ? `Your login expired. Open a fresh link from Discord (${from}).`
      : `No character yet. <a href="/create">✨ Make one</a> (or press 🎮 Play in Discord).`}</div>`;
  } catch (e) {
    $("main").innerHTML = `<div class="err">Couldn't reach the bot. Try again in a moment.</div>`;
  }
  return null;
}
