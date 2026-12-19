"""/fight: open a squad lobby, then watch the battle play itself out as a picture that redraws each round."""
import asyncio
import io
import logging
import random
import time

import discord
from discord import app_commands
from discord.ext import commands

from cogs.common import NavButton, action, for_send, image_screen, nav_view, show
from game import livefight as LF
from game import beacon as BC
from game import colony as COL
from game import incursion as INC
from game import invasion as INV
from game import security as SEC
from game import quests as QUESTS
from game import crew as CREW
from game import universe as U
from game.combat import (FOOT_SQUAD, add_status, battle_steps, boss_group, event_sp, merc_lp, merc_sp, pick_enemies, run_battle, squad_rewards,
                         squad_share, Fighter, fx_snapshot)
from game.data import CONTRACTS, STATIONS
from game.render import render_battle, render_lobby
from game.story import RADIO_CONTACT, RADIO_LOSS, RADIO_WIN, radio

log = logging.getLogger(__name__)

LOBBY_SECONDS = 120  # 2 minutes for friends to join
AMBUSH_SECONDS = 30  # a distress call: short, and it launches by itself
AMBUSH_SECONDS = 20  # when pirates jump you: this long to try to warp off before the fight starts
MAX_PARTY = 4
ROUND_DELAY = 1.6  # pause after "Contact!" before the first turn
TURN_THINK = 1.2  # seconds showing whose turn it is, before revealing what they did
TURN_RESULT = 1.4  # seconds showing what happened, before the next fighter's turn
MAX_ANIMATED_ROUNDS = 15  # after this many, skip straight to the end
ORANGE = discord.Color.from_rgb(255, 170, 90)
ROOM_LINGER = 180  # seconds after a fight before its thread counts as free again (it stays open)
THREAD_KEEP = 10080  # minutes (a week) a fight thread stays open with no fights before Discord tidies it away
HOME_DELAY = 4  # seconds on the result screen before everyone is sent back to the port
KEEP_LOGS = 50  # finished battles whose full log can still be opened


def round_text(header: str, lines: list[str]) -> str:
    """The play-by-play shown above the battle picture, e.g. '⚔️ Round 2' and that round's actions."""
    body = [ln for ln in lines if not ln.startswith("**— Round")]
    return header + ("\n" + "\n".join(f"> {ln}" for ln in body) if body else "")


PLANET_NUMERALS = ["II", "III", "IV", "V", "VI", "VII"]
GROUND = ["the {station} lower decks", "the {station} cargo ring", "a mining colony on {system} {n}",
          "the ice fields of {system} {n}", "a research outpost on {system} {n} moon 1", "the ruins on {system} {n}"]


def split_rounds(log_lines: list[str]) -> list[list[str]]:
    """A fight's log, one list per round (each starting with its "— Round N —" header). Lines from before the
    first round (a Shade slipping into stealth as the fight opens) go into round 1, after its header."""
    before: list[str] = []
    rounds: list[list[str]] = []
    for line in log_lines:
        if line.startswith("**— Round"):
            rounds.append([line] + (before if not rounds else []))
        elif rounds:
            rounds[-1].append(line)
        else:
            before.append(line)
    return rounds or [before]


def ground_spot(c) -> str:
    """Where a merc contract on foot takes you: a station deck or a planet in this system."""
    st = U.station(c)
    rng = random.Random(f"{c.user_id}:{int(time.time() // 600)}")
    spots = GROUND if st else GROUND[2:]
    return rng.choice(spots).format(station=st["name"] if st else "", system=U.system(c)["name"],
                                    n=rng.choice(PLANET_NUMERALS))


class LobbyView(discord.ui.View):
    def __init__(self, cog: "BattleCog", leader: discord.abc.User, contract: str | None = None,
                 site: dict | None = None, seconds: int = LOBBY_SECONDS):
        super().__init__(timeout=None)  # the lobby keeps its own clock (start_timer): Discord's restarts on every press
        self.cog = cog
        self.leader = leader
        self.contract = contract  # a guild job id, or None for a merc contract
        self.site = site  # a combat site or anomaly out in space, or None
        self.members: list[int] = [leader.id]
        lc = cog.bot.db.get(leader.id)
        self.location = lc.location if lc else U.HOME  # squadmates must be in the same system...
        foot = (not site or site.get("foot")) and not (site or {}).get("landing")  # an invasion is fought on foot,
        # from its station; a landing (a Xeno colony's ground assault) is on foot too, but straight from your ship
        self.station = lc.docked if lc and foot else None  # ...and, for fights on foot, docked at the same station
        self.where = U.system(lc)["name"] if lc else "Teshra"
        self.spot = ground_spot(lc) if lc and not contract and not site else None  # where a merc job happens
        self.started = False
        self.message: discord.Message | None = None
        self.launch_at = int(time.time()) + seconds
        self.timer: asyncio.Task | None = None
        # The button press (or /fight) each member joined with, so the bot can bring them back to the
        # port when the fight ends. "edit" swaps their open menu back to the port; "send" posts a new
        # private port screen. Discord lets a bot use an interaction for 15 minutes.
        self.returns: dict[int, tuple[discord.Interaction, str]] = {}
        self.tried_escape = False
        self.party_note: str | None = None  # who came along from the leader's party, and who couldn't
        self.thread: discord.Thread | None = None  # the fight's private thread (see BattleCog.fight_room)
        self.remove_item(self.join)  # squads are parties now (👥 Party): fights start straight away
        if not (site and site.get("ambush")) or site.get("gank"):  # gankers: no slipping away first
            self.remove_item(self.warp_off)
            self.remove_item(self.start)

    def screen(self) -> dict:
        chars = [c for c in (self.cog.bot.db.get(uid) for uid in self.members) if c]
        if self.contract:
            con = CONTRACTS[self.contract]
            if con.get("story"):
                what = (f"📡 **Story mission: {con['name']}** · {self.where} · on foot, one fight, with 🚀 **Juno** "
                        "fighting beside the squad · pays **SP**.\n-# Everyone on this chapter of Juno's Last Run "
                        "moves on to the next one. A wipe counts as death: unspent SP is lost.\n")
            else:
                what = (f"🏛️ **Guild job: {con['name']}** · {self.where} · {len(con['stages'])} fights in a row · "
                        "pays **SP** (spend it on the 🧠 Skill board), more in a squad.\n"
                        "-# HP and status effects carry over between fights. Bring 🧪 supplies. "
                        "A wipe counts as death: unspent SP is lost.\n")
        elif self.site and self.site.get("ambush"):
            lc = self.cog.bot.db.get(self.leader.id)
            odds = U.escape_chance(lc, self.site) if lc else 0
            run = ("-# They've had you tackled for a while: no slipping away now. 💨 **Warp out** during the fight "
                   "if they're not scrambling you.\n" if self.site.get("gank") else
                   "-# The escape attempt failed: the fight is on.\n" if self.tried_escape else
                   f"-# {self.leader.display_name} can press 💨 **Warp off** to try to escape: **{odds:.0%}** chance "
                   "(small hulls, an afterburner, a warp accelerator and Navigation training help). Fail and the "
                   "fight starts at once.\n")
            what = (f"🚨 **{self.site['name']}!** {self.leader.display_name} got jumped in {self.where}. "
                    f"Pirates around level {self.site['level']}. Squadmates in the system can jump in to help. "
                    "Losing means losing your ship.\n" + run)
        elif self.site and self.site.get("landing"):
            what = (f"🪺 **{self.site['name']}** · {self.where} · on foot, down on the colony · enemies around "
                    f"**level {self.site['level']}** and the Brood Queen · pays **{self.site['bounty']:,} Cr each**, "
                    "SP, Xeno Tissue and a good chance of a Xeno exotic plan.\n-# Your HP, gear and skill board, not "
                    "your ship. A wipe counts as death on foot: unspent SP is lost, your ship is flown to your clone.\n")
        elif self.site and self.site.get("quest"):
            arc = QUESTS.ARCS[self.site["quest"]]
            n = self.site["quest_step"] + 1
            where = "on foot" if self.site.get("foot") else "ship against ship"
            what = (f"{arc['emoji']} **{arc['name']} ({n}/{len(arc['steps'])}): {self.site['name'][2:]}** · "
                    f"{self.where} · {where} · enemies around **level {self.site['level']}** · pays "
                    f"{'**SP**' if self.site.get('foot') else '**credits and LP**'} and moves the story on.\n"
                    + ("-# A wipe on foot counts as death: unspent SP is lost, your ship is flown to your clone.\n"
                       if self.site.get("foot") else "-# Losing means losing your ship.\n"))
        elif self.site and self.site.get("foot"):
            what = (f"🦠 **{self.site['name']}** · {STATIONS[self.site['station']]['name']} · on foot · enemies around "
                    f"**level {self.site['level']}** · pays **{self.site['bounty']:,} Cr each**, SP and Xeno Tissue.\n"
                    "-# Every squad that wins moves the station's liberation on, for everyone. A wipe counts as "
                    "death: unspent SP is lost.\n")
        elif self.site:
            lv = f" · enemy ships around **level {self.site['level']}**" if self.site.get("level") else ""
            what = (f"🚀 **{self.site['name']}** · {self.where}{lv} · pays **×{self.site.get('pay', 1):g} "
                    "credits and LP** plus salvage.\n-# Ship against ship: your ship is the fighter (hull, fitted "
                    "modules and 🚀 License board; your level and gear stay on foot). Each pilot's 🛸 Hangar shows "
                    "their ship's rating. LP buys the 🚀 License board.\n")
        else:
            lc = self.cog.bot.db.get(self.leader.id)
            danger = ""
            if lc and U.band_pay(U.system(lc)) > 1:  # low/null-sec: tougher enemies, better pay
                here = U.system(lc)
                lv = max([c.level for c in chars] + [U.danger_floor(here)])
                danger = f" · enemies **level {lv}+** · pays **×{U.band_pay(here):g}** ({U.sec_band(here)}-sec)"
            what = (f"🪖 **Merc contract** · {self.spot} · on foot, one fight{danger} · pays **credits and SP**.\n"
                    "-# Ground missions: no ships, just you, your gear and your skill board. "
                    "Spend SP on the 🧠 Skill board: every SP spent there also raises your level.\n")
        what += ("-# Parties pay more: each player gets ×1 solo, ×1.25 in a pair, ×1.5 in a trio, ×1.75 in a party "
                 "of 4. " + ("Flying together makes the fight easier: each extra ship brings fewer enemies."
                             if self.site else "Enemies get tougher too.") + "\n")
        names = ", ".join(c.name for c in chars)
        text = what + f"⚔️ **Squad:** {names} ({len(self.members)}/{MAX_PARTY})."
        if self.party_note:
            text += "\n" + self.party_note
        if self.site and self.site.get("ambush") and not self.started:
            text += f" Fight starts <t:{self.launch_at}:R>, or when {self.leader.display_name} presses **Fight now**."
        return image_screen(render_lobby(chars, MAX_PARTY), self, text=text, color=ORANGE, filename="lobby.png")

    def not_here(self, c) -> str | None:
        """Why this pilot can't be part of the squad from where they are now, or None."""
        busy = U.busy_reason(c)
        if busy:
            return busy
        if c.location != self.location:
            return f"This squad is in **{self.where}**. You're in **{U.system(c)['name']}**: fly there first."
        if self.site and (not self.site.get("foot") or self.site.get("landing")):  # in space, from your ship
            if c.docked:
                return f"This is a ship fight out in space in **{self.where}**: undock to join."
            if not U.active_ship(c):
                return "This is a ship fight: you need a ship."
        elif c.docked != self.station:
            name = STATIONS[self.station]["name"] if self.station in STATIONS else "the squad's station"
            return f"This squad is fighting on foot from **{name}**: dock there to join."
        return None

    @discord.ui.button(label="Join", style=discord.ButtonStyle.primary, emoji="🙋")
    async def join(self, interaction: discord.Interaction, button: discord.ui.Button):
        uid = interaction.user.id
        joiner = self.cog.bot.db.get(uid)
        if not joiner:
            return await interaction.response.send_message("Make a character first: press **Play**.", ephemeral=True)
        if uid not in self.members:
            why = self.not_here(joiner)
            if why:
                return await interaction.response.send_message(f"❌ {why}", ephemeral=True)
        if uid in self.members:
            return await interaction.response.send_message("You're already in this squad.", ephemeral=True)
        if uid in self.cog.busy:
            return await interaction.response.send_message("You're already in another battle.", ephemeral=True)
        if len(self.members) >= MAX_PARTY:
            return await interaction.response.send_message("The squad is full.", ephemeral=True)
        self.members.append(uid)
        self.cog.busy.add(uid)
        self.returns[uid] = (interaction, "send")
        await show(interaction, lambda: self.screen())

    @discord.ui.button(label="Fight now", style=discord.ButtonStyle.success, emoji="⚔️")
    async def start(self, interaction: discord.Interaction, button: discord.ui.Button):
        if interaction.user.id != self.leader.id:
            return await interaction.response.send_message("Only the squad leader can launch.", ephemeral=True)
        await interaction.response.defer()
        await self.begin()

    @discord.ui.button(label="Warp off", style=discord.ButtonStyle.secondary, emoji="💨")
    async def warp_off(self, interaction: discord.Interaction, button: discord.ui.Button):
        if interaction.user.id != self.leader.id:
            return await interaction.response.send_message("Only the pilot who got jumped can try to warp off.",
                                                           ephemeral=True)
        if self.started or self.tried_escape:
            return await interaction.response.send_message("Too late to run.", ephemeral=True)
        self.tried_escape = True
        c = self.cog.bot.db.get(self.leader.id)
        ok, msg = U.warp_off(c, self.site, random.Random()) if c else (False, "No character.")
        if not ok:
            self.remove_item(self.warp_off)
            await interaction.response.defer()
            try:
                await self.say(msg)
            except discord.HTTPException:
                pass
            return await self.begin()
        self.cog.bot.db.save(c)
        self.started = True
        self.stop()
        if self.timer:
            self.timer.cancel()
        for uid in self.members:
            self.cog.busy.discard(uid)
        await interaction.response.edit_message(content=None, embed=discord.Embed(
            description=f"💨 **{self.leader.display_name} got away.** The pirates are left holding nothing.",
            color=discord.Color.from_rgb(120, 200, 255)), attachments=[], view=None)
        asyncio.create_task(self.cog.close_room(self))
        try:
            await interaction.followup.send(msg + " Press **Play** to carry on.", ephemeral=True)
        except discord.HTTPException:
            pass

    async def say(self, text: str) -> None:
        """A line under the fight, where its pilots (and only they) see it."""
        room = self.cog.rooms.get(self.message.id) if self.message else None
        if isinstance(room, OnlyYou):
            await room.send(text)
        else:
            await self.message.reply(text, allowed_mentions=discord.AllowedMentions.none())

    def start_timer(self) -> None:
        """Launch at launch_at, whatever happens on the lobby meanwhile."""
        self.timer = asyncio.create_task(self._auto_launch())

    async def _auto_launch(self):
        await asyncio.sleep(max(0.0, self.launch_at - time.time()))
        await self.begin()

    async def begin(self):
        if self.started:
            return
        self.started = True
        self.stop()
        report: dict[int, str] = {}
        left = []  # squadmates who wandered off (or started something else) before launch stay behind
        for uid in list(self.members[1:]):
            c = self.cog.bot.db.get(uid)
            why = self.not_here(c) if c else "no character"
            if why:
                self.members.remove(uid)
                self.cog.busy.discard(uid)
                self.returns.pop(uid, None)
                left.append(f"<@{uid}>")
        if left and self.message:
            try:
                await self.say(f"👋 {', '.join(left)} left the squad before launch (no longer where the "
                               "fight is, or busy with something else).")
            except discord.HTTPException:
                pass
        fid = self.message.id if self.message else None
        if fid:  # 🌐 the website can follow this fight live
            from game.data import CONTRACTS
            title = (self.site or {}).get("name") or CONTRACTS.get(self.contract or "", {}).get("name") or "Merc contract"
            LF.open_feed(fid, self.members, title, ship=bool(self.site and not self.site.get("foot")))
        crashed = None
        try:
            if self.contract:
                ops = self.cog.bot.get_cog("ContractsCog")
                report = await ops.run_contract(self.message, self.members, self.contract, self.leader.id)
            else:
                report = await self.cog.play_battle(self.message, self.members, self.site)
        except Exception:
            # Never fail silently: say so in the channel (the full error goes to bot.log).
            log.exception("Battle crashed (members %s, contract %s, site %s)", self.members, self.contract,
                          (self.site or {}).get("id"))
            report = {}
            crashed = "That fight hit a bug and was called off. Nobody lost anything."
            if self.message:
                try:
                    await self.say("⚠️ That fight hit a bug and was called off. Nobody lost anything: "
                                   "open a new lobby to try again. (The error is in the bot's log.)")
                except discord.HTTPException:
                    pass
        finally:
            for uid in self.members:
                self.cog.busy.discard(uid)
            asyncio.create_task(self.cog.close_room(self))
            if fid:
                LF.finish(fid, report, crashed)
        if report:
            await self.cog.send_home(self.returns, report)


class OnlyYou:
    """Where a fight goes when the bot can't open a private thread: messages only the pilot who started it can see
    (Discord's "only you can see this"), never the shared channel."""
    mention = "your own screen (only you can see it)"

    def __init__(self, interaction: discord.Interaction):
        self.interaction = interaction

    async def send(self, content=None, **kw):
        kw.pop("allowed_mentions", None)
        return await self.interaction.followup.send(content, ephemeral=True, wait=True, **kw)


class LiveLog:
    """The live battle log: a second message under the battle picture showing only the current round.

    It is a fixed-size window (always WINDOW lines tall), so the picture above never gets pushed up the
    channel. Earlier rounds aren't lost: the 📜 Full battle log button shows the whole fight.
    If the bot can't post it (e.g. missing Embed Links), battles go on without it.
    """
    WINDOW = 14  # lines of text in the window
    BLANK = "⠀"  # an invisible character: Discord drops plain empty lines at the end

    def __init__(self, channel, first_line: str):
        self.channel = channel
        self.title = "📜 Live battle log"
        self.lines: list[str] = [first_line]
        self.message: discord.Message | None = None

    def _embed(self, color=ORANGE, footer: str | None = None) -> discord.Embed:
        lines = "\n".join(self.lines).split("\n")  # count lines that contain line breaks properly
        if len(lines) > self.WINDOW:  # a very busy round: keep its newest lines
            lines = ["*…*"] + lines[-(self.WINDOW - 1):]
        lines += [self.BLANK] * (self.WINDOW - len(lines))
        e = discord.Embed(title=self.title, description="\n".join(lines), color=color)
        e.set_footer(text=footer or "Earlier rounds: 📜 Full battle log, on the picture when the fight ends")
        return e

    async def start(self):
        try:
            self.message = await self.channel.send(embed=self._embed())
        except discord.HTTPException:
            self.message = None

    async def show_round(self, number: int, round_lines: list[str], note: str | None = None):
        self.title = f"📜 Round {number}"
        self.lines = ([note] if note else []) + [ln for ln in round_lines if not ln.startswith("**— Round")]
        await self._edit(self._embed())

    async def finish(self, number: int, round_lines: list[str], result_line: str, color, note: str | None = None):
        self.title = f"📜 Final round ({number})"
        body = [ln for ln in round_lines if not ln.startswith("**— Round")]
        self.lines = ([note] if note else []) + body[-(self.WINDOW - 4):] + [self.BLANK, result_line]
        await self._edit(self._embed(color=color, footer="Press 📜 Full battle log above to see every round"))

    async def _edit(self, embed: discord.Embed):
        if self.message:
            try:
                await self.message.edit(embed=embed)
            except discord.HTTPException:
                pass


@action("log")
async def _full_log(interaction: discord.Interaction, message_id: str):
    """Privately show the whole fight, round by round."""
    log = interaction.client.get_cog("BattleCog").logs.get(int(message_id or 0))
    if not log:
        return await interaction.response.send_message(
            "That battle's log is no longer available (logs are kept until the bot restarts).", ephemeral=True)
    text = "\n".join(log)
    if len(text) <= 3900:
        e = discord.Embed(title="📜 Battle log", description=text, color=ORANGE)
        return await interaction.response.send_message(embed=e, ephemeral=True)
    # Too long for one message: show the end, and attach the whole thing as a text file.
    tail = text[-3800:]
    tail = tail[tail.index("\n") + 1:]
    e = discord.Embed(title="📜 Battle log (last rounds)", description="…\n" + tail, color=ORANGE)
    plain = text.replace("**", "").replace("*", "")
    f = discord.File(io.BytesIO(plain.encode("utf-8")), filename="battle_log.txt")
    await interaction.response.send_message("The full fight is in the attached file.", embed=e, file=f, ephemeral=True)


@action("home")
async def _home(interaction: discord.Interaction, arg: str):
    """Under the final battle picture: open your own private port screen (the battle message stays as is)."""
    from cogs.menu import hub_screen  # imported here to avoid a circular import
    await show(interaction, lambda: hub_screen(interaction.client, interaction.user), new=True)


@action("again")
async def _again(interaction: discord.Interaction, arg: str):
    """Under the final battle picture: anyone can start the next mission from here."""
    await interaction.response.defer(ephemeral=True, thinking=True)  # drawing the lobby can take a few seconds
    ok, msg = await interaction.client.get_cog("BattleCog").open_lobby(interaction.channel, interaction.user, interaction)
    await interaction.followup.send(f"⚔️ The next fight is on in {msg}." if ok else f"❌ {msg}", ephemeral=True)


class Busy:
    """Players in a lobby or a fight right now (they can't fly off or start something else). A set, except a mark
    left behind by a fight that broke without releasing it expires after STALE seconds, so nobody is stuck."""
    STALE = 15 * 60  # the longest fights (incursion waves, colony queens) finish well inside this

    def __init__(self):
        self._at: dict[int, float] = {}

    def add(self, uid: int) -> None:
        self._at[uid] = time.time()

    def discard(self, uid: int) -> None:
        self._at.pop(uid, None)

    def __contains__(self, uid) -> bool:
        t = self._at.get(uid)
        if t is None:
            return False
        if time.time() - t > self.STALE:
            log.warning("Releasing a stale fight lock for %s", uid)
            self._at.pop(uid, None)
            return False
        return True

    def __iter__(self):
        return iter([u for u in list(self._at) if u in self])

    def __len__(self) -> int:
        return len(list(iter(self)))


class BattleCog(commands.Cog):
    def __init__(self, bot):
        self.bot = bot
        self.busy = Busy()  # players currently in a lobby or battle
        self.in_use: dict[int, int] = {}  # fight thread id -> fights running in it (don't archive it under them)
        self.rooms: dict[int, OnlyYou] = {}  # fight message id -> its only-you room (no private thread possible)
        self.logs: dict[int, list[str]] = {}  # battle message id -> full log, for the "Full log" button
        self.orders: dict[int, dict[int, set[str]]] = {}  # battle message id -> pilot -> orders for the next round

    @app_commands.command(name="fight", description="Start a battle (your party comes along)")
    async def fight(self, interaction: discord.Interaction):
        await interaction.response.defer(ephemeral=True, thinking=True)  # drawing the lobby can take a few seconds
        ok, msg = await self.open_lobby(interaction.channel, interaction.user, interaction)
        await interaction.followup.send(f"⚔️ The fight is on in {msg}." if ok else f"❌ {msg}", ephemeral=True)

    async def open_lobby(self, channel, user: discord.abc.User, interaction: discord.Interaction | None = None,
                         menu: bool = False, contract: str | None = None, site: dict | None = None,
                         seconds: int = LOBBY_SECONDS) -> tuple[bool, str]:
        """Start a fight in its own private thread (only the pilots in it see it). Used by /fight and the Deploy
        buttons. Returns (ok, where it is: a thread mention or "the channel") or (False, why not).

        interaction: how the leader opened it, so they can be brought back to the port afterwards.
        menu=True means it came from their private menu, which then turns back into the port.
        """
        if interaction and not interaction.response.is_done():  # answer Discord now: posting the lobby takes a while
            if menu:
                await interaction.response.defer()
            else:
                await interaction.response.defer(ephemeral=True, thinking=True)
        leader = self.bot.db.get(user.id)
        if not leader:
            return False, "Make a character first. Press Play, then Create Character."
        if not contract and not site and not U.has_service(leader, "merc"):
            return False, ("Merc contracts are posted on station boards. Dock at a station with a merc board, "
                           "or engage a combat site out in space.")
        if not (site and site.get("ambush")):  # an ambush happens whatever you were doing
            busy = U.busy_reason(leader)
            if busy:
                return False, busy
            if (not site or site.get("foot")) and not (site or {}).get("landing") and not leader.docked:
                return False, "Fights on foot start from a station: dock first."
        if user.id in self.busy:
            return False, "You're already in a battle."
        if channel is None:
            return False, "Battles need a server channel."
        self.busy.add(user.id)
        view = LobbyView(self, user, contract, site, seconds)
        if interaction:
            view.returns[user.id] = (interaction, "edit" if menu else "send")
        view.party_note = self.pull_party(view, leader)
        need = (site or {}).get("min_party", 1)
        if len(view.members) < need:  # a fight for a party (Xeno incursions, beacon bosses)
            for uid in view.members:
                self.busy.discard(uid)
            return False, (f"**{site['name']}** needs a party of **{need}+** pilots here with you "
                           f"({len(view.members)} now). Invite players from 👥 **Party**: they fly to you and join.")
        try:
            room = await self.fight_room(channel, view, leader, interaction)
        except Exception:
            log.exception("Couldn't open a fight room for %s", user.id)
            for uid in view.members:
                self.busy.discard(uid)
            return False, "Something went wrong opening the fight. Try again."
        try:
            screen = view.screen()
            screen["files"] = screen.pop("attachments")
            view.message = await room.send(**{k: v for k, v in screen.items() if v is not None},
                                              allowed_mentions=discord.AllowedMentions(users=True, roles=False,
                                                                                      everyone=False))
            if isinstance(room, OnlyYou):
                self.rooms[view.message.id] = room
        except Exception as ex:
            if not isinstance(ex, discord.HTTPException):
                log.exception("Couldn't post a fight for %s", user.id)
            for uid in view.members:
                self.busy.discard(uid)
            await self.close_room(view, 0)
            return False, "I can't post in this channel. Check my permissions (Send Messages, Attach Files)."
        if site and site.get("ambush") and not site.get("gank"):  # a few seconds to try to warp off (gankers
            # have been sitting on a tackled rig: you chose when to fight, so it starts now)
            view.launch_at = int(time.time()) + AMBUSH_SECONDS
            view.start_timer()
        else:  # no lobby: the fight starts now, with whoever from your party has caught up
            view.timer = asyncio.create_task(view.begin())
        return True, room.mention if (view.thread or isinstance(room, OnlyYou)) else "the channel"

    async def fight_room(self, channel, view: "LobbyView", leader,
                         interaction: discord.Interaction | None = None) -> discord.abc.Messageable:
        """Where a fight plays out: the leader's own private fight thread, holding only the pilots in it, so nobody
        else in the server gets a post or an alert for every fight in the universe. Each pilot has ONE such thread
        per channel, reused fight after fight (it stays open between fights), instead of a new
        thread every time. If the bot can't make private threads there (it needs Create Private Threads and Send
        Messages in Threads), the fight goes to the leader's own screen only."""
        base = channel.parent if isinstance(channel, discord.Thread) else channel  # "Deploy again" from a fight
        if not isinstance(base, discord.TextChannel):
            return OnlyYou(interaction) if interaction else channel
        thread = await self._own_thread(base, leader)
        if thread is None:
            try:
                thread = await base.create_thread(name=f"⚔️ {leader.name}'s fights"[:100],
                                                  type=discord.ChannelType.private_thread, invitable=False,
                                                  auto_archive_duration=THREAD_KEEP)
            except (discord.HTTPException, AttributeError):
                log.warning("Couldn't open a private fight thread in #%s (give the bot Create Private Threads and "
                            "Send Messages in Threads): the fight goes to its leader's screen only", base)
                return OnlyYou(interaction) if interaction else channel
            self._remember_thread(leader.user_id, base.id, thread.id)
        view.thread = thread
        self.in_use[thread.id] = self.in_use.get(thread.id, 0) + 1
        for uid in view.members:
            try:
                await thread.add_user(discord.Object(uid))
            except discord.HTTPException:
                log.info("Couldn't add %s to fight thread %s", uid, thread.id)
        return thread

    async def _own_thread(self, base: discord.TextChannel, leader) -> discord.Thread | None:
        """The leader's fight thread in this channel from earlier fights, opened again; None if there isn't one."""
        tid = (leader.flags.get("fight_rooms") or {}).get(str(base.id))
        if not tid:
            return None
        thread = None
        guild = getattr(base, "guild", None)
        if guild is not None:
            thread = guild.get_thread(tid)
        if thread is None:
            try:
                thread = await self.bot.fetch_channel(tid)
            except (discord.HTTPException, AttributeError):
                return None
        if not isinstance(thread, discord.Thread):
            return None
        if thread.archived or getattr(thread, "auto_archive_duration", THREAD_KEEP) != THREAD_KEEP:
            try:  # threads from before stay open longer now, too
                await thread.edit(archived=False, auto_archive_duration=THREAD_KEEP)
            except discord.HTTPException:
                if thread.archived:
                    return None
        return thread

    def _remember_thread(self, user_id: int, channel_id: int, thread_id: int) -> None:
        c = self.bot.db.get(user_id)
        if c:
            c.flags.setdefault("fight_rooms", {})[str(channel_id)] = thread_id
            self.bot.db.save(c)

    async def close_room(self, view: "LobbyView", delay: float = ROOM_LINGER) -> None:
        """A fight in this thread is over. The thread stays open, with its pilots still in it, so the next fight
        lands in the same place (no thread vanishing and reappearing every time)."""
        thread = getattr(view, "thread", None)
        if not thread:
            return
        self.in_use[thread.id] = max(0, self.in_use.get(thread.id, 1) - 1)

    def pilot_orders(self, message_id: int, chars: list, site: dict):
        """The between-rounds hook for a ship fight, and the heat each pilot used (filled in as the fight goes).
        Pilots' button presses land in self.orders[message_id]; the hook carries them out before the next round:
        🔥 overheat (a strong buff for 2 turns, wears the modules: MAX_HEAT and they need a station repair) and
        💨 warp out (blocked while tacklers' scram points beat your stabilizers, otherwise your escape chance)."""
        self.orders[message_id] = {}
        info = {}
        for c in chars:
            ship = U.active_ship(c)
            info[c.user_id] = {"heat": U.heat(ship), "stab": U.warp_stability(ship),
                               "chance": U.escape_chance(c, dict(site, name=site.get("name", "")))}
        used: dict[int, int] = {}

        def hook(rnd, everyone, log, rng):
            orders = self.orders.get(message_id) or {}
            if not orders:
                return
            scram = U.scram_points(f.enemy_id for f in everyone if f.side == "enemies" and f.alive)
            for f in everyone:
                if f.side != "players" or not f.alive or f.user_id not in orders:
                    continue
                want, me = orders.pop(f.user_id), info.get(f.user_id)
                if not me:
                    continue
                if "heat" in want:
                    worn = me["heat"] + used.get(f.user_id, 0)
                    if worn >= U.MAX_HEAT:
                        log.append(f"🔥 **{f.name}** can't overheat: the modules are burnt out "
                                   f"({U.MAX_HEAT}/{U.MAX_HEAT}). Repair them at a station's Hangar.")
                    else:
                        used[f.user_id] = used.get(f.user_id, 0) + 1
                        add_status(None, f, "overheated")
                        log.append(f"🔥 **{f.name}** overheats the modules: +30% damage and +25% SPD for 2 turns "
                                   f"(wear {worn + 1}/{U.MAX_HEAT}).")
                if "warp" in want:
                    if scram > me["stab"]:
                        log.append(f"🔒 **{f.name}** tries to warp out: **scrambled** ({scram} point"
                                   f"{'s' if scram > 1 else ''} on you, {me['stab']} stabilized). Kill the tackler "
                                   "or fit a Warp Core Stabilizer.")
                    elif rng.random() < me["chance"]:
                        f.fled = True
                        log.append(f"💨 **{f.name}** aligns and **warps out** ({me['chance']:.0%} chance)!")
                    else:
                        log.append(f"💨 **{f.name}** tries to align and warp out, but they're still on grid "
                                   f"({me['chance']:.0%} chance). Try again next round.")
        return hook, used

    def pull_party(self, view: LobbyView, leader) -> str | None:
        """Bring the leader's party members who have caught up into this fight: they dock at the leader's station
        (on foot) or warp to the leader's site (ship fights). Returns a note on who came and who didn't."""
        from game import party as PARTY  # imported here: party is small, but keep battle's imports lean
        now = time.time()
        came, missed = [], []
        foot = (not view.site or view.site.get("foot")) and not (view.site or {}).get("landing")
        for uid in PARTY.followers(leader.user_id, now)[:MAX_PARTY - 1]:
            m = self.bot.db.get(uid)
            if not m:
                continue
            if m.transit:
                U.transit_tick(m, now)
            why = "in another fight" if uid in self.busy else PARTY.catch_up(m, leader, foot)
            if why:
                missed.append(f"{m.name} ({why})")
                continue
            self.bot.db.save(m)
            view.members.append(uid)
            self.busy.add(uid)
            came.append(m.name)
        parts = []
        if came:
            parts.append(f"👥 From the party: {', '.join(came)}.")
        if missed:
            parts.append(f"-# Not this time: {', '.join(missed)}.")
        return " ".join(parts) or None

    async def _frame(self, message, fighters, hp, effects, round_no, lines, text, color, view=None, banner=None,
                     banner_sub=None, title=None, active=None, labels=("SQUAD", "HOSTILES")):
        # Drawing takes a moment, so do it off the event loop to keep the bot responsive.
        png = await asyncio.to_thread(render_battle, fighters, hp, effects, round_no, lines, banner, banner_sub,
                                      title, active, labels)
        await message.edit(**image_screen(png, view, text=text, color=color, filename="battle.png"))

    async def animate_fight(self, message, live: "LiveLog | None", players: list[Fighter], enemies: list[Fighter],
                            contact: str, stage: str | None = None, wren: bool = False,
                            duel: bool = False, danger: bool = False, before_round=None,
                            controls: discord.ui.View | None = None):
        """Work out a fight, then replay it round by round on the battle picture and in the live log.

        Fighters keep whatever HP and effects they come in with (city contracts carry them between stages).
        live: the live log message to reuse, or None to post a new one under the picture.
        stage: e.g. "STAGE 2/4", shown with the round number. Returns (result, rounds, live).
        before_round and controls: ship fights pilots can step into (see play_battle): the engine runs a round at a
        time, the battle picture carries the controls, and orders given during a round apply before the next one.
        """
        start_hp = [f.hp for f in players + enemies]
        start_fx = [fx_snapshot(f) for f in players + enemies]
        fighters = players + enemies
        steps = battle_steps(players, enemies, before_round=before_round)

        def heading(n: int) -> str | None:
            if not stage:
                return None
            return f"{stage} · ROUND {n}" if n else f"{stage} · ENGAGING"

        foes = ", ".join(f.name for f in enemies)
        labels = (players[0].name.upper()[:16], enemies[0].name.upper()[:16]) if duel else ("SQUAD", "HOSTILES")
        if duel:
            chatter = "-# Practice fight: nobody dies, nothing is lost, nobody gets paid."
            opener = f"⚔️ {players[0].name} vs {enemies[0].name}"
            first = f"⚔️ **Duel!** {players[0].name} vs {enemies[0].name}"
        else:
            chatter = radio(RADIO_CONTACT, wren=wren, ship=bool(players and players[0].layers), danger=danger)
            opener = f"🚨 Hostiles detected: {foes}"
            first = f"🚨 **{contact}** Hostiles incoming: {foes}"
        hint = ("\n-# 🔥 **Overheat** for more damage and speed (wears your modules) · 💨 **Warp out** to try to "
                "escape. Orders take effect at the start of the next round." if controls else "")
        LF.roster(message.id, fighters, start_hp, start_fx, stage, labels)
        await self._frame(message, fighters, start_hp, start_fx, 0, [], f"{first}\n{chatter}{hint}", ORANGE,
                          title=heading(0), labels=labels, view=controls)
        if live is None:
            live = LiveLog(self.rooms.get(message.id) or message.channel, opener)
            live.lines.append(chatter)
            await live.start()
        else:
            live.title = f"📜 {stage.title()}: contact" if stage else "📜 Contact"
            live.lines = [opener, chatter]
            await live._edit(live._embed())
        await asyncio.sleep(ROUND_DELAY)
        # Replay turn by turn: first show whose turn it is, pause, then show what they did (and the new HP).
        prefix = f"{stage.title()} · " if stage else ""
        hp, fx = start_hp, start_fx
        this_round: list[str] = []
        current = 0
        while True:
            try:
                new_turns = next(steps)
            except StopIteration as done:
                result = done.value
                break
            for turn in new_turns:
                if turn.round > MAX_ANIMATED_ROUNDS:
                    break
                if turn.round != current:
                    current, this_round = turn.round, []
                actor = fighters[turn.actor]
                view = controls if controls and any(f.alive for f in players) else None
                await self._frame(message, fighters, hp, fx, turn.round, [],
                                  f"### ⚔️ {prefix}Round {turn.round}\n⏳ **{actor.name}**'s turn…", ORANGE,
                                  title=heading(turn.round), active=turn.actor, labels=labels, view=view)
                await asyncio.sleep(TURN_THINK)
                hp, fx = turn.hp, turn.effects
                LF.frame(message.id, turn)
                this_round += turn.lines
                await self._frame(message, fighters, hp, fx, turn.round, [],
                                  f"### ⚔️ {prefix}Round {turn.round}\n" + "\n".join(f"> {ln}" for ln in turn.lines),
                                  ORANGE, title=heading(turn.round), active=turn.actor, labels=labels, view=view)
                await live.show_round(turn.round, this_round)
                await asyncio.sleep(TURN_RESULT)
        rounds = split_rounds(result.log)
        return result, rounds, live

    async def ambush(self, interaction: discord.Interaction, site: dict) -> str:
        """Pirates jumped this player: post a short distress lobby that launches by itself. Returns a note."""
        ok, msg = await self.open_lobby(interaction.channel, interaction.user, interaction, menu=True, site=site,
                                        seconds=AMBUSH_SECONDS)
        if ok and site.get("gank"):
            return f"⚔️ **{site['name']}:** the fight is on in {msg}, with any party members in the system."
        if ok:
            return (f"🚨 **{site['name']}!** The fight is in {msg} and starts in {AMBUSH_SECONDS} seconds: "
                    "press 💨 **Warp off** there to try to escape.")
        return f"🚨 **{site['name']}!** but you slipped away ({msg})"

    async def play_battle(self, message: discord.Message, member_ids: list[int],
                          site: dict | None = None) -> dict[int, str]:
        """Play the fight out in its thread (or the channel). Returns a short result note for each player, for the port screen."""
        chars = [self.bot.db.get(uid) for uid in member_ids]
        chars = [c for c in chars if c]  # someone may have deleted their character mid-lobby
        if not chars:
            await message.edit(content="The squad disbanded.", embed=None, attachments=[], view=None)
            return {}
        in_ship = site is not None and not site.get("foot")  # sites are ship fights; merc jobs and invasions on foot
        players = [Fighter.from_character(c, in_ship) for c in chars]
        crew = [] if in_ship else CREW.fill(chars, MAX_PARTY - len(chars))  # 🧑‍🤝‍🧑 sidekicks fill empty slots on foot
        players += crew
        crew_boost = CREW.boost(crew, sum(c.level for c in chars) / len(chars))  # and the hostiles get a bit tougher
        if in_ship:  # a damaged hull goes into the fight damaged
            for f, c in zip(players, chars):
                f.set_integrity(U.hull_integrity(U.active_ship(c)))
        here = U.system(chars[0])
        floor = max(U.danger_floor(here), (site or {}).get("level", 0))  # low/null-sec, wormholes and sites: at least this tough
        # In space the danger is the site's own level (missions, anomalies, sites, ambushes), never your character's
        # level or your ship: a battleship stomps a level 1 mission. On foot it's your level, at least the floor.
        if in_ship:
            levels = [max(site.get("level") or 1, U.danger_floor(here))] * len(chars)  # low/null/wormholes: never below the floor
        else:
            levels = [max(c.level, floor) for c in chars]
        avg_level = sum(levels) / len(levels)
        rng = random.Random()
        pool = U.ship_enemy_pool(here, site, avg_level) if in_ship else (site or {}).get("enemies") or here.get("enemies")
        if site and site.get("boss"):
            enemies = boss_group(site["boss"], pool, levels, rng, site.get("level", 0),
                                 site.get("toughness", 1.0) * crew_boost,
                                 site.get("escort_from", 3), site.get("guards", 0))
        else:
            enemies = pick_enemies(avg_level, len(chars), rng, levels, pool_ids=pool,
                                   squad_bonus=U.SHIP_SQUAD if in_ship else FOOT_SQUAD,
                                   budget_scale=(U.ship_squad_budget(len(chars)) if in_ship
                                                 else (site or {}).get("budget", 1.0)),
                                   toughness=(site or {}).get("toughness", 1.0) * crew_boost,
                                   even=not in_ship)
        wren = bool(chars[0].flags.get("rustwing"))

        # Fight round by round. In a ship fight the pilots can step in between rounds (🔥 Overheat, 💨 Warp out).
        danger = U.in_wormhole(chars[0]) or here.get("sec", 1.0) < 0.5  # lowsec, nullsec and wormholes
        hook, controls, heat_used = None, None, {}
        if in_ship:
            hook, heat_used = self.pilot_orders(message.id, chars, site or {})
            controls = nav_view(
                NavButton("fight_heat", str(message.id), label="Overheat", emoji="🔥", style=discord.ButtonStyle.danger),
                NavButton("fight_warp", str(message.id), label="Warp out", emoji="💨"))
        try:
            result, rounds, live = await self.animate_fight(message, None, players, enemies, "Contact!", wren=wren,
                                                            danger=danger, before_round=hook, controls=controls)
        finally:
            self.orders.pop(message.id, None)
        for c in chars:  # overheating wears the modules until a station repair
            if heat_used.get(c.user_id):
                fresh = self.bot.db.get(c.user_id) or c
                ship = U.active_ship(fresh)
                if ship:
                    ship["heat"] = min(U.MAX_HEAT, U.heat(ship) + heat_used[c.user_id])
                    self.bot.db.save(fresh)

        end_hp = {f.user_id: (f.integrity() if in_ship else hp / max(1, f.max_hp))
                  for f, hp in zip(result.fighters, result.hp_after_round[-1]) if f.user_id}

        def hull_after(c) -> str:  # ship fights leave their mark on the hull
            if not in_ship or c.user_id not in end_hp:
                return ""
            U.set_hull(c, end_hp[c.user_id])
            hull = U.hull_integrity(U.active_ship(c))
            return f" 🛡️ Hull **{hull:.0%}**" + (": repair it at a station's 🛸 Hangar." if hull < 1 else ".")

        fled = {f.user_id for f in result.fighters if f.user_id and f.fled}
        escaped: dict[int, str] = {}
        for c in [c for c in chars if c.user_id in fled]:  # warped out: ship and cargo safe, no pay
            c = self.bot.db.get(c.user_id) or c
            hull = hull_after(c)
            self.bot.db.save(c)
            escaped[c.user_id] = f"💨 **You warped out** of the fight. Your ship and cargo are safe; no pay.{hull}"
        chars = [c for c in chars if c.user_id not in fled]

        if not chars:  # everyone got away
            lines = ["💨 **Everyone warped out.** The hostiles hold the field."]
            color, banner, sub = discord.Color.from_rgb(120, 200, 255), "ESCAPED", "Warped out"
            report = {}
        elif result.winner == "players":
            _, gold = squad_rewards(enemies, len(chars), avg_level)
            if in_ship:  # ship bounties scale with the fight's level, so they cover repairs and then some
                gold = U.ship_bounty(avg_level) * squad_share(len(chars)) * rng.uniform(0.85, 1.15)
            pay = site.get("pay", 1.0) if site else 1.0
            if not (site and site.get("banded")):  # low-sec ×2, null-sec ×3, wormholes ×3
                pay *= U.band_pay(here)
            gold = round(gold * pay)
            if in_ship:
                pts, unit = merc_lp(len(chars), pay, avg_level), "LP"
            elif site and (site.get("invasion") or site.get("colony_stage") == "ground"
                           or site.get("quest")):  # one-time events
                pts, unit = event_sp(avg_level, len(chars), U.band_pay(here)), "SP"
            else:
                pts, unit = merc_sp(avg_level, len(chars), pay), "SP"
            bonus = f" (squad of {len(chars)}: ×{squad_share(len(chars)):g} pay each)" if len(chars) > 1 else ""
            lines = [f"🏆 **Contract complete.** Each crew member gets **{pts:,} {unit}** and **{gold:,} Cr**{bonus}"
                     + (" (more in bigger warships)." if in_ship else ".")]
            report = {}
            for c in chars:
                c = self.bot.db.get(c.user_id) or c  # fresh copy, in case they changed something mid-fight
                hp = U.hull_pay(c) if in_ship else 1.0  # 🛸 bigger warships earn more
                my_gold, my_pts = round(gold * hp), round(pts * hp)
                c.gold += my_gold
                if in_ship:
                    c.gain_lp(my_pts)
                    spend = f"✨ {c.ap:,} LP for the 🚀 License board"
                else:
                    c.gain_sp(my_pts)
                    spend = f"🧠 {c.sp:,} SP to spend on the 🧠 Skill board"
                drops = U.roll_loot([f.enemy_id for f in enemies] * (2 if site else 1), rng)  # sites drop more
                for item, n in U.site_loot(site, rng).items():  # deep wormhole sites: Sleeper cores, relics
                    drops[item] = drops.get(item, 0) + n
                for item, n in U.band_loot(c, len(enemies), rng).items():  # 🏴‍☠️ low-sec and null-sec goods
                    drops[item] = drops.get(item, 0) + n
                extra = U.perk(c, "sleeper_loot") if U.in_wormhole(c) else 0
                if extra:
                    drops = {k: max(1, round(n * (1 + extra))) for k, n in drops.items()}
                if in_ship:
                    drops = U.salvage_drops(c, drops, len(enemies), rng)
                loot = U.take_loot(c, drops)
                if in_ship:
                    found = U.roll_blueprint(avg_level, rng, U.BP_DROP_FIGHT)
                    if found:
                        loot = "\n".join(x for x in (loot, U.grant_blueprint(c, found)) if x)
                    loot = "\n".join(x for x in (loot, U.roll_t2_module(c, rng)) if x)  # 🔧 rare Tech II module
                    plan = U.roll_structure_plan(site, rng)
                    if plan:
                        loot = "\n".join(x for x in (loot, U.grant_blueprint(c, plan)) if x)
                else:  # 👕 on foot: a rare piece of clothing, or its blueprint
                    from game import wardrobe as WARDROBE
                    loot = "\n".join(x for x in (loot, WARDROBE.roll(c, avg_level, rng)) if x)
                if site:  # cleared: it leaves your warp list until it respawns
                    U.mark_cleared(c, site, time.time())
                mission = SEC.complete(c, site["mission"]) if site and site.get("mission") else ""
                if site and site.get("quest"):  # 📖 a quest fight: the step is done (for whoever is on it)
                    mission = QUESTS.fight_won(c, site)
                if site and site.get("incursion"):  # Xeno incursion: a bounty, and the Broodship earns standing
                    c.gold += site["bounty"]
                    mission = f"🦠 Incursion bounty: **+{site['bounty']:,} Cr**."
                    holder = U.control_of(c.location)
                    if site.get("boss") and holder:
                        mission += " " + " · ".join(U.work_for(c, holder, INC.STANDING))
                if site and site.get("beacon"):  # a beacon's Xeno Leviathan: a huge bounty and a shot at a plan
                    c.gold += site["bounty"]
                    mission = f"🛸 Leviathan bounty: **+{site['bounty']:,} Cr**."
                    holder = U.control_of(c.location)
                    if holder:
                        mission += " " + " · ".join(U.work_for(c, holder, BC.STANDING))
                    plan = (U.roll_exotic(rng, BC.EXOTIC_CHANCE)
                            or U.roll_blueprint(BC.BP_LEVEL, rng, BC.BP_CHANCE))
                    if plan:
                        mission += "\n" + U.grant_blueprint(c, plan)
                if site and site.get("colony_stage") == "ground":  # a Xeno colony's queen: bounty and exotic plans
                    c.gold += site["bounty"]
                    mission = f"🪺 Colony bounty: **+{site['bounty']:,} Cr**."
                    plan = (U.roll_exotic(rng, COL.EXOTIC_CHANCE)
                            or U.roll_blueprint(site["level"] + 10, rng, COL.BP_CHANCE))
                    if plan:
                        mission += "\n" + U.grant_blueprint(c, plan)
                    joined = CREW.maybe(c, CREW.COLONY_JOIN, "sidekick", rng,
                                        why=", a prisoner you cut out of the hive")
                    if joined:
                        mission += "\n" + joined
                if site and site.get("invasion"):  # Xeno invasion: a bounty, and the queen earns standing
                    c.gold += site["bounty"]
                    mission = f"🦠 Invasion bounty: **+{site['bounty']:,} Cr**."
                    owner = STATIONS[site["station"]]["owner"]
                    if site.get("boss") and owner:
                        mission += " " + " · ".join(U.work_for(c, owner, INV.QUEEN_STANDING))
                hull = hull_after(c)
                self.bot.db.save(c)
                report[c.user_id] = (f"🏆 **Contract complete.** +**{my_gold:,} Cr**, +**{my_pts:,} {unit}** "
                                     f"({spend})." + (f" 🛸 ×{hp:g} for your hull." if hp > 1 else "") + hull + (f"\n{loot}" if loot else "")
                                     + (f"\n{mission}" if mission else ""))
            if site and site.get("colony"):
                news = COL.advance(site["colony"])
                if news:
                    lines.append(news)
                    report = {uid: f"{r}\n{news}" for uid, r in report.items()}
            if site and site.get("beacon"):
                BC.killed(site["beacon"])
                lines.append(f"🛸 **The Xeno Leviathan is dead!** Its beacon gutters out. "
                             f"Killed by {', '.join(c.name for c in chars)}.")
            if site and site.get("incursion"):
                news = INC.record_win(site["incursion"], [c.name for c in chars])
                if news:
                    lines.append(news)
                    report = {uid: f"{r}\n{news}" for uid, r in report.items()}
            if site and site.get("invasion"):
                news = INV.record_win(site["invasion"], [c.name for c in chars])
                if news:
                    lines.append(news)
                    report = {uid: f"{r}\n{news}" for uid, r in report.items()}
            lines.append(radio(RADIO_WIN, wren=wren, ship=in_ship))
            color, banner, sub = discord.Color.green(), "VICTORY", f"+{pts:,} {unit}  ·  +{gold} CR"
        elif result.winner == "enemies":
            lines = ["💀 **Squad lost.** Everyone wakes up in their clone. Unspent SP is gone."
                     + ("" if in_ship else " Your ships are flown back to you."),
                     radio(RADIO_LOSS, wren=wren, ship=in_ship)]
            color, banner, sub = discord.Color.red(), "SQUAD LOST", "Clones activated"
            report = {}
            for c in chars:
                c = self.bot.db.get(c.user_id) or c
                lost, wreck = U.die(c, time.time(), rng, pos=self.bot.db.clone_tower(c, time.time()),
                                    on_foot=not in_ship)
                if wreck:
                    self.bot.db.add_wreck(wreck)
                self.bot.db.save(c)
                report[c.user_id] = U.death_note(c, lost)
        else:
            lines = ["⏳ **Stalemate.** Both sides withdraw."]
            color, banner, sub = discord.Color.light_grey(), "STALEMATE", "Both sides withdraw"
            report = {}
            for c in chars:
                c = self.bot.db.get(c.user_id) or c
                hull = hull_after(c)
                self.bot.db.save(c)
                report[c.user_id] = "⏳ **Stalemate.** Both sides pulled back. No pay this time." + hull
        report.update(escaped)
        headline = "\n".join([lines[0]] + [ln for ln in lines if ln.startswith("📻")])  # result + the radio
        if len(rounds) > MAX_ANIMATED_ROUNDS:
            lines.insert(0, f"*…skipped to the end after round {MAX_ANIMATED_ROUNDS} (fight lasted {result.rounds} rounds)*")

        self.logs[message.id] = result.log
        while len(self.logs) > KEEP_LOGS:
            self.logs.pop(next(iter(self.logs)))
        view = nav_view(NavButton("home", label="Back to station", emoji="🛬", style=discord.ButtonStyle.success),
                        NavButton("again", label="Deploy again", emoji="⚔️", style=discord.ButtonStyle.danger),
                        NavButton("log", str(message.id), label="Full battle log", emoji="📜"))
        await self._frame(message, result.fighters, result.hp_after_round[-1], result.effects_after_round[-1],
                          result.rounds, rounds[-1], "\n".join(lines), color, view=view, banner=banner,
                          banner_sub=sub)
        skipped = None
        if len(rounds) > MAX_ANIMATED_ROUNDS:
            skipped = f"*…skipped ahead from round {MAX_ANIMATED_ROUNDS}*"
        await live.finish(result.rounds, rounds[-1], headline, color, note=skipped)
        return report

    def home_screen(self, user, text: str) -> dict:
        """The station screen, or the story pages when someone comes back from a chapter of Juno's Last Run they
        haven't read yet (they stay waiting, with a button on the station screen, until read to the end)."""
        from cogs.menu import hub_screen, story_pending, story_screen  # imported here to avoid a circular import
        c = self.bot.db.get(user.id)
        pending = story_pending(c) if c else None
        if pending:
            return story_screen(0, text, chapter=pending)
        return hub_screen(self.bot, user, text)

    async def send_home(self, returns: dict[int, tuple[discord.Interaction, str]], report: dict[int, str]):
        """After a fight, put each crew member's private screen back at their station with how the job went."""
        from cogs.menu import hub_screen  # imported here to avoid a circular import
        await asyncio.sleep(HOME_DELAY)
        for uid, note in report.items():
            if uid not in returns:
                continue
            interaction, mode = returns[uid]
            text = f"🛬 **Docked.** {note}"
            # Built on the main thread: the SQLite connection only works on the thread that opened it.
            try:
                screen = self.home_screen(interaction.user, text)
                if mode == "edit":
                    try:
                        await interaction.edit_original_response(**screen)
                        continue
                    except discord.HTTPException:
                        pass  # their menu was closed: send a new one below
                    screen = self.home_screen(interaction.user, text)  # the picture file was used up
                await interaction.followup.send(**for_send(screen), ephemeral=True)
            except discord.HTTPException:
                log.info("Couldn't bring %s back to the port (their interaction expired?)", uid)
            except Exception:
                log.exception("Couldn't bring %s back to the port", uid)


async def setup(bot):
    await bot.add_cog(BattleCog(bot))


async def _fight_order(interaction: discord.Interaction, arg: str, order: str, note: str):
    cog = interaction.client.get_cog("BattleCog")
    orders = cog.orders.get(int(arg)) if cog and arg.isdigit() else None
    if orders is None:
        return await interaction.response.send_message("That fight is over.", ephemeral=True)
    c = interaction.client.db.get(interaction.user.id)
    if not c or interaction.user.id not in cog.busy:
        return await interaction.response.send_message("You're not flying in this fight.", ephemeral=True)
    orders.setdefault(interaction.user.id, set()).add(order)
    await interaction.response.send_message(note, ephemeral=True)


@action("fight_heat")
async def _fight_heat(interaction: discord.Interaction, arg: str):
    c = interaction.client.db.get(interaction.user.id)
    worn = U.heat(U.active_ship(c)) if c else 0
    await _fight_order(interaction, arg, "heat", f"🔥 Overheating at the start of the next round "
                       f"(module wear {worn}/{U.MAX_HEAT} before this fight).")


@action("fight_warp")
async def _fight_warp(interaction: discord.Interaction, arg: str):
    await _fight_order(interaction, arg, "warp", "💨 Aligning to warp out at the start of the next round…")
