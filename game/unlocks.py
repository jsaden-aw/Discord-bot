"""🧭 Keeping the game small for new pilots.

Advanced buttons stay out of the menus until they're useful (`shown`), and the station screen shows one
"🧭 Next" hint at a time for the first steps of the game (`next_step`). Nothing is ever taken away from someone
who has used it: anything a pilot has pressed, or owns, is always shown, and from VETERAN up everything is.
"""
from .professions import prof

VETERAN = 15  # from this level every button is shown

# button action -> (the level it shows at, what to say about it while it's hidden)
FEATURES = {
    "corp_jobs": (3, "corp jobs"),
    "sim": (3, "the training simulator"),
    "duel": (5, "duels"),
    "exchange": (5, "the player Exchange"),
    "ptrade": (5, "trading with pilots"),
    "relics": (8, "relic hunts"),
    "trade_routes": (8, "trade routes"),
    "industry": (6, "industry"),
    "prof": (4, "the Profession board"),
    "colonies": (12, "planet colonies"),
    "plans": (15, "ship & structure plans"),
    "structures": (15, "structures"),
}
# what counts as having used a feature already (Discord actions, and web ones as web.<name>)
USED = {
    "corp_jobs": {"jobs", "job_take", "web.job_take"},
    "sim": {"sim", "sim_start", "web.sim_start"},
    "duel": {"duel"},
    "exchange": {"exchange", "web.ex_buy", "web.ex_list"},
    "ptrade": {"ptrade"},
    "relics": {"relics", "web.relic_take"},
    "trade_routes": set(),
    "industry": {"industry", "web.ind_build", "web.ind_copy"},
    "prof": {"prof"},
    "colonies": {"colonies", "world", "pl_claim", "web.pl_claim"},
    "plans": {"struct_bps"},
    "structures": {"pos"},
}


def shown(c, feature: str, tried: set[str] | None = None) -> bool:
    """Whether a menu shows this feature's button to this pilot yet."""
    if feature not in FEATURES or c.level >= VETERAN:
        return True
    level, _ = FEATURES[feature]
    if c.level >= level or (tried and tried & USED.get(feature, set())):
        return True
    if feature == "corp_jobs" and c.missions:
        return True
    if feature == "sim" and c.flags.get("sim"):
        return True
    if feature == "industry" and (c.jobs or c.bps):
        return True
    if feature == "prof" and len(c.prof_nodes) > 1:
        return True
    if feature == "colonies" and (c.flags.get("colonies") or prof(c, "industry")["level"] >= 2):
        return True
    if feature == "structures" and (c.wh or c.clone.get("pos")):
        return True
    return False


def hidden_note(c, features: list[str], tried: set[str] | None = None) -> str | None:
    """'🔒 Unlocks as you level up: …' for the features a menu is hiding right now."""
    hidden = sorted((FEATURES[f][0], FEATURES[f][1]) for f in features if not shown(c, f, tried))
    if not hidden:
        return None
    return "🔒 More unlocks as you level up: " + ", ".join(f"{name} (level {lv})" for lv, name in hidden) + "."


def next_step(c, tried: set[str]) -> str | None:
    """The one thing a newer pilot should try next, or None once they've found their feet."""
    if c.level >= 20 or not c.flags.get("rustwing"):
        return None  # before Juno's Last Run the story itself leads the way
    from . import quests as Q
    did = lambda *names: bool(tried & set(names))  # noqa: E731
    if not did("undock", "web.undock"):
        return "Press **🚀 Undock** and look around: warp to a combat site and win your first ship fight."
    if c.sp >= 300:
        return f"You have **{c.sp:,} SP**: spend it on the **🧠 Skill board** (🧑 Character) to get stronger on foot."
    if c.ap >= 300:
        return f"You have **{c.ap:,} LP**: spend it on the **🚀 License board** (🛸 Ships) for better ships and modules."
    if not (c.flags.get("secm_done") or did("secm_take", "web.secm_take")):
        return "Take a **🎯 Security mission** (⚔️ Missions): a clear target, good pay and standing."
    if not Q.current(c) and not did("quest_start", "web.quest_start"):
        return "Start a story: **📖 Story & quests** (⚔️ Missions) lists every arc and where its quest giver waits."
    if not did("mine", "mine_go", "web.mine_go"):
        return "Try **⛏️ Mining** (🏭 Industry): fly to a belt and dig ore to refine and sell."
    if not did("party_invite", "web.party_invite"):
        return "Play together: invite a friend from **👥 Party**; they fly to you and join your fights."
    if shown(c, "industry", tried) and not did("industry", "web.ind_build"):
        return "Build something: **🏭 Industry** turns blueprints and minerals into modules, gear and ships."
    if shown(c, "colonies", tried) and not c.flags.get("colonies"):
        return "Claim a **🌍 planet colony**: warp to a planet and it mines for you while you're away."
    return None
