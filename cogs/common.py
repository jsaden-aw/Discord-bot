"""Shared UI helpers for the cogs. Not an extension itself (it has no setup())."""
import io
import logging

import os
import re

import discord

log = logging.getLogger(__name__)


def class_color(info: dict) -> discord.Color:
    return discord.Color.from_rgb(*info.get("sprite", {}).get("color", (110, 120, 255)))


SPACE_BLUE = discord.Color.from_rgb(110, 120, 255)


def image_screen(png: io.BytesIO, view: discord.ui.View | None, note: str | None = None, text: str | None = None,
                 color: discord.Color = SPACE_BLUE, filename: str = "screen.png", title: str | None = None) -> dict:
    """A screen = text on top, one big picture, and the buttons under it.

    The picture is sent as a plain attachment, not inside an embed: Discord shows embed images
    small (about 400px wide) but plain images much bigger. embed=None also clears any old embed.
    color is kept for callers but no longer shown.
    Returns kwargs for edit_message / message.edit. Use for_send() before send_message.
    """
    parts = [p for p in (f"## {title}" if title else None, note, text) if p]
    content = "\n".join(parts)
    if len(content) > 2000:  # Discord's limit for message text
        content = content[:1990] + "\n…"
    return {"content": content or None, "embed": None, "view": view,
            "attachments": [discord.File(png, filename=filename)]}


def embed_screen(title: str, body: str, view: discord.ui.View | None, note: str | None = None,
                 color: discord.Color = SPACE_BLUE, fields: list[tuple[str, str]] | None = None) -> dict:
    """A text screen (no picture): a titled embed, any note above it, buttons under it. Same kwargs as image_screen."""
    e = discord.Embed(title=title, description=body[:4000], color=color)
    for name, value in (fields or [])[:25]:
        e.add_field(name=name[:256], value=(value or "-")[:1024], inline=False)
    return {"content": note[:2000] if note else None, "embed": e, "view": view, "attachments": []}


def for_send(screen: dict) -> dict:
    """send_message takes files= rather than attachments=, and no None values."""
    screen = dict(screen)
    files = screen.pop("attachments", [])
    if files:
        screen["files"] = files
    return {k: v for k, v in screen.items() if v is not None}


async def show(interaction: discord.Interaction, build, *, new: bool = False, ephemeral: bool = True) -> None:
    """Answer Discord straight away, then draw the screen and swap it in.

    Discord only waits 3 seconds for a reply, and drawing + uploading a picture can take longer
    on a home connection. Deferring first gives us 15 minutes instead.
    build: a function that returns a screen dict (see image_screen).
    new=True posts a new message (e.g. the Play button) instead of editing the current one.
    """
    if interaction.response.is_done():  # already answered (e.g. by open_lobby): just swap the screen in
        pass
    elif new:
        await interaction.response.defer(ephemeral=ephemeral, thinking=True)
    else:
        await interaction.response.defer()
    try:
        screen = build()
        if new:
            await interaction.followup.send(**for_send(screen), ephemeral=ephemeral)
        else:
            await interaction.edit_original_response(**screen)
    except Exception:
        log.exception("Couldn't show a screen")
        await interaction.followup.send("⚠️ Something went wrong drawing that screen. Check the bot's terminal for "
                                        "the error, then press **Play** to try again.", ephemeral=True)


# ---------------------------------------------------------------- buttons that survive restarts
# Normal discord.py buttons only live in the bot's memory, so after a restart every open menu goes dead
# ("didn't respond in time"). A NavButton stores what it does in its own ID, e.g. "neb:grid" or
# "neb:pick:medic", and the bot registers one handler per action at startup, so any copy of the bot
# can answer a press on any old menu. Private (ephemeral) screens are only visible to their owner,
# so handlers act for whoever pressed the button.
ACTIONS: dict = {}  # action name -> async handler(interaction, arg)


def action(name: str):
    """Decorator: register the handler for NavButtons with this action name."""
    def wrap(fn):
        ACTIONS[name] = fn
        return fn
    return wrap


def _touch(interaction: discord.Interaction, action: str | None = None) -> None:
    """Any press keeps the presser's party alive (parties of an idle leader break up), and is counted (📊 /usage)."""
    from game import party as PARTY  # imported here: common is imported by everything
    PARTY.touch(interaction.user.id)
    db = getattr(interaction.client, "db", None)
    if action and db is not None:
        try:
            import time
            db.record_use(interaction.user.id, action, time.time())
        except Exception:  # noqa: BLE001 - counting must never break a button
            pass


class NavUserSelect(discord.ui.DynamicItem[discord.ui.UserSelect], template=r"neb:usel:(?P<action>[a-z_]+)"):
    """A pick-a-member dropdown that survives restarts. Calls ACTIONS[action](interaction, user id as text)."""

    def __init__(self, action_name: str, *, placeholder: str = "Pick a player…", row: int | None = None):
        super().__init__(discord.ui.UserSelect(custom_id=f"neb:usel:{action_name}", placeholder=placeholder,
                                               row=row, min_values=1, max_values=1))
        self.action_name = action_name

    @classmethod
    async def from_custom_id(cls, interaction: discord.Interaction, item: discord.ui.UserSelect, match):
        return cls(match["action"])

    async def callback(self, interaction: discord.Interaction):
        handler = ACTIONS.get(self.action_name)
        values = interaction.data.get("values") or ["0"]
        _touch(interaction, self.action_name)
        if handler is None:
            await interaction.response.send_message("That menu is from an old version. Press **Play** again.",
                                                    ephemeral=True)
            return
        await handler(interaction, str(values[0]))


BUTTON_ID = re.compile(r"neb:(?P<action>[a-z_]+)(?::(?P<arg>[\w.:-]+))?")
STRICT_IDS = bool(os.getenv("NEB_STRICT_IDS"))  # the tests set this: a bad button id fails them


class NavButton(discord.ui.DynamicItem[discord.ui.Button], template=BUTTON_ID.pattern):
    def __init__(self, action_name: str, arg: str = "", *, label: str | None = None, emoji: str | None = None,
                 style: discord.ButtonStyle = discord.ButtonStyle.secondary, row: int | None = None,
                 disabled: bool = False):
        custom_id = f"neb:{action_name}" + (f":{arg}" if arg else "")
        if not BUTTON_ID.fullmatch(custom_id) or len(custom_id) > 100:
            # Discord would hand this click to nobody and the player would only see "That button has expired".
            log.error("Button id %r can't be routed back to its action", custom_id)
            if STRICT_IDS:
                raise ValueError(f"Button id {custom_id!r} can't be routed back to its action")
        super().__init__(discord.ui.Button(label=label, emoji=emoji, style=style, row=row, disabled=disabled,
                                           custom_id=custom_id))
        self.action_name = action_name
        self.arg = arg

    @classmethod
    async def from_custom_id(cls, interaction: discord.Interaction, item: discord.ui.Button, match):
        return cls(match["action"], match["arg"] or "")

    async def callback(self, interaction: discord.Interaction):
        # discord.py runs every dynamic item whose pattern matches the ID, and select menus such as
        # "neb:unlock:1" or "neb:sel:…" fit this pattern too. Only answer real button presses.
        if interaction.data.get("component_type") != discord.ComponentType.button.value:
            return
        handler = ACTIONS.get(self.action_name)
        _touch(interaction, self.action_name)
        if handler is None:
            await interaction.response.send_message("That button is from an old version. Press **Play** again.",
                                                    ephemeral=True)
            return
        await handler(interaction, self.arg)


class NavSelect(discord.ui.DynamicItem[discord.ui.Select], template=r"neb:sel:(?P<action>[a-z_]+)"):
    """A dropdown that survives restarts, like NavButton. Picking an option calls ACTIONS[action](interaction, value)."""

    def __init__(self, action_name: str, options: list[discord.SelectOption] | None = None, *,
                 placeholder: str = "Choose…", row: int | None = None):
        options = options or [discord.SelectOption(label="Nothing here", value="none")]
        super().__init__(discord.ui.Select(custom_id=f"neb:sel:{action_name}", placeholder=placeholder, row=row,
                                           options=options[:25]))  # Discord allows 25 options per menu
        self.action_name = action_name

    @classmethod
    async def from_custom_id(cls, interaction: discord.Interaction, item: discord.ui.Select, match):
        return cls(match["action"])

    async def callback(self, interaction: discord.Interaction):
        handler = ACTIONS.get(self.action_name)
        values = interaction.data.get("values") or ["none"]
        _touch(interaction, self.action_name)
        if handler is None:
            await interaction.response.send_message("That menu is from an old version. Press **Play** again.",
                                                    ephemeral=True)
            return
        await handler(interaction, values[0])


def nav_view(*items: discord.ui.Item) -> discord.ui.View:
    """A view of these items. If a row is already full, an item moves to another row with room instead of the whole
    screen failing to draw; if no row has room it's left out (and logged)."""
    view = discord.ui.View(timeout=900)
    for item in items:
        try:
            view.add_item(item)
            continue
        except ValueError:
            pass
        inner = getattr(item, "item", item)
        wanted = inner.row
        for row in [r for r in range(5) if r != wanted]:
            inner.row = row
            try:
                view.add_item(item)
                log.warning("Moved %r from full row %s to row %s", getattr(inner, "label", inner), wanted, row)
                break
            except ValueError:
                continue
        else:
            log.error("No room on screen for %r: left it out", getattr(inner, "label", inner))
    return view


class OwnedView(discord.ui.View):
    """A view only its owner can click."""

    def __init__(self, bot, owner_id: int, timeout: float = 900):
        super().__init__(timeout=timeout)
        self.bot = bot
        self.owner_id = owner_id

    async def interaction_check(self, interaction: discord.Interaction) -> bool:
        if interaction.user.id != self.owner_id:
            await interaction.response.send_message("These controls aren't yours. Press **Play** to open your own.",
                                                    ephemeral=True)
            return False
        return True
