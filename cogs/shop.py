"""The Outfitter (buy weapons and armor with credits) and the My Gear screen (equip, unequip, sell)."""
import discord
from discord.ext import commands

from cogs.common import NavButton, NavSelect, action, class_color, image_screen, nav_view, show
from game.character import MAX_SUPPLY, Character
from game.data import ITEMS, SHOP_TABS, SLOTS
from game.shop_art import item_text, render_gear, render_shop, tab_items, tab_of

SLOT_EMOJI = {"weapon": "🔫", "armor": "🦺", "supply": "🧪", "clothing": "👕", "head": "🪖", "hands": "🧤",
              "feet": "🥾"}
TAB_LABEL = {"weapon": "Weapons", "armor": "Armor", "clothing": "Clothing", "supply": "Supplies"}


def _option(c: Character, item_id: str, price: bool) -> discord.SelectOption:
    it = ITEMS[item_id]
    worn = c.equipped.get(it["slot"]) == item_id
    if it["slot"] == "supply":
        n = c.supplies.get(item_id, 0)
        status = f"{it['price']} cr" + (f", carrying {n}" if n else "")
    else:
        status = "equipped" if worn else "owned" if item_id in c.gear else f"{it['price']} cr"
    label = f"{it['name']} ({status})" if price else f"{it['name']}{' (equipped)' if worn else ''}"
    return discord.SelectOption(label=label[:100], value=item_id, description=item_text(item_id)[:100],
                                emoji="✅" if worn else SLOT_EMOJI[it["slot"]])


def shop_screen(c: Character, tab: str = "weapon", selected: str | None = None, note: str | None = None) -> dict:
    if selected in ITEMS:
        tab = tab_of(selected)
    else:
        selected = None
    if tab not in SHOP_TABS:
        tab = "weapon"
    in_tab = tab_items(c, tab)[:25]
    items: list[discord.ui.Item] = [
        NavSelect("shop_pick", [_option(c, i, price=True) for i in in_tab], placeholder="Look at an item…", row=0)]
    for slot in SHOP_TABS:
        items.append(NavButton("shop", slot, label=TAB_LABEL[slot],
                               emoji=SLOT_EMOJI[slot], row=1,
                               style=discord.ButtonStyle.primary if slot == tab else discord.ButtonStyle.secondary))
    # The main button for the selected item: buy it, equip it, or show that it's already on.
    if selected:
        it = ITEMS[selected]
        if it["slot"] == "supply":
            full = c.supplies.get(selected, 0) >= MAX_SUPPLY
            items.append(NavButton("buy", selected, label="Bag full" if full else f"Buy 1 for {it['price']} cr",
                                   emoji="🛒", row=2, style=discord.ButtonStyle.success,
                                   disabled=full or c.gold < it["price"]))
        elif c.equipped.get(it["slot"]) == selected:
            items.append(NavButton("noop", label="Equipped", emoji="✅", row=2, disabled=True))
        elif selected in c.gear:
            items.append(NavButton("equip", f"{selected}-shop", label=f"Equip {it['name']}", emoji="🧰", row=2,
                                   style=discord.ButtonStyle.success))
        elif it.get("crafted"):
            items.append(NavButton("noop", label=("Rare: found in fights on foot" if it.get("wardrobe") else
                                                  "Crafted only: 🏪 Exchange or 🏭 Industry"), emoji="🔒", row=2,
                                   disabled=True))
        else:
            items.append(NavButton("buy", selected, label=f"Buy for {it['price']} cr", emoji="🛒", row=2,
                                   style=discord.ButtonStyle.success, disabled=c.gold < it["price"]))
    items += [NavButton("gear", label="My Gear", emoji="🎒", row=2),
              NavButton("hub", label="Back to port", emoji="⬅️", row=2)]
    if c.docked:
        from cogs.station import market_tabs  # imported here to avoid a circular import
        items += market_tabs(c, "shop", row=3)
    text = f"🛒 **Outfitter** · you have **{c.gold:,} Cr**. Pick an item from the menu to look at it."
    if tab == "clothing":
        text += ("\n👕 **Clothing** goes on your 🪖 head, 🧤 hands and 🥾 feet, on top of your weapon and armor. "
                 "The Outfitter stocks the basics. The rest are rare finds from winning fights on foot: a blueprint "
                 "(build it in 🏭 Industry) or, rarer, the piece itself. Trade them on the 🏪 Exchange.")
    return image_screen(render_shop(c, tab, selected), nav_view(*items), note=note, text=text,
                        color=class_color(c.class_info), filename="shop.png")


def gear_screen(c: Character, selected: str | None = None, note: str | None = None, selling: bool = False) -> dict:
    if selected not in c.gear:
        selected, selling = None, False
    items: list[discord.ui.Item] = []
    if c.gear:
        items.append(NavSelect("gear_pick", [_option(c, i, price=False) for i in c.gear],
                               placeholder="Pick an item to equip or sell…", row=0))
    if selected:
        it = ITEMS[selected]
        if selling:
            price = c.sell_price(selected)
            items += [NavButton("sellok", selected, label=f"Yes, sell for {price} cr", emoji="💰", row=1,
                                style=discord.ButtonStyle.danger),
                      NavButton("gear_pick", selected, label="Keep it", emoji="↩️", row=1)]
        else:
            if c.equipped.get(it["slot"]) == selected:
                items.append(NavButton("unequip", selected, label=f"Unequip {it['name']}", emoji="📤", row=1))
            else:
                items.append(NavButton("equip", f"{selected}-gear", label=f"Equip {it['name']}", emoji="🧰", row=1,
                                       style=discord.ButtonStyle.success))
            items.append(NavButton("sell", selected, label=f"Sell ({c.sell_price(selected)} cr)", emoji="💰", row=1))
    items += [NavButton("shop", label="Shop", emoji="🛒", row=2),
              NavButton("hub", label="Back to port", emoji="⬅️", row=2)]
    bag = ", ".join(f"{ITEMS[i]['name']} ×{n}" for i, n in c.supplies.items())
    if selling:
        text = f"💰 Sell the **{ITEMS[selected]['name']}** back to the Outfitter for **{c.sell_price(selected)} credits**?"
    elif c.gear:
        text = "🎒 **My Gear.** Pick an item from the menu to equip, unequip or sell it. Gear stats count in every fight."
    else:
        text = "🎒 **My Gear.** Your backpack is empty. Visit the 🛒 **Outfitter** to spend your credits."
    text += (f"\n🧪 **Supplies:** {bag}" if bag else
             "\n🧪 **Supplies:** none. Buy some at the shop before a city contract.")
    return image_screen(render_gear(c, selected), nav_view(*items), note=note, text=text,
                        color=class_color(c.class_info), filename="gear.png")


async def _with_char(interaction: discord.Interaction, build):
    """Run build(c) for the presser's character, or send them to the start screen if they have none."""
    c = interaction.client.db.get(interaction.user.id)
    if not c:
        from cogs.menu import hub_screen  # imported here to avoid a circular import
        return await show(interaction, lambda: hub_screen(interaction.client, interaction.user))
    await show(interaction, lambda: build(c))


def _save_and(interaction: discord.Interaction, c: Character, ok: bool):
    if ok:
        interaction.client.db.save(c)


@action("shop")
async def _shop(interaction: discord.Interaction, arg: str):
    await _with_char(interaction, lambda c: shop_screen(c, arg or "weapon"))


@action("shop_pick")
async def _shop_pick(interaction: discord.Interaction, arg: str):
    await _with_char(interaction, lambda c: shop_screen(c, selected=arg))


@action("buy")
async def _buy(interaction: discord.Interaction, arg: str):
    def build(c):
        ok, msg = c.buy(arg)
        _save_and(interaction, c, ok)
        if ok and ITEMS[arg]["slot"] != "supply":
            msg += " Press **Equip** to put it on."
        return shop_screen(c, selected=arg, note=("✅ " if ok else "❌ ") + msg)
    await _with_char(interaction, build)


@action("equip")
async def _equip(interaction: discord.Interaction, arg: str):
    item_id, _, back = arg.rpartition("-")  # "pulse_rifle-shop": equip, then go back to the shop screen

    def build(c):
        ok, msg = c.equip(item_id)
        _save_and(interaction, c, ok)
        note = ("✅ " if ok else "❌ ") + msg
        return shop_screen(c, selected=item_id, note=note) if back == "shop" else gear_screen(c, item_id, note)
    await _with_char(interaction, build)


@action("unequip")
async def _unequip(interaction: discord.Interaction, arg: str):
    def build(c):
        slot = ITEMS[arg]["slot"] if arg in ITEMS else arg
        ok, msg = c.unequip(slot)
        _save_and(interaction, c, ok)
        return gear_screen(c, arg, ("✅ " if ok else "❌ ") + msg)
    await _with_char(interaction, build)


@action("gear")
async def _gear(interaction: discord.Interaction, arg: str):
    await _with_char(interaction, lambda c: gear_screen(c))


@action("gear_pick")
async def _gear_pick(interaction: discord.Interaction, arg: str):
    await _with_char(interaction, lambda c: gear_screen(c, arg))


@action("sell")
async def _sell(interaction: discord.Interaction, arg: str):
    await _with_char(interaction, lambda c: gear_screen(c, arg, selling=True))


@action("sellok")
async def _sell_ok(interaction: discord.Interaction, arg: str):
    def build(c):
        ok, msg = c.sell(arg)
        _save_and(interaction, c, ok)
        return gear_screen(c, note=("✅ " if ok else "❌ ") + msg)
    await _with_char(interaction, build)


@action("noop")
async def _noop(interaction: discord.Interaction, arg: str):
    await interaction.response.defer()


class ShopCog(commands.Cog):
    def __init__(self, bot):
        self.bot = bot


async def setup(bot):
    bot.add_dynamic_items(NavSelect)
    await bot.add_cog(ShopCog(bot))
