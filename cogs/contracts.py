"""Guild jobs: 3-5 fights in a row that pay SP (skill points, spent on the skill board), posted by each station's guild office.

HP, knock-outs and status effects carry over from fight to fight. Between fights there's a short
break where each crew member can use their own supplies (consumables from the Outfitter).
There's no going back to the station to heal: clear every stage to get paid, or retreat with nothing.
A wipe counts as death (see Character.die). Juno's Last Run is three one-fight story jobs (see game/juno.py),
started by talking to Juno, with Juno fighting beside the squad; the third gives you her ship.
"""
import asyncio
import random
import time

import discord
from discord.ext import commands

from cogs.common import NavButton, NavSelect, action, class_color, image_screen, nav_view, show
from game.character import Character
from game.combat import (Fighter, STORY_FIGHTS, contract_enemies, event_sp, guild_cr, guild_sp, ready_for_next_stage,
                         use_supply)
from game.contract_art import render_contracts
from game.data import CONTRACTS, FACTIONS, ITEMS, STATIONS, SYSTEMS
from game.render import render_battle
from game import juno as J
from game import universe as U
from game.story import JUNO_CHAPTERS, RADIO_LOSS, RADIO_WIN, radio

BREAK_SECONDS = 60  # time between fights to use supplies before the next stage starts on its own
BLUE = discord.Color.from_rgb(150, 180, 230)


# ---------------------------------------------------------------- the board (private screen)
def visible(c: Character, cid: str) -> bool:
    """Guild jobs posted at the station you're docked at. The story job only shows while it's still yours to do."""
    con = CONTRACTS[cid]
    if con.get("station") != c.docked:
        return False
    return not con.get("story") or J.chapter(c) == cid


def faction_of(cid: str) -> str | None:
    return STATIONS[CONTRACTS[cid]["station"]]["owner"]


def blocked(c: Character, cid: str) -> str | None:
    """Why you can't take this job yet, or None. (Level never locks a job: its enemies are at least its level, so a
    low-level pilot needs a party or a lot of nerve. See under_level.)"""
    con = CONTRACTS[cid]
    f = faction_of(cid)
    need = con.get("standing")
    if f and need is not None and U.standing(c, f) < need:
        return f"{FACTIONS[f]['short']} standing {need:+g} needed"
    return None


def under_level(c: Character, cid: str) -> str | None:
    """A warning when a job's enemies outclass you, or None."""
    lv = job_level(c, cid)
    if CONTRACTS[cid].get("story") or lv <= c.level + 2:
        return None
    return f"⚠️ Enemies are level {lv} (you're {c.level}): bring a party"


def job_level(c: Character, cid: str) -> int:
    """The level a job's fights are for you: yours, but at least the job's and its system's floor (low-sec 20+,
    null-sec 30+)."""
    con = CONTRACTS[cid]
    if con.get("story"):
        return c.level
    return max(c.level, con.get("min_level", 1), U.danger_floor(SYSTEMS[STATIONS[con["station"]]["system"]]))


def job_band(cid: str) -> float:
    """Low-sec jobs pay ×2, null-sec ×3."""
    return U.band_pay(SYSTEMS[STATIONS[CONTRACTS[cid]["station"]]["system"]])


def job_cr(c: Character, cid: str, size: int) -> int:
    return guild_cr(cid, size, job_level(c, cid), job_band(cid))


def job_sp(c: Character, cid: str, size: int, control: str | None) -> int:
    """SP for one squad member: the squad share, ×band pay, +25% for Covenant friends, +10% where the faction holds
    the system."""
    if CONTRACTS[cid].get("story"):  # a chapter of Juno's story: one-time, so it pays like an event
        return event_sp(job_level(c, cid), size, job_band(cid), STORY_FIGHTS)
    sp = round(guild_sp(cid, size, job_level(c, cid)) * job_band(cid))
    f = faction_of(cid)
    if f == "covenant" and U.good_standing(c, "covenant"):
        sp = round(sp * 1.25)
    if f and f == control:
        sp = round(sp * 1.1)
    return sp


def contracts_screen(c: Character, selected: str | None = None, note: str | None = None) -> dict:
    ids = [cid for cid in CONTRACTS if visible(c, cid) and not CONTRACTS[cid].get("story")]  # story: talk to Juno
    if selected not in ids:
        selected = None
    options = []
    for cid in ids:
        con = CONTRACTS[cid]
        why = blocked(c, cid)
        locked = why is not None
        warn = under_level(c, cid)
        options.append(discord.SelectOption(
            label=(f"{con['name']} ({len(con['stages'])} fights, ~{job_sp(c, cid, 1, None):,} SP"
                   + (f", ~{job_cr(c, cid, 1):,} Cr)" if job_cr(c, cid, 1) else ")"))[:100], value=cid,
            description=(why if locked else warn or con["description"])[:100],
            emoji="🔒" if locked else "⚠️" if warn else "📡" if con.get("story") else "🏛️"))
    items: list[discord.ui.Item] = [NavSelect("contract_pick", options, placeholder="Look at a contract…", row=0)]
    if selected:
        con = CONTRACTS[selected]
        why = blocked(c, selected)
        locked = why is not None
        items.append(NavButton("contract_go", selected, label=why if locked else
                               "Start the job (your party comes too)", emoji="📝", row=1,
                               style=discord.ButtonStyle.success, disabled=locked))
    items += [NavButton("shop", "supply", label="Buy supplies", emoji="🧪", row=1),
              NavButton("hub", label="Back to station", emoji="⬅️", row=1)]
    if selected and under_level(c, selected):
        text_warn = (f"\n**{under_level(c, selected)}.** Nothing stops you taking it, but a wipe counts as death: "
                     "invite players from 👥 **Party** first.")
    else:
        text_warn = ""
    bag = sum(c.supplies.values())
    s = U.system(c)
    text = (f"🏛️ **Guild jobs · {U.station(c)['name'] if U.station(c) else s['name']}.** 3-5 fights in a row that pay **SP** and **credits**: "
            "spend it on the 🧠 Skill board (that's also how you level up). Squads earn more each.\n"
            "> HP and status effects **carry over** between fights. Between fights you can use 🧪 **supplies**. "
            "Clear every fight to get paid. Retreating pays nothing; a **wipe counts as death** (unspent SP is lost).\n"
            f"You carry **{bag} suppl{'y' if bag == 1 else 'ies'}**."
            + (" The Outfitter sells Med-Gels and more." if not bag else "") + text_warn)
    if not ids:
        text += "\n\nNo guild jobs posted here."
    st = U.station(c)
    office = (st["name"].upper() if st else s["name"].upper()) + (
        f" · {FACTIONS[st['owner']]['short'].upper()}" if st and st["owner"] else "")
    if st and st["owner"]:
        f = FACTIONS[st["owner"]]
        target, third = U.triangle(st["owner"])
        text += (f"\n{f['emoji']} You'd be working for the **{f['name']}** (your standing "
                 f"{U.standing(c, st['owner']):+.2f}). Jobs raise it, hurt you with the "
                 f"{FACTIONS[target]['short']}, and help a little with the {FACTIONS[third]['short']}.")
    return image_screen(render_contracts(c, selected, ids, office), nav_view(*items), note=note, text=text,
                        color=class_color(c.class_info), filename="contracts.png")


async def _with_char(interaction: discord.Interaction, build):
    c = interaction.client.db.get(interaction.user.id)
    if not c:
        from cogs.menu import hub_screen  # imported here to avoid a circular import
        return await show(interaction, lambda: hub_screen(interaction.client, interaction.user))
    await show(interaction, lambda: build(c))


@action("contracts")
async def _contracts(interaction: discord.Interaction, arg: str):
    await _with_char(interaction, lambda c: contracts_screen(c))


@action("contract_pick")
async def _contract_pick(interaction: discord.Interaction, arg: str):
    await _with_char(interaction, lambda c: contracts_screen(c, arg))


@action("contract_go")
async def _contract_go(interaction: discord.Interaction, arg: str):
    bot = interaction.client
    c = bot.db.get(interaction.user.id)
    if not c or arg not in CONTRACTS or not visible(c, arg):
        return await _contracts(interaction, "")
    why = blocked(c, arg)
    if why:
        return await show(interaction, lambda: contracts_screen(c, arg, f"❌ {why}."))
    ok, msg = await bot.get_cog("BattleCog").open_lobby(interaction.channel, interaction.user, interaction,
                                                        menu=True, contract=arg)
    from cogs.menu import hub_screen  # imported here to avoid a circular import
    note = (f"🏛️ **{CONTRACTS[arg]['name']}** is on in {msg}. "
            "You'll be back here when the contract is over.") if ok else f"❌ {msg}"
    await show(interaction, lambda: hub_screen(bot, interaction.user, note))


# ---------------------------------------------------------------- the break between fights
class BreakView(discord.ui.View):
    """Under the battle picture between stages: use supplies, then the leader moves on (or retreats)."""

    def __init__(self, run: "ContractRun"):
        super().__init__(timeout=BREAK_SECONDS)
        self.run = run
        self.choice = "next"  # what happens when the break ends: "next" or "retreat"
        self.open = True

    async def on_timeout(self):
        self.open = False

    def _leader_only(self, interaction) -> bool:
        return interaction.user.id == self.run.leader_id

    @discord.ui.button(label="Use supplies", emoji="🧪", style=discord.ButtonStyle.primary)
    async def supplies(self, interaction: discord.Interaction, button: discord.ui.Button):
        if interaction.user.id not in self.run.fighters:
            return await interaction.response.send_message("Only the squad on this contract can use supplies here.",
                                                           ephemeral=True)
        await interaction.response.send_message(**self.run.supply_menu(interaction.user.id), ephemeral=True)

    @discord.ui.button(label="Next fight", emoji="➡️", style=discord.ButtonStyle.success)
    async def next_stage(self, interaction: discord.Interaction, button: discord.ui.Button):
        if not self._leader_only(interaction):
            return await interaction.response.send_message("Only the squad leader can move on.", ephemeral=True)
        await interaction.response.defer()
        self.choice, self.open = "next", False
        self.stop()

    @discord.ui.button(label="Retreat", emoji="🏳️", style=discord.ButtonStyle.secondary)
    async def retreat(self, interaction: discord.Interaction, button: discord.ui.Button):
        if not self._leader_only(interaction):
            return await interaction.response.send_message("Only the squad leader can call a retreat.", ephemeral=True)
        await interaction.response.defer()
        self.choice, self.open = "retreat", False
        self.stop()


class SupplySelect(discord.ui.Select):
    def __init__(self, run: "ContractRun", user_id: int, c: Character):
        options = [discord.SelectOption(label=f"{ITEMS[i]['name']} ×{n}", value=i,
                                        description=ITEMS[i]["effect_text"][:100], emoji="🧪")
                   for i, n in c.supplies.items()]
        super().__init__(placeholder="Use a supply on yourself…",
                         options=options or [discord.SelectOption(label="No supplies", value="none")],
                         disabled=not options)
        self.run = run
        self.user_id = user_id

    async def callback(self, interaction: discord.Interaction):
        await self.run.use(interaction, self.user_id, self.values[0])


class ContractRun:
    """One squad working through one contract. Lives only while the contract is being played."""

    def __init__(self, cog: "ContractsCog", message: discord.Message, cid: str, leader_id: int,
                 chars: list[Character]):
        self.cog = cog
        self.bot = cog.bot
        self.message = message
        self.cid = cid
        self.con = CONTRACTS[cid]
        self.leader_id = leader_id
        self.fighters: dict[int, Fighter] = {c.user_id: Fighter.from_character(c) for c in chars}
        self.players = list(self.fighters.values())
        from game import crew as CREW  # 👥 crew fill the empty slots
        self.crew = [] if cid in J.CHAPTERS else CREW.fill(chars, 4 - len(chars))  # Juno's chapters: just her
        self.players += self.crew
        self.crew_boost = CREW.boost(self.crew, sum(c.level for c in chars) / max(1, len(chars)))
        self.levels = [c.level for c in chars]
        if cid not in J.CHAPTERS:  # enemies are at least the contract's level and the system's danger floor
            floor = max(self.con.get("min_level", 1), U.danger_floor(U.system(chars[0])))
            self.levels = [max(lv, floor) for lv in self.levels]
        self.juno: Fighter | None = None
        if cid in J.CHAPTERS:  # Juno fights beside the squad
            self.juno = J.ally(max(self.levels))
            self.players.append(self.juno)
        self.wren = bool(chars[0].flags.get("rustwing")) and not self.con.get("story")
        self.log: list[str] = []
        self.break_view: BreakView | None = None
        self.stage = 0
        self.live = None

    # -- supplies
    def supply_menu(self, user_id: int, note: str | None = None) -> dict:
        c = self.bot.db.get(user_id)
        f = self.fighters[user_id]
        state = "DOWN" if not f.alive else f"{f.hp}/{f.max_hp} HP"
        fx = ", ".join(f"{e['name']} ({e['rounds']})" for e in f.effects)
        view = discord.ui.View(timeout=BREAK_SECONDS + 30)
        view.add_item(SupplySelect(self, user_id, c))
        text = (f"🧪 **Supplies for {f.name}** · {state}" + (f" · {fx}" if fx else "") +
                ("\nNo supplies left. Kessler's Surplus sells them back at port." if not c.supplies else
                 "\nPick one to use it on yourself. Supplies only work during this break."))
        return {"content": (note + "\n" if note else "") + text, "view": view}

    async def use(self, interaction: discord.Interaction, user_id: int, item_id: str):
        if not self.break_view or not self.break_view.open:
            return await interaction.response.edit_message(content="⌛ The break is over: supplies can only be used "
                                                                   "between fights.", view=None)
        c = self.bot.db.get(user_id)
        if item_id not in ITEMS or not c or not c.take_supply(item_id):
            return await interaction.response.edit_message(**self.supply_menu(user_id, "❌ You don't have that."))
        line = use_supply(self.fighters[user_id], item_id)
        self.bot.db.save(c)
        self.log.append(line)
        await interaction.response.edit_message(**self.supply_menu(user_id, f"✅ {line}"))
        await self.show_break(extra=line)

    # -- screens
    def crew_status(self) -> str:
        parts = []
        for f in self.players:
            if not f.alive:
                parts.append(f"☠️ {f.name} **DOWN**")
            else:
                fx = "".join(f" · {e['name']} {e['rounds']}" for e in f.effects)
                parts.append(f"{f.name} **{f.hp}/{f.max_hp}**{fx}")
        return " · ".join(parts)

    async def show_break(self, extra: str | None = None):
        n = len(self.con["stages"])
        done, nxt = self.stage + 1, self.con["stages"][self.stage + 1]
        ends = int(self.break_ends)
        text = (f"✅ **Fight {done}/{n} cleared: {self.con['stages'][self.stage]}.** Next: **{nxt}** "
                f"({done + 1}/{n}{', the elite' if done + 1 == n else ''}).\n"
                f"❤️ {self.crew_status()}\n"
                f"🧪 Use supplies now. The next fight starts <t:{ends}:R>, or when the leader presses ➡️ **Next fight**.")
        if extra:
            text += f"\n> {extra}"
        png = await asyncio.to_thread(render_battle, self.players, [f.hp for f in self.players],
                                      [[dict(e) for e in f.effects] for f in self.players], 0, None,
                                      None, None, f"FIGHT {done}/{n} CLEARED · NEXT: {nxt.upper()}")
        try:
            await self.message.edit(**image_screen(png, self.break_view, text=text, color=BLUE, filename="battle.png"))
        except discord.HTTPException:
            pass

    # -- the whole contract
    async def play(self) -> dict[int, str]:
        battle = self.bot.get_cog("BattleCog")
        n = len(self.con["stages"])
        rng = random.Random()
        outcome, result, rounds = "failed", None, [[]]
        for st in range(n):
            self.stage = st
            ready_for_next_stage(self.players)
            enemies = (J.enemies(self.cid, self.levels, rng) if self.juno else
                       contract_enemies(self.cid, st, self.levels, rng, self.crew_boost))
            name = self.con["stages"][st]
            self.log.append(f"**🏛️ Fight {st + 1}/{n}: {name}**")
            result, rounds, self.live = await battle.animate_fight(
                self.message, self.live, self.players, enemies, f"Fight {st + 1}/{n}: {name}!",
                stage=f"FIGHT {st + 1}/{n}", wren=self.wren)
            self.log += result.log
            if result.winner != "players":
                outcome = "failed"
                break
            if st == n - 1:
                outcome = "cleared"
                break
            # the break: use supplies, then move on
            self.break_view = BreakView(self)
            self.break_ends = time.time() + BREAK_SECONDS
            if self.live:
                self.live.title = f"📜 Fight {st + 1}/{n} cleared"
                self.live.lines = [f"✅ **{name}** cleared in {result.rounds} rounds.",
                                   f"❤️ {self.crew_status()}", "", "🧪 Break time: use supplies before the next fight."]
                await self.live._edit(self.live._embed(color=BLUE))
            await self.show_break()
            try:  # our own timer, so the break always ends even if Discord never starts the view's timeout
                await asyncio.wait_for(self.break_view.wait(), BREAK_SECONDS)
            except asyncio.TimeoutError:
                pass
            self.break_view.open = False
            self.break_view.stop()
            if self.break_view.choice == "retreat":
                outcome = "retreat"
                self.log.append(f"🏳️ The squad retreats after fight {st + 1}.")
                break
        return await self.finish(outcome, result, rounds, n)

    async def finish(self, outcome: str, result, rounds, n: int) -> dict[int, str]:
        battle = self.bot.get_cog("BattleCog")
        name = self.con["name"]
        sp = 0
        politics = ""
        report: dict[int, str] = {}
        self.story_done: list[int] = []  # who just got the Rustwing (they see the story pages next)
        if outcome == "cleared":
            faction = faction_of(self.cid)
            system_id = self.con.get("system")
            control = U.controller(self.bot.db.influence(system_id)) if system_id in SYSTEMS else None
            politics = ""
            if faction:  # the squad's work shifts the balance of power in this system
                target, _ = U.triangle(faction)
                before = control
                crew = [x for x in (self.bot.db.get(uid) for uid in self.fighters) if x]
                sway = 1 + sum(U.perk(x, "influence_mult") for x in crew) / max(1, len(crew))  # Diplomacy: Envoy
                self.bot.db.add_influence(system_id, faction, self.con["ap"] * len(self.fighters) * sway)
                self.bot.db.add_influence(system_id, target, -self.con["ap"] * len(self.fighters) / 2 * sway)
                after = U.controller(self.bot.db.influence(system_id))
                politics = (f"\n⚖️ {FACTIONS[faction]['emoji']} {FACTIONS[faction]['short']} influence in "
                            f"{SYSTEMS[system_id]['name']} grows" + (f": **{FACTIONS[after]['name']} now controls the system!**"
                                                                      if after != before else "."))
            sp = cr = 0
            for uid in self.fighters:
                c = self.bot.db.get(uid)  # fresh copy: supplies may have changed during the run
                if not c:
                    continue
                sp = job_sp(c, self.cid, len(self.fighters), control)
                c.gain_sp(sp)
                cr = job_cr(c, self.cid, len(self.fighters))
                c.gold += cr
                from game import wardrobe as WARDROBE  # 👕 a rare piece of clothing, or its blueprint
                found = WARDROBE.roll(c, job_level(c, self.cid), random.Random())
                stand = U.work_for(c, faction, 0.3 + self.con["ap"] * 0.1) if faction else []
                story = self.cid in J.CHAPTERS and J.clear(c, self.cid)
                got_ship = story and J.number(self.cid) == len(J.CHAPTERS)
                self.bot.db.save(c)
                report[uid] = (f"🏛️ **Guild job complete: {name}!** You earned **+{sp:,} SP** (🧠 {c.sp:,} to spend "
                               "on the 🧠 Skill board)" + (f" and **{cr:,} Cr**." if cr else ".")
                               + ("\n" + " · ".join(stand) if stand else "") + politics
                               + (f"\n{found}" if found else ""))
                if got_ship:
                    self.story_done.append(uid)
                    report[uid] += "\n🛸 **The Rustwing is yours.** The Reach is open: check the 🌌 Star map."
                elif story:
                    report[uid] += (f"\n📡 **Chapter {J.number(self.cid)}/3 cleared.** Talk to 🚀 **Juno** at Port "
                                    "Calder for the next one.")
            lines = [f"🏛️ **Guild job complete: {name}!** Each crew member gets about **+{sp:,} SP**"
                     + (f" and **{cr:,} Cr**." if cr else ".") + politics,
                     radio(RADIO_WIN, wren=self.wren, ship=False)]
            if self.cid in J.CHAPTERS:
                lines[1] = f"📻 **Juno:** {JUNO_CHAPTERS[J.number(self.cid) - 1][2]}"
            color, banner, sub = discord.Color.gold(), "JOB DONE", f"+{sp:,} SP each"
        elif outcome == "retreat":
            lines = [f"🏳️ **Retreat.** The squad pulled out of {name} after fight {self.stage + 1}/{n}. No SP this time."]
            report = {uid: f"🏳️ **You retreated from {name}.** No SP this time." for uid in self.fighters}
            color, banner, sub = discord.Color.light_grey(), "RETREAT", f"Pulled out after fight {self.stage + 1}/{n}"
        else:
            lines = [f"💀 **Squad lost** at fight {self.stage + 1}/{n} ({self.con['stages'][self.stage]}). "
                     "Everyone wakes up in their clone.", radio(RADIO_LOSS, wren=self.wren, ship=False)]
            for uid in self.fighters:
                c = self.bot.db.get(uid)
                if not c:
                    continue
                lost, wreck = U.die(c, time.time(), pos=self.bot.db.clone_tower(c, time.time()), on_foot=True)
                if wreck:
                    self.bot.db.add_wreck(wreck)
                self.bot.db.save(c)
                report[uid] = f"💀 **{name} failed** at fight {self.stage + 1}/{n}.\n" + U.death_note(c, lost)
            color, banner, sub = discord.Color.red(), "SQUAD LOST", f"Wiped at fight {self.stage + 1}/{n}"
        battle.logs[self.message.id] = self.log
        view = nav_view(NavButton("home", label="Back to station", emoji="🛬", style=discord.ButtonStyle.success),
                        NavButton("log", str(self.message.id), label="Full contract log", emoji="📜"))
        if outcome == "retreat" or result is None:
            fighters = self.players
            hp, fx = [f.hp for f in fighters], [[dict(e) for e in f.effects] for f in fighters]
            rnd = 0
        else:
            fighters = result.fighters
            hp, fx, rnd = list(result.hp_after_round[-1]), result.effects_after_round[-1], result.rounds
            if outcome == "cleared" and self.cid == J.CHAPTERS[-1] and self.juno in fighters:
                hp[fighters.index(self.juno)] = 0  # Voss's last shot: Juno doesn't make it back
        await battle._frame(self.message, fighters, hp, fx, rnd, [], "\n".join(lines), color, view=view,
                            banner=banner, banner_sub=sub, title=f"{name.upper()}")
        if self.live:
            headline = "\n".join([lines[0]] + [ln for ln in lines if ln.startswith("📻")])
            body = rounds[-1] if outcome != "retreat" and rounds else []
            await self.live.finish(rnd, body, headline, color)
        return report


class ContractsCog(commands.Cog):
    def __init__(self, bot):
        self.bot = bot

    async def run_contract(self, message: discord.Message, member_ids: list[int], cid: str,
                           leader_id: int) -> dict[int, str]:
        chars = [c for c in (self.bot.db.get(uid) for uid in member_ids) if c]
        if not chars:
            await message.edit(content="The squad disbanded.", embed=None, attachments=[], view=None)
            return {}
        return await ContractRun(self, message, cid, leader_id, chars).play()


async def setup(bot):
    await bot.add_cog(ContractsCog(bot))
