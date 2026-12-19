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
  .status { display: flex; flex-wrap: wrap; gap: 10px 22px; align-items: center; padding: 14px 22px; margin-bottom: 16px; }
  .status .who { font-size: 20px; font-weight: 800; }
  .status .k { color: var(--muted); font-size: 11px; letter-spacing: 1.1px; text-transform: uppercase; font-weight: 800; display: block; }
  .status .v { font-weight: 800; font-size: 15px; }
  .status .grow { flex: 1; }
  .sec-hi { color: #6ee7b7; } .sec-lo { color: #fbbf24; } .sec-null { color: #f87171; }
  .btn { font-family: var(--font); font-weight: 800; font-size: 13px; border-radius: 10px; padding: 8px 13px; cursor: pointer;
         border: 1px solid var(--edge); background: rgba(124,140,255,.14); color: var(--text); transition: all .15s; white-space: nowrap; }
  .btn:hover:not(:disabled) { border-color: var(--accent); background: rgba(124,140,255,.28); }
  .btn:disabled { opacity: .35; cursor: not-allowed; }
  .btn.go { background: rgba(110,231,183,.16); border-color: rgba(110,231,183,.5); }
  .btn.go:hover:not(:disabled) { background: rgba(110,231,183,.3); border-color: var(--good); }
  .btn.sell { background: rgba(251,191,36,.14); border-color: rgba(251,191,36,.45); }
  .btn.sell:hover:not(:disabled) { background: rgba(251,191,36,.28); border-color: var(--warn); }
  .btn.bad { background: rgba(248,113,113,.12); border-color: rgba(248,113,113,.45); }
  .btn.small { padding: 5px 9px; font-size: 12px; border-radius: 8px; }
  .qty { width: 74px; font-family: var(--font); font-size: 13px; padding: 6px 8px; border-radius: 8px; border: 1px solid var(--edge);
         background: rgba(5,6,15,.7); color: var(--text); text-align: right; }
  #toast { position: fixed; left: 50%; bottom: 84px; transform: translateX(-50%) translateY(20px); z-index: 40; opacity: 0;
           max-width: min(640px, 92vw); padding: 13px 18px; border-radius: 14px; font-size: 14px; line-height: 1.5; pointer-events: none;
           background: rgba(12,16,32,.96); border: 1px solid var(--edge); box-shadow: 0 14px 50px rgba(0,0,0,.6); transition: all .25s; }
  #toast.on { opacity: 1; transform: translateX(-50%) translateY(0); }
  #toast.ok { border-color: rgba(110,231,183,.6); } #toast.no { border-color: rgba(248,113,113,.6); }
  .note { padding: 12px 16px; margin-bottom: 14px; font-size: 14px; line-height: 1.55; border-left: 3px solid var(--accent); }
  .lock { border-left-color: var(--warn); }
  .grid2 { display: grid; grid-template-columns: 1fr 1fr; gap: 18px; }
  .grid3 { display: grid; grid-template-columns: repeat(3, 1fr); gap: 18px; }
  @media (max-width: 980px) { .grid2, .grid3 { grid-template-columns: 1fr; } }
  .bar-out { height: 8px; border-radius: 99px; background: rgba(255,255,255,.08); overflow: hidden; }
  .bar-in { height: 100%; border-radius: 99px; }
  .row { display: flex; gap: 8px; align-items: center; flex-wrap: wrap; }
  .empty { color: var(--muted); font-size: 14px; padding: 6px 0; }
  .shipdot { width: 12px; height: 12px; border-radius: 4px; display: inline-block; margin-right: 8px; vertical-align: -1px; }
  .busy { opacity: .6; pointer-events: none; }`;
  const style = document.createElement("style");
  style.textContent = css;
  document.head.appendChild(style);
  const t = document.createElement("div");
  t.id = "toast";
  document.body.appendChild(t);
})();

let _toastTimer = null;
function toast(text, ok) {
  const t = $("toast");
  t.innerHTML = md(text);
  t.className = `on ${ok ? "ok" : "no"}`;
  clearTimeout(_toastTimer);
  _toastTimer = setTimeout(() => { t.className = ""; }, Math.min(9000, 3500 + text.length * 30));
}

function secClass(sec) {
  return sec == null ? "" : sec >= 0.5 ? "sec-hi" : sec > 0 ? "sec-lo" : "sec-null";
}

// The strip across the top of every playable page: who, where, credits, ship, hold.
function statusBar(d) {
  const ship = d.ship;
  const hull = ship ? Math.round(ship.integrity * 100) : 0;
  return `<div class="panel status">
    <div><span class="who">${esc(d.name)}</span> <span class="muted">· LV ${d.level}</span></div>
    <div><span class="k">Where</span><span class="v">${d.docked ? `🛰️ ${esc(d.station)}` : "🌌 In space"}</span>
      <span class="muted"> · ${esc(d.system)} <span class="${secClass(d.sec)}">${esc(d.sec_label || "")}</span></span></div>
    <div class="grow"></div>
    <div><span class="k">Credits</span><span class="v">💰 ${fmt(d.gold)}</span></div>
    <div><span class="k">LP / SP / PP</span><span class="v">${fmt(d.lp)} · ${fmt(d.sp)} · ${fmt(d.pp)}</span></div>
    ${ship ? `<div><span class="k">Ship</span><span class="v"><span class="shipdot" style="background:${rgb(ship.color)}"></span>${esc(ship.name)}</span>
      <span class="${hull < 40 ? "bad" : hull < 100 ? "warn" : "muted"}"> · hull ${hull}%</span></div>
    <div><span class="k">Hold</span><span class="v">${fmt(d.cargo_used, 1)} / ${fmt(d.cargo_cap)} m³</span></div>` : ""}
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
