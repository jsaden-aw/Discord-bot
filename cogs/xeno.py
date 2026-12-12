"""🛸 Xeno items you use in space: Lure Beacons (null-sec Leviathans) and Hive Coordinates (the colony)."""

from __future__ import annotations

import time

from cogs.common import action, show
from game import beacon as BC


def _hub(bot, user, note):
    from cogs.menu import hub_screen  # imported here to avoid a circular import
    return hub_screen(bot, user, note)


@action("beacon_light")
async def _beacon_light(interaction, arg):
    bot = interaction.client
    c = bot.db.get(interaction.user.id)
    if not c:
        return await show(interaction, lambda: _hub(bot, interaction.user, None))
    ok, msg = BC.light(c, time.time())
    if ok:
        bot.db.save(c)
    await show(interaction, lambda: _hub(bot, interaction.user, ("" if ok else "❌ ") + msg))


@action("colony_use")
async def _colony_use(interaction, arg):
    from game import colony as COL
    bot = interaction.client
    c = bot.db.get(interaction.user.id)
    if not c:
        return await show(interaction, lambda: _hub(bot, interaction.user, None))
    ok, msg = COL.use(c, time.time())
    if ok:
        bot.db.save(c)
    await show(interaction, lambda: _hub(bot, interaction.user, ("" if ok else "❌ ") + msg))
