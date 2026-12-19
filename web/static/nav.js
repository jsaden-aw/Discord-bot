// The navigation shared by every Nebulizer page: a labelled top bar on wide screens (the main pages, then "More"),
// a five-button bar at the bottom on phones with a full menu sheet. Also adds the app manifest and icons, so the
// site can be added to a phone's home screen like an app.
(function () {
  "use strict";
  const MAIN = [  // [href, icon, label]
    ["/station", "🛰️", "Station"],
    ["/fight", "⚔️", "Fight"],
    ["/quests", "📖", "Quests"],
    ["/explore", "🔭", "Explore"],
    ["/market", "📈", "Market"],
    ["/fitting", "🔧", "Fitting"],
    ["/industry", "⚒️", "Industry"],
    ["/pilot", "🧑", "Pilot"],
  ];
  const MORE = [  // [group, [[href, icon, label, blurb]]]
    ["Grow", [["/", "🧠", "Skills", "Skill board · SP"], ["/licenses", "🚀", "Licenses", "License board · LP"],
              ["/professions", "🛠️", "Professions", "Profession board · PP"], ["/crew", "👥", "Crew", "Sidekicks and ship crew"]]],
    ["Universe", [["/map", "🌌", "Star map", "Systems, routes, set course"], ["/trade", "💹", "Trade routes", "Prices across the Reach"],
                  ["/structures", "🏰", "Structures", "Your wormhole bases"], ["/leaders", "🏆", "Leaders", "Top pilots"]]],
    ["Reference", [["/profile", "🪪", "Profile", "Your stats and history"], ["/ships", "🗂️", "Ships", "Hull and module catalog"],
                   ["/crafting", "🏭", "Crafting", "Blueprints and build plans"], ["/create", "✨", "New character", "Start another pilot"]]],
  ];
  const PHONE = [MAIN[0], MAIN[1], MAIN[2], MAIN[3]];  // + the menu button
  const here = location.pathname.replace(/\/$/, "") || "/";
  const isOn = href => href === here;
  const inMore = MORE.some(([, items]) => items.some(([h]) => isOn(h)));

  const css = `
    #nebtop { position: fixed; top: 12px; left: 50%; transform: translateX(-50%); z-index: 30; display: flex; align-items: center; gap: 2px;
      padding: 5px 6px 5px 14px; border-radius: 999px; max-width: calc(100vw - 24px);
      background: linear-gradient(180deg, rgba(22,28,56,.88), rgba(10,13,28,.9)); border: 1px solid rgba(140,155,230,.32);
      backdrop-filter: blur(14px) saturate(1.3); -webkit-backdrop-filter: blur(14px) saturate(1.3);
      box-shadow: 0 12px 40px rgba(0,0,0,.5), inset 0 1px 0 rgba(255,255,255,.08); font-family: var(--font-ui, "Segoe UI", system-ui, sans-serif); }
    #nebtop .brand { font-family: var(--font-display, inherit); font-weight: 800; letter-spacing: 3px; font-size: 14px; margin-right: 10px;
      background: linear-gradient(90deg, #a5b4ff, #f0abfc 60%, #7dd3fc); -webkit-background-clip: text; background-clip: text; color: transparent;
      white-space: nowrap; text-decoration: none; }
    #nebtop a.t, #nebtop button.t { color: #a3acc8; text-decoration: none; font-weight: 700; font-size: 13.5px; padding: 8px 12px; border-radius: 999px;
      white-space: nowrap; transition: background .2s, color .2s; border: 0; background: none; cursor: pointer; font-family: inherit; }
    #nebtop a.t:hover, #nebtop button.t:hover { color: #fff; background: rgba(140,155,255,.14); }
    #nebtop .on { color: #0b0e1d !important; background: linear-gradient(180deg, #dbe2ff, #98a6ff) !important;
      box-shadow: 0 4px 16px rgba(130,145,255,.45); }
    #nebbot { display: none; position: fixed; left: 10px; right: 10px; bottom: calc(10px + env(safe-area-inset-bottom)); z-index: 30;
      justify-content: space-around; padding: 6px; border-radius: 22px;
      background: linear-gradient(180deg, rgba(22,28,56,.9), rgba(10,13,28,.94)); border: 1px solid rgba(140,155,230,.32);
      backdrop-filter: blur(14px) saturate(1.3); -webkit-backdrop-filter: blur(14px) saturate(1.3);
      box-shadow: 0 -6px 40px rgba(0,0,0,.55), inset 0 1px 0 rgba(255,255,255,.08); font-family: var(--font-ui, system-ui, sans-serif); }
    #nebbot a, #nebbot button { flex: 1; display: flex; flex-direction: column; align-items: center; gap: 2px; padding: 6px 2px 5px; border-radius: 16px;
      color: #9aa3c2; text-decoration: none; font-size: 10.5px; font-weight: 700; letter-spacing: .3px; border: 0; background: none;
      font-family: inherit; cursor: pointer; }
    #nebbot .i { font-size: 21px; line-height: 1; }
    #nebbot .on { color: #fff; background: rgba(140,155,255,.2); }
    #nebsheet { position: fixed; inset: 0; z-index: 50; display: none; background: rgba(3,4,12,.6); backdrop-filter: blur(4px);
      -webkit-backdrop-filter: blur(4px); font-family: var(--font-ui, system-ui, sans-serif); }
    #nebsheet.open { display: block; animation: nebfade .18s ease-out; }
    #nebsheet .box { position: absolute; border-radius: 22px; padding: 16px; overflow-y: auto;
      background: linear-gradient(180deg, rgba(24,30,60,.97), rgba(10,13,28,.98)); border: 1px solid rgba(140,155,230,.32);
      box-shadow: 0 20px 70px rgba(0,0,0,.7); animation: nebrise .22s cubic-bezier(.2,.9,.3,1.2); }
    #nebsheet h4 { margin: 10px 4px 8px; font-size: 11px; letter-spacing: 1.6px; text-transform: uppercase; color: #8b95b8; }
    #nebsheet h4:first-child { margin-top: 0; }
    #nebsheet .g { display: grid; grid-template-columns: repeat(2, 1fr); gap: 8px; }
    #nebsheet a { display: flex; gap: 10px; align-items: center; padding: 10px 12px; border-radius: 14px; text-decoration: none; color: #eef2ff;
      background: rgba(255,255,255,.04); border: 1px solid rgba(255,255,255,.07); transition: background .15s, border-color .15s; }
    #nebsheet a:hover { background: rgba(140,155,255,.14); border-color: rgba(140,155,255,.4); }
    #nebsheet a.on { border-color: #98a6ff; background: rgba(140,155,255,.18); }
    #nebsheet .set { display: grid; grid-template-columns: repeat(2, 1fr); gap: 8px; }
    #nebsheet .set button { display: flex; gap: 10px; align-items: center; padding: 10px 12px; border-radius: 14px; color: #eef2ff; cursor: pointer;
      font-family: inherit; text-align: left; background: rgba(255,255,255,.04); border: 1px solid rgba(255,255,255,.07); }
    #nebsheet .set button.on { border-color: rgba(110,231,183,.55); background: rgba(110,231,183,.12); }
    #nebsheet .set .i { font-size: 22px; } #nebsheet .set b { display: block; font-size: 13.5px; } #nebsheet .set small { color: #8b95b8; font-size: 11.5px; }
    #nebalerts { position: fixed; right: 14px; top: 74px; z-index: 65; display: flex; flex-direction: column; gap: 8px; width: min(360px, calc(100vw - 28px));
      font-family: var(--font-ui, system-ui, sans-serif); pointer-events: none; }
    #nebalerts a { pointer-events: auto; display: flex; gap: 12px; align-items: center; padding: 12px 14px; border-radius: 16px; color: #eef2ff;
      text-decoration: none; background: linear-gradient(180deg, rgba(30,36,72,.97), rgba(12,15,32,.97)); border: 1px solid rgba(140,155,255,.45);
      border-left: 4px solid #98a6ff; box-shadow: 0 18px 50px rgba(0,0,0,.6); animation: nebslide .35s cubic-bezier(.2,.9,.3,1.2);
      font-size: 14px; line-height: 1.45; transition: opacity .4s, transform .4s; }
    #nebalerts a.bye { opacity: 0; transform: translateX(30px); }
    #nebalerts a .i { font-size: 24px; } #nebalerts a small { display: block; color: #8b95b8; font-size: 11.5px; margin-top: 2px; }
    @keyframes nebslide { from { opacity: 0; transform: translateX(40px); } }
    @media (max-width: 760px) { #nebalerts { top: 12px; right: 14px; } }
    #nebsheet a .i { font-size: 22px; } #nebsheet a b { display: block; font-size: 13.5px; } #nebsheet a small { color: #8b95b8; font-size: 11.5px; }
    @keyframes nebfade { from { opacity: 0; } } @keyframes nebrise { from { opacity: 0; transform: translateY(14px) scale(.98); } }
    @media (max-width: 1180px) { #nebtop a.t .l { display: none; } #nebtop a.t { font-size: 17px; padding: 7px 10px; } }
    @media (max-width: 760px) { #nebtop { display: none; } #nebbot { display: flex; }
      #nebsheet .box { left: 10px; right: 10px; bottom: calc(84px + env(safe-area-inset-bottom)); max-height: 72vh; } }
    @media (min-width: 761px) { #nebsheet .box { top: 66px; left: 50%; transform: translateX(-50%); width: min(620px, 94vw); max-height: 80vh; }
      #nebsheet .g { grid-template-columns: repeat(2, 1fr); } }`;
  const style = document.createElement("style");
  style.textContent = css;
  document.head.appendChild(style);

  // 📱 add to home screen: manifest, icons and the browser's bar color
  for (const [tag, attrs] of [["link", { rel: "manifest", href: "/static/manifest.json" }],
                              ["link", { rel: "icon", type: "image/png", href: "/static/icon-192.png" }],
                              ["link", { rel: "apple-touch-icon", href: "/static/apple-touch-icon.png" }],
                              ["meta", { name: "theme-color", content: "#0a0d1c" }],
                              ["meta", { name: "apple-mobile-web-app-capable", content: "yes" }],
                              ["meta", { name: "mobile-web-app-capable", content: "yes" }],
                              ["meta", { name: "apple-mobile-web-app-status-bar-style", content: "black-translucent" }]]) {
    const el = document.createElement(tag);
    for (const k in attrs) el.setAttribute(k, attrs[k]);
    document.head.appendChild(el);
  }

  const top = document.createElement("nav");
  top.id = "nebtop";
  top.innerHTML = `<a class="brand" href="/station">NEBULIZER</a>` +
    MAIN.map(([h, i, l]) => `<a class="t ${isOn(h) ? "on" : ""}" href="${h}" title="${l}">${i} <span class="l">${l}</span></a>`).join("") +
    `<button class="t ${inMore ? "on" : ""}" id="nebmore" title="More">☰ <span class="l">More</span></button>`;
  const bot = document.createElement("nav");
  bot.id = "nebbot";
  const phoneOn = PHONE.some(([h]) => isOn(h));
  bot.innerHTML = PHONE.map(([h, i, l]) => `<a class="${isOn(h) ? "on" : ""}" href="${h}"><span class="i">${i}</span>${l}</a>`).join("") +
    `<button class="${phoneOn ? "" : "on"}" id="nebmenu"><span class="i">☰</span>Menu</button>`;
  const sheet = document.createElement("div");
  sheet.id = "nebsheet";
  const tile = ([h, i, l, s]) => `<a class="${isOn(h) ? "on" : ""}" href="${h}"><span class="i">${i}</span><span><b>${l}</b>${s ? `<small>${s}</small>` : ""}</span></a>`;
  const phoneMain = MAIN.slice(4).map(([h, i, l]) => [h, i, l, ""]);
  sheet.innerHTML = `<div class="box"><div class="phone-only"><h4>Play</h4><div class="g">${phoneMain.map(tile).join("")}</div></div>` +
    MORE.map(([g, items]) => `<h4>${g}</h4><div class="g">${items.map(tile).join("")}</div>`).join("") +
    `<h4>Settings</h4><div class="set"><button id="nebsound"></button><button id="nebnotify"></button></div></div>`;
  const phoneOnly = document.createElement("style");
  phoneOnly.textContent = "@media (min-width: 761px) { #nebsheet .phone-only { display: none; } }";
  document.head.appendChild(phoneOnly);
  document.body.append(top, bot, sheet);
  const open = () => sheet.classList.toggle("open");
  top.querySelector("#nebmore").onclick = open;
  bot.querySelector("#nebmenu").onclick = open;
  sheet.onclick = e => { if (e.target === sheet) sheet.classList.remove("open"); };

  // 🔊 Sound effects, made on the fly (no files to download). Off until you turn them on.
  let audio = null;
  const soundOn = () => localStorage.getItem("neb_sound") === "1";
  function tone(freq, dur, type = "sine", vol = .12, slide = 0, delay = 0) {
    const t = audio.currentTime + delay, o = audio.createOscillator(), g = audio.createGain();
    o.type = type; o.frequency.setValueAtTime(freq, t);
    if (slide) o.frequency.exponentialRampToValueAtTime(Math.max(30, freq * slide), t + dur);
    g.gain.setValueAtTime(vol, t); g.gain.exponentialRampToValueAtTime(.0001, t + dur);
    o.connect(g).connect(audio.destination); o.start(t); o.stop(t + dur + .02);
  }
  function noise(dur, vol = .14, delay = 0) {
    const t = audio.currentTime + delay, n = Math.floor(audio.sampleRate * dur), buf = audio.createBuffer(1, n, audio.sampleRate);
    const d = buf.getChannelData(0);
    for (let i = 0; i < n; i++) d[i] = (Math.random() * 2 - 1) * (1 - i / n);
    const src = audio.createBufferSource(), g = audio.createGain(), f = audio.createBiquadFilter();
    f.type = "lowpass"; f.frequency.value = 1400; g.gain.value = vol;
    src.buffer = buf; src.connect(f).connect(g).connect(audio.destination); src.start(t);
  }
  const SFX = {
    shot: () => tone(880, .12, "square", .05, .35),
    hit: () => { noise(.16, .16); tone(140, .14, "sine", .14, .5); },
    heal: () => { tone(520, .18, "sine", .08, 1.5); tone(780, .2, "sine", .06, 1.4, .06); },
    down: () => { tone(330, .5, "sawtooth", .07, .3); noise(.3, .08, .05); },
    win: () => [523, 659, 784, 1047].forEach((f, i) => tone(f, .28, "triangle", .1, 1, i * .1)),
    lose: () => [392, 330, 262].forEach((f, i) => tone(f, .35, "triangle", .1, 1, i * .14)),
    ok: () => tone(880, .12, "sine", .07, 1.25),
    no: () => tone(220, .2, "square", .05, .8),
    alert: () => { tone(988, .14, "sine", .1); tone(1319, .22, "sine", .1, 1, .12); },
  };
  window.nebSfx = name => {
    if (!soundOn() || !SFX[name]) return;
    try {
      audio = audio || new (window.AudioContext || window.webkitAudioContext)();
      if (audio.state === "suspended") audio.resume();
      SFX[name]();
    } catch (e) { /* no sound on this browser */ }
  };

  // 🔔 Alerts while the site is open: you've arrived, a build is ready, a party invite, a duel, pirates.
  const notifyOn = () => localStorage.getItem("neb_notify") === "1" && "Notification" in window && Notification.permission === "granted";
  let swReg = null;
  if ("serviceWorker" in navigator) navigator.serviceWorker.register("/sw.js").then(r => { swReg = r; }).catch(() => {});
  function drawSettings() {
    const s = sheet.querySelector("#nebsound"), n = sheet.querySelector("#nebnotify");
    s.className = soundOn() ? "on" : "";
    s.innerHTML = `<span class="i">${soundOn() ? "🔊" : "🔇"}</span><span><b>Sound ${soundOn() ? "on" : "off"}</b><small>Fight and alert sounds</small></span>`;
    const blocked = "Notification" in window && Notification.permission === "denied";
    n.className = notifyOn() ? "on" : "";
    n.innerHTML = `<span class="i">${notifyOn() ? "🔔" : "🔕"}</span><span><b>Notifications ${notifyOn() ? "on" : "off"}</b><small>${
      !("Notification" in window) ? "Not supported here" : blocked ? "Blocked in browser settings" : "Pop-ups while the site is open"}</small></span>`;
  }
  sheet.querySelector("#nebsound").onclick = () => {
    localStorage.setItem("neb_sound", soundOn() ? "0" : "1"); drawSettings(); window.nebSfx("ok");
  };
  sheet.querySelector("#nebnotify").onclick = async () => {
    if (!("Notification" in window)) return;
    if (notifyOn()) localStorage.setItem("neb_notify", "0");
    else if (await Notification.requestPermission() === "granted") localStorage.setItem("neb_notify", "1");
    drawSettings();
  };
  drawSettings();

  const box = document.createElement("div");
  box.id = "nebalerts";
  document.body.append(box);
  function alertMe(icon, text, href, sub) {
    const a = document.createElement("a");
    a.href = href; a.innerHTML = `<span class="i">${icon}</span><span>${text}${sub ? `<small>${sub}</small>` : ""}</span>`;
    box.append(a);
    setTimeout(() => { a.classList.add("bye"); setTimeout(() => a.remove(), 450); }, 9000);
    window.nebSfx("alert");
    if (document.hidden && notifyOn()) {
      const plain = (icon + " " + text).replace(/<[^>]+>/g, "");
      const opts = { body: sub || "", icon: "/static/icon-192.png", badge: "/static/icon-192.png", tag: href + plain, data: { url: href } };
      try { if (swReg) swReg.showNotification("Nebulizer", Object.assign(opts, { body: plain + (sub ? "\n" + sub : "") }));
            else new Notification(plain, opts); } catch (e) { /* not allowed here */ }
    }
  }
  const esc = t => String(t).replace(/[&<>"]/g, ch => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[ch]));
  let seenJobs = new Set(JSON.parse(localStorage.getItem("neb_jobs_done") || "[]"));
  let prev = JSON.parse(sessionStorage.getItem("neb_alert_prev") || "null");
  let stop = false;
  async function check() {
    if (stop) return;
    let a;
    try {
      const r = await fetch("/api/alerts", { credentials: "same-origin" });
      if (r.status === 401) { stop = true; return; }
      if (!r.ok) return;
      a = await r.json();
    } catch (e) { return; }
    if (a.none) return;
    for (const j of a.jobs) {
      if (j.done > a.now || seenJobs.has(j.id)) continue;
      seenJobs.add(j.id);
      alertMe("🏭", `<b>${esc(j.name)}</b> is ready`, "/industry", j.kind === "build" ? "Collect it on the Industry page" : "Your lab job finished");
    }
    localStorage.setItem("neb_jobs_done", JSON.stringify([...seenJobs].slice(-60)));
    if (prev) {
      if (prev.transit && !a.transit) alertMe("🛬", `You've arrived: <b>${esc(a.where)}</b>`, "/station");
      for (const n of a.invites) if (!prev.invites.includes(n)) alertMe("👥", `<b>${esc(n)}</b> invites you to their party`, "/pilot?tab=party");
      if (a.duels > prev.duels) alertMe("⚔️", "You've been challenged to a duel", "/pilot?tab=duel");
      if (a.pinned && !prev.pinned) alertMe("🚨", "Pirates have you tackled!", "/fight", "Fight them on the Fight page");
    }
    prev = { transit: a.transit, invites: a.invites, duels: a.duels, pinned: a.pinned };
    sessionStorage.setItem("neb_alert_prev", JSON.stringify(prev));
  }
  check();
  setInterval(check, 15000);
  document.addEventListener("visibilitychange", () => { if (!document.hidden) check(); });
  addEventListener("keydown", e => { if (e.key === "Escape") sheet.classList.remove("open"); });
})();
