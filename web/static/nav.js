// The tab bar shared by every Nebulizer page.
(function () {
  "use strict";
  const TABS = [
    ["/station", "🛰️", "Station"],
    ["/fight", "⚔️", "Fight"],
    ["/quests", "📖", "Quests"],
    ["/market", "📈", "Market"],
    ["/fitting", "🔧", "Fitting"],
    ["/industry", "⚒️", "Industry"],
    ["/explore", "🔭", "Explore"],
    ["/pilot", "🧑", "Pilot"],
    ["/crew", "👥", "Crew"],
    ["/", "🧠", "Skills"],
    ["/licenses", "🚀", "Licenses"],
    ["/professions", "🛠️", "Professions"],
    ["/map", "🌌", "Map"],
    ["/profile", "🪪", "Profile"],
    ["/ships", "🗂️", "Ships"],
    ["/trade", "💹", "Trade"],
    ["/crafting", "🏭", "Crafting"],
    ["/structures", "🏰", "Structures"],
    ["/leaders", "🏆", "Leaders"],
  ];
  const css = `
    #nebnav { position: fixed; top: 14px; left: 50%; transform: translateX(-50%); z-index: 20; display: flex; gap: 4px;
      padding: 5px; border-radius: 999px; background: rgba(12,16,32,.86); border: 1px solid rgba(110,125,190,.45);
      backdrop-filter: blur(6px); box-shadow: 0 10px 40px rgba(0,0,0,.45);
      font-family: "Bahnschrift", "Segoe UI", system-ui, sans-serif; }
    #nebnav a { color: #96a0bf; text-decoration: none; font-weight: 700; font-size: 14px; padding: 8px 11px;
      border-radius: 999px; white-space: nowrap; transition: background .2s, color .2s; }
    #nebnav a:hover { color: #eef2ff; background: rgba(124,140,255,.14); }
    #nebnav a.on { color: #0a0c18; background: linear-gradient(180deg, #c7d2ff, #8b9bff); }
    @media (max-width: 1560px) { #nebnav { top: auto; bottom: 12px; } #nebnav a span.t { display: none; }
      #nebnav a { font-size: 18px; padding: 8px 12px; } }
    #nebnav { max-width: 96vw; overflow-x: auto; scrollbar-width: none; }
    @media (max-width: 760px) { #nebnav { flex-wrap: wrap; justify-content: center; border-radius: 20px; width: max-content;
      max-width: 94vw; overflow: visible; } #nebnav a { font-size: 17px; padding: 6px 8px; } }`;
  const style = document.createElement("style");
  style.textContent = css;
  document.head.appendChild(style);
  const nav = document.createElement("nav");
  nav.id = "nebnav";
  const here = location.pathname.replace(/\/$/, "") || "/";
  for (const [href, icon, label] of TABS) {
    const a = document.createElement("a");
    a.href = href;
    a.innerHTML = `${icon} <span class="t">${label}</span>`;
    a.title = label;
    if ((href === "/" ? "/" : href) === here) a.className = "on";
    nav.appendChild(a);
  }
  document.body.appendChild(nav);
})();
