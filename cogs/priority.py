"""Combat priority: the order your character uses their abilities in a fight.

Each turn a fighter uses the first ability in their order that's off cooldown and would do something (heals wait
for someone under half HP, buffs aren't recast while they're still on, debuffs skip targets that already have
them). If nothing qualifies they fall back to the smart auto choice, then a basic Attack. An empty order means
smart auto all the way (see game/combat.py _choose_action).
"""
import discord

from cogs.common import NavButton, NavSelect, action, class_color, embed_screen, nav_view, show
from game.character import Character
from game.data import ABILITIES
from game.describe import ability_text

KIND_ICON = {"damage": "💥", "heal": "💚", "buff": "🛡️", "debuff": "☠️"}
TARGET_TEXT = {"single": "one target", "all": "everyone", "self": "self"}


def _line(i: int, a: str, selected: str | None) -> str:
    ab = ABILITIES[a]
    who = TARGET_TEXT.get(ab["target"], ab["target"])
    if ab["kind"] in ("buff", "heal") and ab["target"] == "all":
        who = "whole squad"
    elif ab["kind"] in ("damage", "debuff") and ab["target"] == "all":
        who = "all enemies"
    cd = f"cooldown {ab['cooldown']}" if ab.get("cooldown") else "no cooldown"
    mark = "▶️ " if a == selected else ""
    return f"{mark}**{i}. {KIND_ICON.get(ab['kind'], '✨')} {ab['name']}** · {ab['kind']}, {who} · {cd}"


def priority_screen(c: Character, selected: str | None = None, note: str | None = None) -> dict:
    order = c.ability_order()
    if selected not in order:
        selected = None
    custom = bool(c.priority)
    mode = "🎯 **Your order**" if custom else "🤖 **Smart auto** (move anything to set your own order)"
    lines = [_line(i + 1, a, selected) for i, a in enumerate(order)] or ["*No abilities yet: unlock some on the "
                                                                          "🧠 Skill board.*"]
    body = (f"Mode: {mode}\n\n" + "\n".join(lines) + "\n\n"
            "-# Each turn you use the **first ability in this list that's ready** (off cooldown) and would do "
            "something: heals wait until someone is under half HP, buffs aren't recast while they're on, debuffs "
            "skip enemies that already have them. Nothing qualifies → the smart choice, then a basic Attack. "
            "Cooldowns count your own turns.")
    options = [discord.SelectOption(label=f"{i + 1}. {ABILITIES[a]['name']}"[:100], value=a,
                                    emoji=KIND_ICON.get(ABILITIES[a]["kind"]), default=a == selected)
               for i, a in enumerate(order[:25])]
    items: list[discord.ui.Item] = []
    if options:
        items.append(NavSelect("prio_pick", options, placeholder="Pick an ability to move…", row=0))
    pos = order.index(selected) if selected else -1
    arg = selected or ""
    items += [NavButton("prio_top", arg, label="To top", emoji="⏫", row=1, disabled=pos <= 0),
              NavButton("prio_up", arg, label="Up", emoji="⬆️", row=1, disabled=pos <= 0),
              NavButton("prio_down", arg, label="Down", emoji="⬇️", row=1,
                        disabled=pos < 0 or pos >= len(order) - 1),
              NavButton("prio_auto", label="Smart auto", emoji="🤖", row=2, disabled=not custom),
              NavButton("card", label="Profile", emoji="🪪", row=2),
              NavButton("hub", label="Back to station", emoji="⬅️", row=2)]
    fields = [(f"{i + 1}. {KIND_ICON.get(ABILITIES[a]['kind'], '✨')} {ABILITIES[a]['name']}", ability_text(a))
              for i, a in enumerate(order)]
    if sum(len(n) + len(v) for n, v in fields) + len(body) > 5500:  # too much for one embed: just the picked one
        fields = [(f"{KIND_ICON.get(ABILITIES[selected]['kind'], '✨')} {ABILITIES[selected]['name']}",
                   ability_text(selected))] if selected else [("📖 What they do", "Pick an ability to read it.")]
    return embed_screen("⚔️ My abilities · combat priority", body, nav_view(*items), note,
                        color=class_color(c.class_info), fields=fields)


def move(c: Character, ability: str, where: str) -> bool:
    """Moves an ability up, down or to the top of your order (which then becomes your own order)."""
    order = c.ability_order()
    if ability not in order:
        return False
    i = order.index(ability)
    j = {"top": 0, "up": max(0, i - 1), "down": min(len(order) - 1, i + 1)}[where]
    order.insert(j, order.pop(i))
    c.priority = order
    return True


async def _with_char(interaction: discord.Interaction, build):
    c = interaction.client.db.get(interaction.user.id)
    if not c:
        from cogs.menu import hub_screen  # imported here to avoid a circular import
        return await show(interaction, lambda: hub_screen(interaction.client, interaction.user))
    await show(interaction, lambda: build(c))


@action("prio")
async def _prio(interaction: discord.Interaction, arg: str):
    await _with_char(interaction, lambda c: priority_screen(c))


@action("prio_pick")
async def _prio_pick(interaction: discord.Interaction, arg: str):
    await _with_char(interaction, lambda c: priority_screen(c, arg))


def _mover(where: str):
    async def run(interaction: discord.Interaction, arg: str):
        def build(c):
            if move(c, arg, where):
                interaction.client.db.save(c)
            return priority_screen(c, arg)
        await _with_char(interaction, build)
    return run


for _where in ("top", "up", "down"):
    action(f"prio_{_where}")(_mover(_where))


@action("prio_auto")
async def _prio_auto(interaction: discord.Interaction, arg: str):
    def build(c):
        c.priority = []
        interaction.client.db.save(c)
        return priority_screen(c, note="🤖 Back to **smart auto**: the game picks the best ability each turn.")
    await _with_char(interaction, build)
