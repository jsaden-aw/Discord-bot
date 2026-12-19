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
  :root { --panel: rgba(13,17,36,.8); --edge: rgba(140,155,230,.24); --text: #eef2ff; --muted: #97a1c2; --accent: #8b9bff;
          --good: #6ee7b7; --warn: #fbbf24; --bad: #f87171;
          --font-ui: "Inter", "Segoe UI", system-ui, -apple-system, sans-serif; --font-display: "Exo 2", "Bahnschrift", var(--font-ui);
          --font: var(--font-ui); }
  * { box-sizing: border-box; }
  html, body { margin: 0; min-height: 100%; background: #05060f; color: var(--text); font-family: var(--font-ui);
               -webkit-font-smoothing: antialiased; -webkit-tap-highlight-color: transparent; }
  ::selection { background: rgba(139,155,255,.4); }
  ::-webkit-scrollbar { width: 10px; height: 10px; } ::-webkit-scrollbar-track { background: transparent; }
  ::-webkit-scrollbar-thumb { background: rgba(140,155,230,.25); border-radius: 99px; border: 2px solid transparent; background-clip: padding-box; }
  a { color: #a5b4ff; } a:hover { color: #c7d2ff; }
  h1, h2, h3 { font-family: var(--font-display); letter-spacing: .3px; }
  #bg { position: fixed; inset: 0; z-index: -1; }
  main { max-width: 1320px; margin: 0 auto; padding: 80px 20px 90px; }
  .panel { position: relative; background: linear-gradient(180deg, rgba(22,28,58,.74), rgba(9,12,27,.86));
           border: 1px solid var(--edge); border-radius: 18px; backdrop-filter: blur(10px) saturate(1.2);
           -webkit-backdrop-filter: blur(10px) saturate(1.2);
           box-shadow: 0 14px 44px rgba(0,0,0,.42), inset 0 1px 0 rgba(255,255,255,.06); }
  .panel::before { content: ""; position: absolute; inset: 0 18% auto 18%; height: 1px; pointer-events: none;
                   background: linear-gradient(90deg, transparent, rgba(165,180,255,.55), transparent); }
  body:not(.settled) .panel { animation: rise .5s cubic-bezier(.2,.8,.2,1) both; }
  body:not(.settled) main > *:nth-child(2) { animation-delay: .05s; } body:not(.settled) main > *:nth-child(3) { animation-delay: .1s; }
  body:not(.settled) main > *:nth-child(n+4) { animation-delay: .15s; }
  @keyframes rise { from { opacity: 0; transform: translateY(10px); } }
  .head { display: flex; flex-wrap: wrap; gap: 18px; align-items: center; justify-content: space-between; padding: 24px 28px; overflow: hidden; }
  .head h1 { margin: 0; font-size: 36px; font-weight: 800; letter-spacing: .5px;
             background: linear-gradient(92deg, #ffffff 0%, #c7d2ff 45%, #a5b4ff 100%); -webkit-background-clip: text; background-clip: text; color: transparent; }
  .head p { margin: 6px 0 0; color: var(--muted); font-size: 14px; max-width: 720px; line-height: 1.55; }
  .chip { padding: 5px 14px; border-radius: 999px; font-size: 14px; font-weight: 700; border: 1px solid; white-space: nowrap;
          color: #c4f1ff; border-color: rgba(120,220,255,.6); background: rgba(120,220,255,.1); box-shadow: 0 0 18px rgba(120,220,255,.12); }
  .bar { display: flex; flex-wrap: wrap; gap: 8px; margin: 16px 0 6px; align-items: center; }
  .pill { font-family: var(--font-ui); font-weight: 700; font-size: 13px; border-radius: 99px; padding: 7px 14px; cursor: pointer;
          border: 1px solid var(--edge); background: rgba(14,18,38,.7); color: var(--muted); transition: all .2s; }
  .pill:hover { color: var(--text); border-color: var(--accent); }
  .pill.on { background: linear-gradient(180deg, #dbe2ff, #98a6ff); color: #0b0e1d; border-color: transparent; box-shadow: 0 4px 16px rgba(130,145,255,.4); }
  input, select, textarea { font-family: var(--font-ui); }
  input.search, select.pick { font-size: 14px; padding: 9px 15px; border-radius: 99px; border: 1px solid var(--edge);
          background: rgba(10,13,28,.8); color: var(--text); outline: none; transition: border-color .2s, box-shadow .2s; }
  input.search:focus, select.pick:focus { border-color: var(--accent); box-shadow: 0 0 0 3px rgba(139,155,255,.2); }
  :focus-visible { outline: 2px solid rgba(165,180,255,.8); outline-offset: 2px; }
  .sect { padding: 18px 20px; margin-top: 18px; }
  .sect h2 { margin: 0 0 12px; font-size: 19px; display: flex; gap: 10px; align-items: baseline; flex-wrap: wrap; }
  .sect h2 span { color: var(--muted); font-size: 13px; font-weight: 600; font-family: var(--font-ui); }
  table { width: 100%; border-collapse: collapse; font-size: 14px; }
  th, td { padding: 9px 10px; text-align: left; border-bottom: 1px solid rgba(255,255,255,.06); font-variant-numeric: tabular-nums; }
  th { color: var(--muted); font-size: 11px; letter-spacing: 1.2px; text-transform: uppercase; font-weight: 800; }
  tbody tr { transition: background .15s; } tbody tr:hover td { background: rgba(139,155,255,.05); }
  tr.hot td { background: rgba(124,140,255,.07); }
  .num { text-align: right; }
  .good { color: var(--good); font-weight: 800; } .bad { color: var(--bad); font-weight: 800; } .warn { color: var(--warn); font-weight: 800; }
  .muted { color: var(--muted); }
  .dot { display: inline-block; width: 10px; height: 10px; border-radius: 50%; margin-right: 8px; vertical-align: -1px; box-shadow: 0 0 8px currentColor; }
  .scroll { overflow-x: auto; }
  .err { text-align: center; color: var(--muted); padding: 120px 20px; font-size: 18px; line-height: 1.6; }
  .tag { display: inline-block; font-size: 12px; font-weight: 700; padding: 3px 9px; border-radius: 99px; margin: 2px 4px 2px 0;
         background: rgba(255,255,255,.05); border: 1px solid rgba(255,255,255,.09); }
  @media (max-width: 760px) { main { padding: 14px 10px calc(110px + env(safe-area-inset-bottom)); } .head { padding: 18px 18px; }
    .head h1 { font-size: 27px; } th, td { padding: 7px 6px; } }
  @media (prefers-reduced-motion: reduce) { *, *::before { animation: none !important; transition: none !important; } }`;
  const fonts = document.createElement("link");  // display + UI fonts (falls back to system fonts offline)
  fonts.rel = "stylesheet";
  fonts.href = "https://fonts.googleapis.com/css2?family=Exo+2:wght@600;700;800&family=Inter:wght@400;500;600;700;800&display=swap";
  document.head.appendChild(fonts);
  const style = document.createElement("style");
  style.textContent = css;
  document.head.appendChild(style);
  setTimeout(() => document.body.classList.add("settled"), 1200);  // panels rise in once, not on every redraw

  // drifting starfield over slow nebula clouds, with the odd shooting star
  const bg = document.createElement("canvas");
  bg.id = "bg";
  document.body.prepend(bg);
  const bx = bg.getContext("2d");
  const still = matchMedia("(prefers-reduced-motion: reduce)").matches;
  let stars = [], clouds = [], shot = null, last = 0;
  function size() {
    const d = Math.min(devicePixelRatio || 1, 2); bg.width = innerWidth * d; bg.height = innerHeight * d; bx.setTransform(d, 0, 0, d, 0, 0);
    stars = Array.from({ length: Math.round(innerWidth * innerHeight / 1500) }, () => {
      const z = Math.random();  // depth: near stars are bigger, brighter and drift faster
      return { x: Math.random() * innerWidth, y: Math.random() * innerHeight, r: .5 + z * z * 1.6, a: .25 + z * .75,
               v: .02 + z * .16, p: Math.random() * 6.28, hue: Math.random() < .15 ? (Math.random() < .5 ? 210 : 30) : 230 };
    });
    const glow = window.PAGE_GLOW || [124, 140, 255];
    clouds = [[glow, .78, .14, .62, .16], [[168, 85, 247], .12, .78, .5, .09], [[56, 189, 248], .5, .55, .42, .06], [glow, .25, .25, .35, .07]]
      .map(([c, x, y, r, a], i) => ({ c, x, y, r, a, ph: i * 1.7 }));
  }
  function sky(t) {
    const W = innerWidth, H = innerHeight, g = bx.createLinearGradient(0, 0, W, H);
    g.addColorStop(0, "#060816"); g.addColorStop(.6, "#0a0e22"); g.addColorStop(1, "#0d1029"); bx.fillStyle = g; bx.fillRect(0, 0, W, H);
    for (const k of clouds) {
      const x = W * (k.x + .02 * Math.sin(t / 21000 + k.ph)), y = H * (k.y + .02 * Math.cos(t / 26000 + k.ph)), r = Math.max(W, H) * k.r;
      const rg = bx.createRadialGradient(x, y, 0, x, y, r);
      rg.addColorStop(0, rgb(k.c, k.a)); rg.addColorStop(.5, rgb(k.c, k.a * .35)); rg.addColorStop(1, rgb(k.c, 0));
      bx.fillStyle = rg; bx.fillRect(0, 0, W, H);
    }
    const dt = still ? 0 : Math.min(50, t - last || 16) / 16; last = t;
    for (const s of stars) {
      s.x -= s.v * dt; if (s.x < 0) s.x += W;
      const a = s.a * (.65 + .35 * Math.sin(t / 900 + s.p));
      bx.fillStyle = `hsla(${s.hue},80%,${s.hue === 230 ? 92 : 85}%,${a})`;
      if (s.r > 1.4) { bx.beginPath(); bx.arc(s.x, s.y, s.r, 0, 6.283); bx.fill(); } else bx.fillRect(s.x, s.y, s.r, s.r);
    }
    if (!still) {
      if (!shot && Math.random() < .0025) shot = { x: Math.random() * W * .8 + W * .2, y: Math.random() * H * .4, life: 0 };
      if (shot) {
        shot.life += dt; const k = shot.life / 45, x = shot.x - k * 360, y = shot.y + k * 150;
        const tg = bx.createLinearGradient(x, y, x + 90, y - 38);
        tg.addColorStop(0, `rgba(255,255,255,${.9 * (1 - k)})`); tg.addColorStop(1, "rgba(255,255,255,0)");
        bx.strokeStyle = tg; bx.lineWidth = 1.6; bx.beginPath(); bx.moveTo(x, y); bx.lineTo(x + 90, y - 38); bx.stroke();
        if (k >= 1) shot = null;
      }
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
