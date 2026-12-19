// Shared bits for the playable pages (Station, Market, Fitting): the pilot status bar, sending actions and the
// toast that shows what happened. Needs page.js first.
"use strict";

// Discord-style **bold** in game messages, safely.
// Discord timestamps (<t:1700000000:R>) read as "in 23s" / "2m ago".
function ago(ts) {
  const d = Math.round(ts - Date.now() / 1000), a = Math.abs(d);
  const t = a < 60 ? `${a}s` : a < 3600 ? `${Math.floor(a / 60)}m ${String(a % 60).padStart(2, "0")}s` : a < 172800 ? `${Math.floor(a / 3600)}h ${Math.floor(a % 3600 / 60)}m` : `${Math.floor(a / 86400)} days`;
  return d >= 0 ? `in ${t}` : `${t} ago`;
}
const md = t => esc(t).replace(/(^|\n)(-#|&gt;) /g, "$1").replace(/\*\*(.+?)\*\*/g, "<b>$1</b>").replace(/&lt;t:(\d+):[A-Za-z]&gt;/g, (m, ts) => ago(+ts))
  .replace(/\n/g, "<br>");
const cr = n => `${fmt(Math.round(n))} Cr`;
const price = p => p == null ? "—" : p >= 100 ? fmt(Math.round(p)) : fmt(p, 2);

(function () {
  const css = `
  .status { display: flex; flex-wrap: wrap; gap: 12px 22px; align-items: center; padding: 14px 20px; margin-bottom: 16px; }
  .status .me { display: flex; gap: 12px; align-items: center; }
  .status .ava { position: relative; width: 46px; height: 46px; border-radius: 50%; display: grid; place-items: center; font-size: 22px;
                 background: radial-gradient(circle at 35% 30%, rgba(165,180,255,.35), rgba(30,36,80,.9));
                 box-shadow: 0 0 0 2px rgba(165,180,255,.55), 0 0 22px rgba(139,155,255,.35); }
  .status .ava .lv { position: absolute; right: -6px; bottom: -4px; min-width: 22px; height: 20px; padding: 0 5px; border-radius: 99px;
                     font-size: 11px; font-weight: 800; display: grid; place-items: center; color: #0b0e1d;
                     background: linear-gradient(180deg, #fde68a, #f59e0b); box-shadow: 0 2px 8px rgba(0,0,0,.4); }
  .status .who { font-family: var(--font-display); font-size: 20px; font-weight: 800; line-height: 1.1; }
  .status .sm { font-size: 12px; }
  .status .k { color: var(--muted); font-size: 10.5px; letter-spacing: 1.2px; text-transform: uppercase; font-weight: 800; display: block; margin-bottom: 2px; }
  .status .v { font-weight: 800; font-size: 15px; font-variant-numeric: tabular-nums; }
  .status .v.gold { background: linear-gradient(90deg, #fde68a, #fbbf24); -webkit-background-clip: text; background-clip: text; color: transparent; }
  .status .v.gold::before { content: "◎ "; color: #fbbf24; -webkit-text-fill-color: #fbbf24; }
  .status .loc .secpill { display: inline-flex; align-items: center; gap: 6px; margin-left: 8px; font-size: 12px; font-weight: 700; color: var(--muted);
                          padding: 2px 9px; border-radius: 99px; background: rgba(255,255,255,.05); border: 1px solid rgba(255,255,255,.08); }
  .status .secpill i { width: 7px; height: 7px; border-radius: 50%; background: var(--s); box-shadow: 0 0 8px var(--s); }
  .status .tile { padding: 7px 12px; border-radius: 12px; background: rgba(255,255,255,.035); border: 1px solid rgba(255,255,255,.06); min-width: 92px; }
  .status .tile.wide { min-width: 170px; }
  .status .grow { flex: 1; }
  .meter { height: 4px; border-radius: 99px; background: rgba(255,255,255,.08); overflow: hidden; margin-top: 5px; }
  .meter i { display: block; height: 100%; border-radius: 99px; box-shadow: 0 0 8px currentColor; }
  @media (max-width: 760px) { .status { padding: 12px 14px; gap: 10px; } .status .grow { display: none; } .status .loc { width: 100%; }
    .status .tile { flex: 1 1 40%; } .status .loc .secpill { margin: 4px 0 0; } }
  .sec-hi { color: #6ee7b7; } .sec-lo { color: #fbbf24; } .sec-null { color: #f87171; }
  .btn { font-family: var(--font-ui); font-weight: 700; font-size: 13px; border-radius: 11px; padding: 8px 14px; cursor: pointer;
         border: 1px solid rgba(140,155,255,.38); color: var(--text); white-space: nowrap; text-decoration: none; display: inline-block;
         background: linear-gradient(180deg, rgba(139,155,255,.24), rgba(139,155,255,.1));
         box-shadow: inset 0 1px 0 rgba(255,255,255,.08), 0 2px 10px rgba(0,0,0,.25); transition: transform .12s, box-shadow .15s, border-color .15s, background .15s; }
  .btn:hover:not(:disabled) { border-color: var(--accent); background: linear-gradient(180deg, rgba(139,155,255,.38), rgba(139,155,255,.16));
         box-shadow: inset 0 1px 0 rgba(255,255,255,.1), 0 4px 18px rgba(139,155,255,.28); transform: translateY(-1px); }
  .btn:active:not(:disabled) { transform: translateY(1px) scale(.98); }
  .btn:disabled { opacity: .35; cursor: not-allowed; filter: saturate(.4); }
  .btn.go { border-color: rgba(110,231,183,.55); background: linear-gradient(180deg, rgba(110,231,183,.3), rgba(52,211,153,.12)); }
  .btn.go:hover:not(:disabled) { border-color: var(--good); background: linear-gradient(180deg, rgba(110,231,183,.45), rgba(52,211,153,.18));
         box-shadow: inset 0 1px 0 rgba(255,255,255,.1), 0 4px 18px rgba(110,231,183,.3); }
  .btn.sell { border-color: rgba(251,191,36,.5); background: linear-gradient(180deg, rgba(251,191,36,.26), rgba(251,191,36,.1)); }
  .btn.sell:hover:not(:disabled) { border-color: var(--warn); box-shadow: 0 4px 18px rgba(251,191,36,.28); }
  .btn.bad { border-color: rgba(248,113,113,.55); background: linear-gradient(180deg, rgba(248,113,113,.28), rgba(239,68,68,.1)); }
  .btn.bad:hover:not(:disabled) { border-color: var(--bad); box-shadow: 0 4px 18px rgba(248,113,113,.3); }
  .btn.small { padding: 5px 10px; font-size: 12px; border-radius: 9px; }
  .qty { width: 74px; font-family: var(--font); font-size: 13px; padding: 6px 8px; border-radius: 8px; border: 1px solid var(--edge);
         background: rgba(5,6,15,.7); color: var(--text); text-align: right; }
  #toast { position: fixed; left: 50%; top: 74px; transform: translateX(-50%) translateY(-14px); z-index: 60; opacity: 0;
           max-width: min(640px, 92vw); padding: 13px 18px 13px 16px; border-radius: 14px; font-size: 14px; line-height: 1.5; pointer-events: none;
           background: linear-gradient(180deg, rgba(26,32,64,.97), rgba(12,15,32,.97)); border: 1px solid var(--edge); border-left-width: 4px;
           box-shadow: 0 18px 60px rgba(0,0,0,.65); transition: opacity .25s, transform .3s cubic-bezier(.2,.9,.3,1.2); }
  #toast.on { opacity: 1; transform: translateX(-50%) translateY(0); }
  #toast.ok { border-color: rgba(110,231,183,.45); border-left-color: var(--good); } #toast.no { border-color: rgba(248,113,113,.45); border-left-color: var(--bad); }
  @media (max-width: 760px) { #toast { top: 12px; } }
  .note { padding: 13px 18px; margin-bottom: 14px; font-size: 14px; line-height: 1.6; border-left: 3px solid var(--accent); }
  .lock { border-left-color: var(--warn); }
  .grid2 { display: grid; grid-template-columns: 1fr 1fr; gap: 18px; }
  .grid3 { display: grid; grid-template-columns: repeat(3, 1fr); gap: 18px; }
  @media (max-width: 980px) { .grid2, .grid3 { grid-template-columns: 1fr; } }
  .bar-out { height: 8px; border-radius: 99px; background: rgba(255,255,255,.08); overflow: hidden; box-shadow: inset 0 1px 2px rgba(0,0,0,.4); }
  .bar-in { height: 100%; border-radius: 99px; box-shadow: 0 0 10px currentColor; transition: width .5s cubic-bezier(.2,.8,.2,1); }
  .row { display: flex; gap: 8px; align-items: center; flex-wrap: wrap; }
  .empty { color: var(--muted); font-size: 14px; padding: 6px 0; }
  .shipdot { width: 12px; height: 12px; border-radius: 4px; display: inline-block; margin-right: 8px; vertical-align: -1px; }
  .busy main { opacity: .7; pointer-events: none; transition: opacity .2s; }
  .busy::after { content: ""; position: fixed; top: 0; left: 0; height: 2px; width: 40%; z-index: 70;
                 background: linear-gradient(90deg, transparent, #a5b4ff, #f0abfc, transparent); animation: load 1s linear infinite; }
  @keyframes load { from { left: -40%; } to { left: 100%; } }`;
  const style = document.createElement("style");
  style.textContent = css;
  document.head.appendChild(style);
  const t = document.createElement("div");
  t.id = "toast";
  document.body.appendChild(t);
})();

let _toastTimer = null;
function toast(text, ok) {
  if (window.nebSfx) nebSfx(ok ? "ok" : "no");
  const t = $("toast");
  t.innerHTML = md(text);
  t.className = `on ${ok ? "ok" : "no"}`;
  clearTimeout(_toastTimer);
  _toastTimer = setTimeout(() => { t.className = ""; }, Math.min(9000, 3500 + text.length * 30));
}

function secClass(sec) {
  return sec == null ? "" : sec >= 0.5 ? "sec-hi" : sec > 0 ? "sec-lo" : "sec-null";
}

// The HUD across the top of every playable page: who, where, wallet, ship and hold.
function statusBar(d) {
  const ship = d.ship;
  const hull = ship ? Math.round(ship.integrity * 100) : 0;
  const hold = d.cargo_cap ? Math.min(100, 100 * d.cargo_used / d.cargo_cap) : 0;
  const secCol = d.sec == null ? "#97a1c2" : d.sec >= 0.5 ? "#6ee7b7" : d.sec > 0 ? "#fbbf24" : "#f87171";
  const meter = (pct, col) => `<div class="meter"><i style="width:${pct}%;background:${col}"></i></div>`;
  return `<div class="panel status">
    <div class="me"><div class="ava">${d.cls_emoji || "🧑"}<span class="lv">${d.level}</span></div>
      <div><div class="who">${esc(d.name)}</div><div class="muted sm">${esc(d.cls || "")} · level ${d.level}</div></div></div>
    <div class="loc"><span class="k">Where</span><span class="v">${d.docked ? `🛰️ ${esc(d.station)}` : "🌌 In space"}</span>
      <span class="secpill" style="--s:${secCol}"><i></i>${esc(d.system)} · ${esc(d.sec_label || "")}</span></div>
    <div class="grow"></div>
    <div class="tile"><span class="k">Credits</span><span class="v gold">${fmt(d.gold)}</span></div>
    <div class="tile"><span class="k">LP · SP · PP</span><span class="v">${fmt(d.lp)} · ${fmt(d.sp)} · ${fmt(d.pp)}</span></div>
    ${ship ? `<div class="tile wide"><span class="k">Ship</span><span class="v"><span class="shipdot" style="background:${rgb(ship.color)}"></span>${esc(ship.name)}
        <span class="${hull < 40 ? "bad" : hull < 100 ? "warn" : "muted"} sm">${hull}%</span></span>${meter(hull, hull < 40 ? "#f87171" : hull < 100 ? "#fbbf24" : "#6ee7b7")}</div>
    <div class="tile"><span class="k">Hold</span><span class="v">${fmt(d.cargo_used, 1)} <span class="muted sm">/ ${fmt(d.cargo_cap)} m³</span></span>${meter(hold, "#7dd3fc")}</div>` : ""}
  </div>
  ${d.locked ? `<div class="panel note lock">${md(d.locked)}</div>` : ""}
  ${d.notes ? `<div class="panel note">${md(d.notes)}</div>` : ""}`;
}

// Send one action; show the result; then redraw the page with fresh data.
async function act(body, after) {
  document.body.classList.add("busy");
  try {
    const r = await fetch("/api/act", { method: "POST", credentials: "same-origin",
      headers: { "Content-Type": "application/json", "X-Nebulizer": "1" }, body: JSON.stringify(body) });
    const j = await r.json();
    if (r.status === 401) { toast("Your login expired. Open a fresh link from Discord (🌐 Browser).", false); return; }
    if (!(j.ok && j.message === "")) toast(j.message || (j.ok ? "Done." : "That didn't work."), j.ok);  // "" = nothing to say
  } catch (e) {
    toast("Couldn't reach the bot. Try again in a moment.", false);
  } finally {
    document.body.classList.remove("busy");
    if (after) await after();
  }
}
