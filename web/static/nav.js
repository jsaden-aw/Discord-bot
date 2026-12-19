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
    ["/fitting", "🛸", "Hangar"],
    ["/industry", "⚒️", "Industry"],
    ["/pilot", "🧑", "Pilot"],
    ["/auto", "🤖", "AFK"],
  ];
  const MORE = [  // [group, [[href, icon, label, blurb]]]
    ["Grow", [["/", "🧠", "Skills", "Skill board · SP"], ["/licenses", "🚀", "Licenses", "License board · LP"],
              ["/professions", "🛠️", "Professions", "Profession board · PP"], ["/crew", "👥", "Crew", "Sidekicks and ship crew"]]],
    ["Universe", [["/map", "🌌", "Star map", "Systems, routes, set course"], ["/trade", "💹", "Trade routes", "Prices across the Reach"],
                  ["/colonies", "🌍", "Colonies", "Planets that work for you"], ["/assets", "📋", "All my stuff", "Everything you own, every station"], ["/structures", "🏰", "Structures", "Your wormhole bases"],
                  ["/leaders", "🏆", "Leaders", "Top pilots"]]],
    ["Reference", [["/profile", "🪪", "Profile", "Your stats and history"], ["/ships", "🗂️", "Ship catalog", "Every hull and module (reference)"],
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
    `<h4>Settings</h4><div class="set"><button id="nebmusic"></button><button id="nebsound"></button><button id="nebnotify"></button></div></div>`;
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
  function getAudio() {
    audio = audio || new (window.AudioContext || window.webkitAudioContext)();
    if (audio.state === "suspended") audio.resume();
    return audio;
  }
  window.nebSfx = name => {
    if (!soundOn() || !SFX[name]) return;
    try { getAudio(); SFX[name](); } catch (e) { /* no sound on this browser */ }
  };

  // 🎵 Music, composed as it plays (no files): slow space chords with drifting bells, and a driving track in fights.
  // Off until you turn it on; browsers only let it start after your first tap or click on the page.
  const musicOn = () => localStorage.getItem("neb_music") === "1";
  const SONGS = {
    calm: { bpm: 64, beats: 8, vol: 1, chords: [[57, 60, 64, 71], [53, 57, 60, 64], [48, 55, 60, 64], [55, 59, 62, 67]],
            scale: [69, 72, 74, 76, 79, 81, 84], bell: .32 },
    fight: { bpm: 112, beats: 8, vol: .85, chords: [[50, 53, 57, 62], [46, 50, 53, 58], [48, 52, 55, 60], [45, 49, 52, 57]],
             scale: [62, 65, 67, 69, 72, 74], bell: .18, bass: true, drums: true },
  };
  const hz = m => 440 * Math.pow(2, (m - 69) / 12);
  const M = { song: "calm", next: 0, beat: 0, timer: null, out: null, verb: null, playing: false };
  function musicBus() {
    const a = getAudio();
    if (M.out) return M.out;
    M.out = a.createGain(); M.out.gain.value = 0;
    const comp = a.createDynamicsCompressor();
    M.out.connect(comp).connect(a.destination);
    M.verb = a.createConvolver();  // a long, soft space reverb made from fading noise
    const len = a.sampleRate * 3.5, ir = a.createBuffer(2, len, a.sampleRate);
    for (let ch = 0; ch < 2; ch++) { const d = ir.getChannelData(ch); for (let i = 0; i < len; i++) d[i] = (Math.random() * 2 - 1) * Math.pow(1 - i / len, 3); }
    M.verb.buffer = ir;
    const wet = a.createGain(); wet.gain.value = .55;
    M.verb.connect(wet).connect(M.out);
    return M.out;
  }
  function voice(t, freq, dur, { type = "sine", vol = .1, attack = .01, cutoff = 0, verb = .5, detune = 0 } = {}) {
    const a = audio, o = a.createOscillator(), g = a.createGain();
    o.type = type; o.frequency.value = freq; o.detune.value = detune;
    g.gain.setValueAtTime(.0001, t); g.gain.exponentialRampToValueAtTime(vol, t + attack);
    g.gain.exponentialRampToValueAtTime(.0001, t + dur);
    let node = o;
    if (cutoff) { const f = a.createBiquadFilter(); f.type = "lowpass"; f.frequency.value = cutoff; f.Q.value = .7; node = o.connect(f); }
    node.connect(g); g.connect(M.out);
    if (verb) { const v = a.createGain(); v.gain.value = verb; g.connect(v).connect(M.verb); }
    o.start(t); o.stop(t + dur + .05);
  }
  function playBeat(t) {
    const S = SONGS[M.song], spb = 60 / S.bpm, chord = S.chords[Math.floor(M.beat / S.beats) % S.chords.length], b = M.beat % S.beats;
    if (b === 0) for (const n of chord.slice(0, 3)) {  // pads: two detuned saws per note, swelling in and out
      for (const d of [-7, 7]) voice(t, hz(n), spb * S.beats + 1.5, { type: "sawtooth", vol: .03, attack: spb * 2, cutoff: M.song === "fight" ? 1100 : 700, verb: .7, detune: d });
    }
    if (Math.random() < S.bell) {  // a bell now and then, from the scale
      const n = S.scale[Math.floor(Math.random() * S.scale.length)];
      voice(t, hz(n), 2.4, { type: "triangle", vol: .05, attack: .005, verb: 1 });
      voice(t, hz(n + 12), 1.2, { vol: .012, attack: .005, verb: 1 });
    }
    if (S.bass) for (const half of [0, .5]) voice(t + half * spb, hz(chord[0] - 24), spb * .45, { type: "sawtooth", vol: .07, attack: .005, cutoff: 320, verb: 0 });
    if (S.drums) {
      if (b % 2 === 0) {  // kick
        const o = audio.createOscillator(), g = audio.createGain();
        o.frequency.setValueAtTime(130, t); o.frequency.exponentialRampToValueAtTime(42, t + .18);
        g.gain.setValueAtTime(.22, t); g.gain.exponentialRampToValueAtTime(.0001, t + .25);
        o.connect(g).connect(M.out); o.start(t); o.stop(t + .3);
      }
      const n = Math.floor(audio.sampleRate * .05), buf = audio.createBuffer(1, n, audio.sampleRate), d = buf.getChannelData(0);
      for (let i = 0; i < n; i++) d[i] = (Math.random() * 2 - 1) * (1 - i / n);
      const src = audio.createBufferSource(), f = audio.createBiquadFilter(), g = audio.createGain();
      f.type = "highpass"; f.frequency.value = 7000; g.gain.value = .025;
      src.buffer = buf; src.connect(f).connect(g).connect(M.out); src.start(t + spb / 2);  // off-beat hat
    }
    M.beat++;
  }
  function schedule() {
    const S = SONGS[M.song];
    while (M.next < audio.currentTime + .4) { playBeat(M.next); M.next += 60 / S.bpm; }
  }
  function musicStart() {
    if (M.playing || !musicOn() || document.hidden) return;
    try {
      musicBus();
      if (audio.state !== "running") return;  // not allowed yet: wait for a tap
      M.playing = true;
      M.next = audio.currentTime + .1;
      M.out.gain.cancelScheduledValues(audio.currentTime);
      M.out.gain.setTargetAtTime(SONGS[M.song].vol, audio.currentTime, 1.5);  // fade in
      M.timer = setInterval(schedule, 100);
    } catch (e) { /* no music on this browser */ }
  }
  function musicStop(fast) {
    if (!M.playing) return;
    M.playing = false;
    clearInterval(M.timer);
    M.out.gain.cancelScheduledValues(audio.currentTime);
    M.out.gain.setTargetAtTime(0, audio.currentTime, fast ? .1 : .6);
  }
  window.nebMusic = {
    get playing() { return M.playing; },
    get song() { return M.song; },
    mode(song) {  // "calm" or "fight"
      if (!SONGS[song] || song === M.song) return;
      M.song = song; M.beat = 0;
      if (M.playing) M.out.gain.setTargetAtTime(SONGS[song].vol, audio.currentTime, .8);
    },
  };
  for (const ev of ["pointerdown", "keydown", "touchstart"]) addEventListener(ev, () => { if (musicOn()) { getAudio(); setTimeout(musicStart, 50); } }, { passive: true });
  document.addEventListener("visibilitychange", () => { if (document.hidden) musicStop(true); else musicStart(); });
  if (musicOn()) setTimeout(() => { try { getAudio(); setTimeout(musicStart, 100); } catch (e) { /* waits for a tap */ } }, 300);

  // 🔔 Alerts while the site is open: you've arrived, a build is ready, a party invite, a duel, pirates.
  const notifyOn = () => localStorage.getItem("neb_notify") === "1" && "Notification" in window && Notification.permission === "granted";
  let swReg = null;
  if ("serviceWorker" in navigator) navigator.serviceWorker.register("/sw.js").then(r => { swReg = r; }).catch(() => {});
  function drawSettings() {
    const s = sheet.querySelector("#nebsound"), n = sheet.querySelector("#nebnotify"), m = sheet.querySelector("#nebmusic");
    m.className = musicOn() ? "on" : "";
    m.innerHTML = `<span class="i">${musicOn() ? "🎵" : "🎶"}</span><span><b>Music ${musicOn() ? "on" : "off"}</b><small>Space music, faster in fights</small></span>`;
    s.className = soundOn() ? "on" : "";
    s.innerHTML = `<span class="i">${soundOn() ? "🔊" : "🔇"}</span><span><b>Sound ${soundOn() ? "on" : "off"}</b><small>Fight and alert sounds</small></span>`;
    const blocked = "Notification" in window && Notification.permission === "denied";
    n.className = notifyOn() ? "on" : "";
    n.innerHTML = `<span class="i">${notifyOn() ? "🔔" : "🔕"}</span><span><b>Notifications ${notifyOn() ? "on" : "off"}</b><small>${
      !("Notification" in window) ? "Not supported here" : blocked ? "Blocked in browser settings" : "Pop-ups while the site is open"}</small></span>`;
  }
  sheet.querySelector("#nebmusic").onclick = () => {
    localStorage.setItem("neb_music", musicOn() ? "0" : "1"); drawSettings();
    if (musicOn()) { getAudio(); setTimeout(musicStart, 50); } else musicStop();
  };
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
