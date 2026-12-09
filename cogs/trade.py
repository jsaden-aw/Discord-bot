"""The market (instant trades, buy and sell orders, the station hangar), the Reach Newswire, and corp job boards.

How prices move is in game/market.py; corp jobs are in game/missions.py.
"""
import math
import time

import discord

from cogs.common import NavButton, NavSelect, action, embed_screen, nav_view, show
from game import market as M
from game import missions as MS
from game import universe as U
from game.data import COMMODITIES, STATIONS, SYSTEMS

GOLD = discord.Color.from_rgb(255, 200, 110)
NEWS = discord.Color.from_rgb(120, 170, 255)
CORP = discord.Color.from_rgb(150, 220, 160)
BACK = dict(label="Back to station", emoji="⬅️")
CAT_ICON = {"ore": "🪨", "mineral": "💎", "trade": "📦", "salvage": "⚙️", "freight": "🔒", "moon": "🌕", "equipment": "🧰"}


def _st():
    from cogs import station as S  # imported here to avoid a circular import
    return S


def _ago(seconds: float) -> str:
    h = seconds / 3600
    return f"{h * 60:.0f} min ago" if h < 1 else f"{h:.0f} h ago" if h < 48 else f"{h / 24:.0f} days ago"


def _arrow(x: float) -> str:
    return "⬆️" if x > 0.01 else "⬇️" if x < -0.01 else "➡️"


# ================================================================ market
def market_screen(bot, c, note: str | None = None, sel: str | None = None) -> dict:
    S = _st()
    lock = S.needs_ship(c)
    if not U.has_service(c, "market"):
        return embed_screen("📈 Market", "There's no market here.", nav_view(NavButton("hub", **BACK)), S.join(lock, note))
    now = time.time()
    book = bot.db.book
    here = c.location
    U.see_market(c, now, book)
    bot.db.save(c)
    s = U.system(c)
    news_here = {e["item"]: e for e in M.events(now) if e["system"] == here}
    scan = U.perk(c, "trade_day")
    rows = {"equipment": [], "trade": [], "mineral": [], "ore": [], "moon": [], "salvage": []}
    for item, info in COMMODITIES.items():
        if not M.traded(item):
            continue
        p = book.get(here, item, now)
        have = c.cargo.get(item, 0)
        buy = U.fmt_price(U.buy_price(c, here, item, now, p)) if U.can_buy(item) else "order"
        line = f"**{info['name']}** {buy} / {U.fmt_price(U.sell_price(c, here, item, now, p))}"
        if item in news_here:
            line += " 📰"
        if scan:
            line += " " + _arrow(M.trend(here, item, now))
        if have:
            line += f" · **{have:,}** aboard"
        rows[info["cat"]].append(line)
    hangar = c.stash.get(c.docked, {})
    mine = [o for o in c.orders if o["station"] == c.docked]
    disc = U.price_discount(c)
    head = [f"**{U.station(c)['name']}** · buy / sell price per unit · tax {U.sales_tax(c) * 100:g}% · "
            f"broker fee {U.order_fee(c) * 100:.1f}%" + (f" · faction discount {disc:.0%}" if disc else ""),
            f"{S.ship_line(c)} · 💰 **{c.gold:,} Cr**"]
    if hangar:
        head.append("🏬 **Station hangar:** " + ", ".join(f"{n:,} {COMMODITIES[i]['name']}" for i, n in hangar.items()))
    if c.orders:
        head.append(f"📝 {len(c.orders)}/{M.MAX_ORDERS} market orders ({len(mine)} here)")
    body = "\n".join(head) + "\n"
    for cat, label in (("equipment", "🧰 Equipment"), ("trade", "📦 Trade goods"), ("mineral", "💎 Minerals"),
                       ("ore", "🪨 Ore and gas"), ("moon", "🌕 Moon materials"), ("salvage", "⚙️ Salvage")):
        body += f"\n__{label}__\n" + " · ".join(rows[cat])
    body += ("\n\n-# Prices drift over hours and days, 📰 news moves them hard, and big trades push them (the effect "
             "fades over a few hours). Instant trades cross the spread; orders wait for NPC traders but get better prices.")
    fields = []
    if sel in COMMODITIES and M.traded(sel):
        info = COMMODITIES[sel]
        p = book.get(here, sel, now)
        mid = M.mid(here, sel, now, p)
        lines = [f"Buy now **{U.fmt_price(U.buy_price(c, here, sel, now, p))}**"
                 + ("" if U.can_buy(sel) else " (orders only)")
                 + f" · sell now **{U.fmt_price(U.sell_price(c, here, sel, now, p))}** after tax · mid {U.fmt_price(mid)}",
                 f"{info['vol']:g} m³ per unit · aboard {c.cargo.get(sel, 0):,} · in the hangar here {hangar.get(sel, 0):,}",
                 f"Dumping 100 here would drop the price about {1 - math.exp(-M.pressure_delta(100 * mid)):.1%}."]
        if p < -0.005:
            lines.append(f"📉 Recent selling has the price {1 - math.exp(p):.0%} under normal; it recovers over hours.")
        elif p > 0.005:
            lines.append(f"📈 Recent buying has the price {math.exp(p) - 1:.0%} over normal.")
        if sel in news_here:
            lines.append(f"📰 *{news_here[sel]['headline']}*")
        if scan:
            lines.append(f"📊 Next 6 h: {_arrow(M.trend(here, sel, now))} {M.trend(here, sel, now):+.1%} (before any news)")
        if U.perk(c, "market_scan"):
            best = sorted(((M.mid(sid, sel, now, book.get(sid, sel, now)), sid) for sid in SYSTEMS if sid != here),
                          reverse=True)[:3]
            lines.append("📡 Live elsewhere (mid): " + ", ".join(f"{SYSTEMS[sid]['name']} {U.fmt_price(m)}" for m, sid in best))
        else:
            seen = sorted(((v[sel], sid, v["_t"]) for sid, v in c.intel.items() if sid != here and sel in v), reverse=True)[:4]
            if seen:
                lines.append("🗒️ Last seen (mid): " + ", ".join(f"{SYSTEMS[sid]['name']} {U.fmt_price(m)} ({_ago(now - t)})"
                                                               for m, sid, t in seen))
            else:
                lines.append("🗒️ You haven't seen this price anywhere else yet. Visit other markets (or get the "
                             "Regional Market Scanner on the Trade board).")
        for o in [o for o in mine if o["item"] == sel]:
            lines.append(f"📝 Your {o['side']} order: {o['qty']:,}/{o['total']:,} left at {U.fmt_price(o['price'])}")
        fields.append((f"{CAT_ICON[info['cat']]} {info['name']}", "\n".join(lines)))
    opts = [discord.SelectOption(label=COMMODITIES[i]["name"], value=i, emoji=CAT_ICON[COMMODITIES[i]["cat"]],
                                 description=(f"You have {c.cargo.get(i, 0):,}" if c.cargo.get(i) else
                                              COMMODITIES[i]["cat"].title())[:100], default=i == sel)
            for i in COMMODITIES if M.traded(i)][:25]
    items: list[discord.ui.Item] = [NavSelect("mkt_pick", opts, placeholder="Pick a commodity…", row=0)]
    if sel in COMMODITIES and M.traded(sel) and not lock:
        have = c.cargo.get(sel, 0)
        for q in ("10", "100", "max"):
            items.append(NavButton("mkt_buy", f"{sel}-{q}", label=f"Buy {q}", emoji="🛒", row=1,
                                   style=discord.ButtonStyle.success, disabled=not U.can_buy(sel)))
        for q in ("10", "all"):
            items.append(NavButton("mkt_sell", f"{sel}-{q}", label=f"Sell {q}", emoji="💰", row=1,
                                   style=discord.ButtonStyle.primary, disabled=not have))
        items += [NavButton("ord", f"b-{sel}", label="Place buy order", emoji="📥", row=2),
                  NavButton("ord", f"s-{sel}", label="Place sell order", emoji="📤", row=2, disabled=not have)]
    items.append(NavButton("orders", label=f"My orders ({len(c.orders)})", emoji="📝", row=2))
    if hangar:
        items.append(NavButton("collect", label="Load storage into ship", emoji="📦", row=2,
                               style=discord.ButtonStyle.success))
    items += [NavButton("news", label="Reach Newswire", emoji="📰", row=3), NavButton("hub", row=3, **BACK)]
    return embed_screen(f"📈 Market · {s['name']}", body, nav_view(*items), S.join(lock, note), GOLD, fields)


def _qty(arg: str) -> tuple[str, int]:
    item, _, q = arg.rpartition("-")
    return item, {"max": 10 ** 9, "all": 10 ** 9}.get(q) or (int(q) if q.isdigit() else 0)


@action("market")
async def _market(interaction, arg):
    bot = interaction.client
    await _st().with_char(interaction, lambda c, n: market_screen(bot, c, n))


@action("mkt_pick")
async def _mkt_pick(interaction, arg):
    bot = interaction.client
    await _st().with_char(interaction, lambda c, n: market_screen(bot, c, n, arg))


@action("mkt_buy")
async def _mkt_buy(interaction, arg):
    bot = interaction.client
    item, q = _qty(arg)
    await _st().act(interaction, lambda c: U.buy_goods(c, item, q, time.time(), bot.db.book),
                    lambda c, n: market_screen(bot, c, n, item))


@action("mkt_sell")
async def _mkt_sell(interaction, arg):
    bot = interaction.client
    item, q = _qty(arg)
    await _st().act(interaction, lambda c: U.sell_goods(c, item, q, time.time(), bot.db.book),
                    lambda c, n: market_screen(bot, c, n, item))


# ---------------------------------------------------------------- orders
BUY_PRESETS = ["Match the best bid", "Outbid by 1%", "3% under the bid", "7% under the bid"]
SELL_PRESETS = ["Match the best ask", "Undercut by 1%", "3% over the ask", "7% over the ask"]


def order_screen(bot, c, side: str, item: str, code: int, note: str | None = None) -> dict:
    S = _st()
    now = time.time()
    here = c.location
    name = COMMODITIES[item]["name"]
    price = M.preset_price(side, code, here, item, now)
    fee = U.order_fee(c)
    lines = [f"{'📥 **Buy order**' if side == 'buy' else '📤 **Sell order**'} for **{name}** at "
             f"{U.station(c)['name']}.",
             f"Best bid **{U.fmt_price(M.bid(here, item, now))}** · best ask **{U.fmt_price(M.ask(here, item, now))}** · "
             f"your price **{U.fmt_price(price)}**", ""]
    for q in (100, 500):
        hours = M.eta_hours(side, price, here, item, q, now)
        lines.append(f"⏱️ {q} units fill in about **{hours:.1f} h** at today's prices" if hours < 500 else
                     f"⏱️ {q} units: hardly anyone trades at that price today")
    if side == "buy":
        lines.append(f"Credits are held in escrow; goods land in this station's hangar. Broker fee {fee * 100:.1f}% up front.")
    else:
        lines.append(f"Goods leave your hold now; credits arrive as it fills (minus {U.order_tax(c) * 100:g}% tax). "
                     f"Broker fee {fee * 100:.1f}% up front. You have **{c.cargo.get(item, 0):,}** aboard.")
    lines.append("-# Prices keep moving after you place it: if the market drifts toward your price, it fills faster; "
                 "if it drifts away, it stalls. Cancel any time (the fee isn't refunded).")
    s = "b" if side == "buy" else "s"
    presets = BUY_PRESETS if side == "buy" else SELL_PRESETS
    items = [NavButton("ord", f"{s}-{item}-{i}", label=label, row=1,
                       style=discord.ButtonStyle.success if i == code else discord.ButtonStyle.secondary)
             for i, label in enumerate(presets)]
    for q in ("10", "100", "500", "max"):
        items.append(NavButton("ord_go", f"{s}-{item}-{code}-{q}", label=f"Place: {q}", emoji="📝", row=2,
                               style=discord.ButtonStyle.primary))
    items.append(NavButton("mkt_pick", item, label="Back to market", emoji="⬅️", row=3))
    return embed_screen(f"📝 New order · {name}", "\n".join(lines), nav_view(*items), note, GOLD)


def _ord_args(arg: str):
    side, _, rest = arg.partition("-")
    parts = rest.split("-")
    side = "buy" if side == "b" else "sell"
    if len(parts) >= 2 and parts[-1].isdigit() and len(parts[-1]) == 1 and parts[-1] in "0123" and "-".join(parts[:-1]) in COMMODITIES:
        return side, "-".join(parts[:-1]), int(parts[-1])
    return side, rest, 0


@action("ord")
async def _ord(interaction, arg):
    bot = interaction.client
    side, item, code = _ord_args(arg)
    if item not in COMMODITIES:
        return await _market(interaction, "")
    await _st().with_char(interaction, lambda c, n: order_screen(bot, c, side, item, code, n))


@action("ord_go")
async def _ord_go(interaction, arg):
    bot = interaction.client
    head, _, q = arg.rpartition("-")
    side, item, code = _ord_args(head)
    qty = 10 ** 9 if q == "max" else int(q) if q.isdigit() else 0
    await _st().act(interaction, lambda c: U.place_order(c, side, item, code, qty, time.time()),
                    lambda c, n: market_screen(bot, c, n, item))


def orders_screen(bot, c, note: str | None = None) -> dict:
    now = time.time()
    lines = []
    for o in c.orders:
        name = COMMODITIES[o["item"]]["name"]
        rate = M.fill_rate(o["side"], o["price"], o["system"], o["item"], now)
        lines.append(f"{'📥' if o['side'] == 'buy' else '📤'} **{name}** {o['side']} · {o['total'] - o['qty']:,}/"
                     f"{o['total']:,} filled at {U.fmt_price(o['price'])} · {STATIONS[o['station']]['name']} · "
                     f"now filling ~{rate:,.0f}/h")
    if not lines:
        lines = ["No market orders. Pick a commodity on the market and press **Place buy order** or **Place sell order**."]
    hangars = [f"🏬 {STATIONS[sid]['name']}: " + ", ".join(f"{n:,} {COMMODITIES[i]['name']}" for i, n in items.items())
               for sid, items in c.stash.items() if items]
    body = "\n".join(lines) + ("\n\n**Station hangars**\n" + "\n".join(hangars) if hangars else "")
    opts = [discord.SelectOption(label=f"Cancel: {o['side']} {COMMODITIES[o['item']]['name']} ({o['qty']:,} left)"[:100],
                                 value=str(o["id"]), description=STATIONS[o["station"]]["name"][:100], emoji="✖️")
            for o in c.orders]
    items = []
    if opts:
        items.append(NavSelect("ord_cancel", opts, placeholder="Cancel an order (at the station it's at)…", row=0))
    items += [NavButton("market", label="Back to market", emoji="⬅️", row=1), NavButton("hub", row=1, **BACK)]
    return embed_screen("📝 My market orders", body, nav_view(*items), note, GOLD)


@action("orders")
async def _orders(interaction, arg):
    bot = interaction.client
    await _st().with_char(interaction, lambda c, n: orders_screen(bot, c, n))


@action("ord_cancel")
async def _ord_cancel(interaction, arg):
    bot = interaction.client
    oid = int(arg) if arg.isdigit() else -1
    await _st().act(interaction, lambda c: U.cancel_order(c, oid), lambda c, n: orders_screen(bot, c, n))


@action("collect")
async def _collect(interaction, arg):
    bot = interaction.client
    await _st().act(interaction, U.collect_stash, lambda c, n: market_screen(bot, c, n))


# ---------------------------------------------------------------- the newswire
def news_screen(c, note: str | None = None) -> dict:
    now = time.time()
    active = sorted(M.events(now), key=lambda e: -e["start"])
    lines = []
    for e in active:
        mark = "📈" if e["kind"] == "shortage" else "📉"
        here = " 📍" if e["system"] == c.location else ""
        lines.append(f"{mark} **{e['headline']}**{here}\n-# {SYSTEMS[e['system']]['name']} · "
                     f"{COMMODITIES[e['item']]['name']} · broke <t:{int(e['start'])}:R>")
    rumors = [e for e in M.events(now, rumors=True) if e["start"] > now]
    if rumors:
        lines.append("\n__Rumors on the wire__")
        for e in rumors:
            lines.append(f"❓ Word is something's brewing with **{COMMODITIES[e['item']]['name']}** in "
                         f"**{SYSTEMS[e['system']]['name']}**.")
    body = ("\n".join(lines) or "A quiet day in the Reach.") + (
        "\n\n-# Shortages push a price up and gluts drag it down for a day or two, easing in and out. "
        "Prices in other systems are only what you saw last time, unless you have a market scanner.")
    view = nav_view(NavButton("market", label="Market", emoji="📈"), NavButton("hub", **BACK))
    return embed_screen("📰 Reach Newswire", body, view, note, NEWS)


@action("news")
async def _news(interaction, arg):
    await _st().with_char(interaction, news_screen)


# ================================================================ corp jobs
def jobs_screen(c, note: str | None = None, sel: str | None = None) -> dict:
    S = _st()
    now = time.time()
    here = c.docked
    corps = MS.corps_at(here) if here else []
    board = [j for j in MS.offers(here, now) if not MS.taken(c, j["id"])] if here else []
    lines = []
    if corps:
        lines.append("Offices here: " + " · ".join(f"{MS.CORPS[k]['emoji']} **{MS.CORPS[k]['name']}**" for k in corps))
        next_board = (MS.board_slot(now) + 1) * MS.BOARD_HOURS * 3600
        lines.append(f"-# New jobs <t:{int(next_board)}:R>. Corp jobs pay credits and **PP** for your profession boards.")
    else:
        lines.append("No corp offices at this station. Industrial corps hire at refineries, factories and trade hubs.")
    fields = []
    for j in board:
        fields.append((f"📋 {j['title']}", MS.describe(j, c)))
    for m in c.missions:
        ready = m["to"] == here and MS.have(c, m) >= m["qty"]
        where = "deliver **here**" if m["to"] == here else f"deliver to {STATIONS[m['to']]['name']}"
        fields.append((f"{'✅' if ready else '🕓'} Yours: {m['title']}",
                       MS.describe(m, c) + f"\n{where} · due <t:{int(m['expires'])}:R>"))
    items: list[discord.ui.Item] = []
    if board:
        items.append(NavSelect("job_pick", [discord.SelectOption(
            label=j["title"][:100], value=j["id"], emoji=MS.CORPS[j["corp"]]["emoji"], default=j["id"] == sel,
            description=f"{j['reward']:,} Cr · +{j['pp']} PP · {MS.CORPS[j['corp']]['short']}"[:100]) for j in board],
            placeholder="Look at a job…", row=0))
    if sel and any(j["id"] == sel for j in board):
        items.append(NavButton("job_take", sel, label="Accept job", emoji="✍️", style=discord.ButtonStyle.success,
                               row=1, disabled=len(c.missions) >= MS.MAX_ACTIVE))
    for m in c.missions:
        if m["to"] == here:
            items.append(NavButton("job_done", m["id"], label=f"Deliver: {m['title']}"[:80], emoji="📦", row=2,
                                   style=discord.ButtonStyle.success, disabled=MS.have(c, m) < m["qty"]))
    if c.missions:
        items.append(NavSelect("job_drop", [discord.SelectOption(label=f"Give up: {m['title']}"[:100], value=m["id"],
                                                                 emoji="🗑️") for m in c.missions],
                               placeholder="Give up a job…", row=3))
    items.append(NavButton("hub", row=4, **BACK))
    return embed_screen("📋 Corp jobs", "\n".join(lines), nav_view(*items), S.join(S.needs_ship(c), note), CORP,
                        fields[:25])


@action("jobs")
async def _jobs(interaction, arg):
    await _st().with_char(interaction, jobs_screen)


@action("job_pick")
async def _job_pick(interaction, arg):
    await _st().with_char(interaction, lambda c, n: jobs_screen(c, n, arg))


@action("job_take")
async def _job_take(interaction, arg):
    await _st().act(interaction, lambda c: MS.accept(c, arg, time.time()), jobs_screen)


@action("job_done")
async def _job_done(interaction, arg):
    await _st().act(interaction, lambda c: MS.deliver(c, arg, time.time()), jobs_screen)


@action("job_drop")
async def _job_drop(interaction, arg):
    await _st().act(interaction, lambda c: MS.abandon(c, arg), jobs_screen)
