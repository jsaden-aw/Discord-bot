"""The market (instant trades, buy and sell orders, the station hangar), the Reach Newswire, and corp job boards.

How prices move is in game/market.py; corp jobs are in game/missions.py.
"""
import math
import time

import discord

from cogs.common import NavButton, NavSelect, action, embed_screen, nav_view, show
from game import exchange as X
from game import market as M
from game import missions as MS
from game import trading as TD
from game import universe as U
from game.data import COMMODITIES, PARTS, STATIONS, SYSTEMS

GOLD = discord.Color.from_rgb(255, 200, 110)
NEWS = discord.Color.from_rgb(120, 170, 255)
CORP = discord.Color.from_rgb(150, 220, 160)
BACK = dict(label="Back to station", emoji="⬅️")
CAT_ICON = {"structure": "🏰", "ore": "🪨", "mineral": "💎", "trade": "📦", "salvage": "⚙️", "freight": "🔒", "moon": "🌕", "equipment": "🧰", "planet": "🌍"}


def _st():
    from cogs import station as S  # imported here to avoid a circular import
    return S


def _ago(seconds: float) -> str:
    h = seconds / 3600
    return f"{h * 60:.0f} min ago" if h < 1 else f"{h:.0f} h ago" if h < 48 else f"{h / 24:.0f} days ago"


def _arrow(x: float) -> str:
    return "⬆️" if x > 0.01 else "⬇️" if x < -0.01 else "➡️"


# ================================================================ market
MARKET_CATS = (("equipment", "🧰 Equipment"), ("trade", "📦 Trade goods"), ("mineral", "💎 Minerals"),
               ("ore", "🪨 Ore and gas"), ("moon", "🌕 Moon materials"), ("salvage", "⚙️ Salvage"),
               ("planet", "🌍 Planet materials"))


def market_screen(bot, c, note: str | None = None, sel: str | None = None) -> dict:
    """sel: a commodity, or "cat:<category>" to list that category in the picker (Discord menus hold 25 at most,
    and there are more goods than that)."""
    cat = sel[4:] if sel and sel.startswith("cat:") else COMMODITIES.get(sel or "", {}).get("cat", "equipment")
    sel = None if sel and sel.startswith("cat:") else sel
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
    rows = {k: [] for k, _ in MARKET_CATS}
    for item, info in COMMODITIES.items():
        if not M.traded(item):
            continue
        p = book.get(here, item, now)
        have = U.mats_on_hand(c, item)
        buy = U.fmt_price(U.buy_price(c, here, item, now, p)) if U.can_buy(item) else ("colony only" if info.get("colony") else "order")
        line = f"**{info['name']}** {buy} / {U.fmt_price(U.sell_price(c, here, item, now, p))}"
        if item in news_here:
            line += " 📰"
        if scan:
            line += " " + _arrow(M.trend(here, item, now))
        if have:
            line += f" · **{have:,}** yours"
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
    for k, label in MARKET_CATS:
        body += f"\n__{label}__\n" + " · ".join(rows[k])
    body += ("\n\n-# Prices drift over hours and days, 📰 news moves them hard, and big trades push them (the effect "
             "fades over a few hours). Instant trades cross the spread; orders wait for NPC traders but get better prices.")
    fields = []
    if sel in COMMODITIES and M.traded(sel):
        info = COMMODITIES[sel]
        p = book.get(here, sel, now)
        mid = M.mid(here, sel, now, p)
        lines = [f"Buy now **{U.fmt_price(U.buy_price(c, here, sel, now, p))}**"
                 + ("" if U.can_buy(sel) else " (🌍 colony goods: NPCs never sell them)" if info.get("colony") else " (orders only)")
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
                                 description=(f"You have {U.mats_on_hand(c, i):,} here" if U.mats_on_hand(c, i) else
                                              COMMODITIES[i]["cat"].title())[:100], default=i == sel)
            for i in COMMODITIES if M.traded(i) and COMMODITIES[i]["cat"] == cat]
    here_label = dict(MARKET_CATS).get(cat, cat)
    opts += [discord.SelectOption(label=f"Show {label[2:].strip()}…", value=f"cat:{k}", emoji=label.split()[0])
             for k, label in MARKET_CATS if k != cat]
    items: list[discord.ui.Item] = [NavSelect("mkt_pick", opts[:25], placeholder=f"{here_label}: pick one, or another "
                                              "category…"[:150], row=0)]
    if sel in COMMODITIES and M.traded(sel) and not lock:
        have = U.mats_on_hand(c, sel)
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
    items += [NavButton("exchange", label="Exchange (player market)", emoji="🏪", row=3,
                        style=discord.ButtonStyle.success),
              NavButton("news", label="Reach Newswire", emoji="📰", row=3), NavButton("hub", row=3, **BACK)]
    items += S.market_tabs(c, "market")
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
        lines.append(f"Goods leave your hold and storage here now; credits arrive as it fills (minus {U.order_tax(c) * 100:g}% "
                     f"tax). Broker fee {fee * 100:.1f}% up front. You have **{U.mats_on_hand(c, item):,}** here "
                     f"({c.cargo.get(item, 0):,} aboard).")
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
    from game import invasion as INV
    inv = INV.state(now)
    lines = []
    if inv.get("station"):
        lines.append(f"🦠 **XENO ALERT: {STATIONS[inv['station']]['name']} is overrun** · "
                     f"{SYSTEMS[STATIONS[inv['station']]['system']]['name']} · {INV.stage(inv)[1]}\n-# Dock there and "
                     "fight them out on foot, as a squad. Bounties for every pilot.")
    for line in INV.headlines(now)[:4]:
        lines.append(f"-# {line}")
    if lines:
        lines.append("")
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
            description=f"{j['reward']:,} Cr · +{round(j['pp'] * MS.PP_PER_UNIT):,} PP · {MS.CORPS[j['corp']]['short']}"[:100]) for j in board],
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


# ================================================================ 🏪 Exchange: the player market
EXCH = discord.Color.from_rgb(230, 170, 90)


def _pct(f: float) -> str:
    return "at its value" if f == 1.0 else f"{(f - 1) * 100:+.0f}%"


def exchange_screen(bot, c, note: str | None = None) -> dict:
    """Listings in your region: buy, list from this station's storage, and your own listings."""
    S = _st()
    lock = S.needs_ship(c)
    now = time.time()
    region = X.region_of(c.docked)
    mine = bot.db.listings_of(c.user_id)
    lines = []
    others = []
    if not region:
        lines.append("Dock at a station to use the Exchange. Listings show up anywhere in their own region.")
    else:
        X.settle_region(bot.db, region, now)
        others = sorted((x for x in bot.db.listings(region) if x["seller"] != c.user_id and x["qty"] > 0
                         and x["expires"] > now), key=lambda x: (X.thing_name(x["kind"], x["item"], x["data"]), x["price"]))
        lines.append(f"**{X.region_name(region)}** · 💰 **{c.gold:,} Cr** · {len(others)} listing"
                     f"{'s' if len(others) != 1 else ''} from other pilots")
        for x in others[:15]:
            lines.append(f"• **{X.thing_name(x['kind'], x['item'], x['data'])}** ×{x['qty']:,} · **{x['price']:,} Cr** "
                         f"each · {STATIONS[x['station']]['name']} · {x['seller_name']}")
        if len(others) > 15:
            lines.append(f"-# …and {len(others) - 15} more in the menu.")
        if not others:
            lines.append("Nobody else is selling anything in this region right now.")
    if mine:
        lines += ["", f"**Your listings** ({len(mine)}/{X.MAX_LISTINGS})"]
        for x in mine:
            lines.append(f"• {X.thing_name(x['kind'], x['item'], x['data'])} ×{x['qty']:,} at {x['price']:,} Cr · "
                         f"{STATIONS[x['station']]['name']} ({X.region_name(x['region'])}) · ends "
                         f"<t:{int(x['expires'])}:R> · {X.eta_text(x)}")
    lines.append(f"\n-# Sell what you make or find: list it from this station's storage at your price (fee "
                 f"{X.LIST_FEE:.0%} up front, {X.SALES_TAX:.0%} tax on sales). Pilots docked anywhere in the same "
                 "region can buy it, and it goes into their storage at the station it was listed at. NPC buyers take "
                 "ship parts, gear, supplies and ships slowly, at about what a crafted one is worth (faster if you "
                 "undercut that); blueprints only sell to players. Your credits are paid when you open the Exchange.")
    items: list[discord.ui.Item] = []
    if region and not lock:
        if others:
            cheapest = sorted(others, key=lambda x: x["price"] / max(1, X.value(x["kind"], x["item"], x["data"])))
            items.append(NavSelect("ex_pick", [discord.SelectOption(
                label=f"{X.thing_name(x['kind'], x['item'], x['data'])} · {x['price']:,} Cr"[:100], value=str(x["id"]),
                emoji="🛒", description=f"×{x['qty']:,} at {STATIONS[x['station']]['name']} · {x['seller_name']}"[:100])
                for x in cheapest][:25], placeholder="Buy…", row=0))
        stock = X.listable(c) if U.has_service(c, "market") else []
        things = [s for s in stock if not s[0].startswith("g-")]
        goods = [s for s in stock if s[0].startswith("g-")]
        if things:
            items.append(NavSelect("ex_sell", [discord.SelectOption(
                label=f"Sell: {name}"[:100], value=code, emoji="🏷️", description=f"{n:,} here")
                for code, name, n in things][:25], placeholder="Sell gear, modules, blueprints or a ship…", row=1))
        if goods:
            items.append(NavSelect("ex_sellg", [discord.SelectOption(
                label=f"Sell: {name}"[:100], value=code, emoji="📦", description=f"{n:,} in your hangar and hold")
                for code, name, n in sorted(goods, key=lambda s: -s[2])][:25], placeholder="Sell goods (ore, minerals, colony goods…)…", row=3))
    if mine:
        items.append(NavSelect("ex_cancel", [discord.SelectOption(
            label=f"Cancel: {X.thing_name(x['kind'], x['item'], x['data'])}"[:100], value=str(x["id"]), emoji="✖️",
            description=f"×{x['qty']:,} at {x['price']:,} Cr · {STATIONS[x['station']]['name']}"[:100]) for x in mine][:25],
            placeholder="Cancel one of your listings…", row=2))
    items.append(NavButton("exchange", label="Refresh", emoji="🔄", row=4))
    if c.docked:
        items.append(NavButton("ptrade", label="Trade with a pilot", emoji="🤝", row=4))
    if c.docked:
        items.append(NavButton("storage", label="Station storage", emoji="📦", row=4))
    items.append(NavButton("hub", row=4, **BACK))
    return embed_screen("🏪 Exchange", "\n".join(lines), nav_view(*items), S.join(lock, note), EXCH)


def exchange_buy_screen(bot, c, listing_id, note: str | None = None) -> dict:
    S = _st()
    x = bot.db.listing(listing_id)
    if not x or x["qty"] <= 0:
        return exchange_screen(bot, c, S.join(note, "That listing is gone."))
    st = STATIONS[x["station"]]
    lines = [f"**{X.thing_name(x['kind'], x['item'], x['data'])}** · ×{x['qty']:,} at **{x['price']:,} Cr** each · "
             f"sold by {x['seller_name']}",
             f"📍 At **{st['name']}** ({SYSTEMS[st['system']]['name']}): what you buy goes into your storage there.",
             f"Worth about {X.value(x['kind'], x['item'], x['data']):,} Cr (what NPC buyers pay) · "
             f"💰 you have **{c.gold:,} Cr**"]
    if x["kind"] == "ship":
        fit = x["data"].get("upgrades", []) + x["data"].get("rigs", [])
        if fit:
            lines.append("Comes fitted: " + ", ".join(PARTS[p]["name"] for p in fit))
    items: list[discord.ui.Item] = []
    for q in sorted({1, min(5, x["qty"]), x["qty"]}):
        items.append(NavButton("ex_buy", f"{x['id']}-{q}", label=f"Buy {q:,} · {q * x['price']:,} Cr", emoji="🛒",
                               row=0, style=discord.ButtonStyle.success, disabled=c.gold < q * x["price"]))
    items.append(NavButton("exchange", label="Back to the Exchange", emoji="🏪", row=1))
    return embed_screen("🏪 Exchange · buy", "\n".join(lines), nav_view(*items), note, EXCH)


def exchange_sell_screen(bot, c, code: str, note: str | None = None) -> dict:
    S = _st()
    d = X.describe(c, code)
    if not d:
        return exchange_screen(bot, c, S.join(note, "That isn't in this station's storage any more."))
    kind, item, data, have = d
    val = X.value(kind, item, data)
    npc = X.demand_class(kind, item)
    lines = [f"**{X.thing_name(kind, item, data)}** · you have {have:,} here · worth about **{val:,} Cr** each",
             f"Listing in **{X.region_name(X.region_of(c.docked))}** · fee {X.LIST_FEE:.0%} up front · "
             f"{X.SALES_TAX:.0%} tax on sales",
             (f"Pick a price. Nearer the value sells faster to NPC buyers; over {X.NPC_MAX:.0%} of it, only players "
              "will buy.") if npc else "Only other players buy this here: price it for them."]
    opts, seen = [], set()
    for q in ((have, 1) if have > 1 else (1,)):
        for f in X.PRICE_STEPS:
            price = max(1, round(val * f))
            if (q, price) in seen:  # cheap things: two steps can round to one price
                continue
            seen.add((q, price))
            eta = X.eta_text({"kind": kind, "item": item, "price": price, "qty": q})
            opts.append(discord.SelectOption(label=f"List {q:,} at {price:,} Cr each ({_pct(f)})"[:100],
                                             value=f"{code}~{q}~{price}", emoji="🏷️", description=eta[:100]))
    items = [NavSelect("ex_list", opts[:25], placeholder="List at…", row=0),
             NavButton("exchange", label="Back to the Exchange", emoji="🏪", row=1)]
    return embed_screen("🏪 Exchange · sell", "\n".join(lines), nav_view(*items), note, EXCH)


@action("exchange")
async def _exchange(interaction, arg):
    bot = interaction.client
    c, note = _st().load(bot, interaction.user.id)
    if not c:
        return await _st().with_char(interaction, lambda c, n: None)
    paid = X.collect(bot.db, c, time.time())
    if paid:
        bot.db.save(c)
    await show(interaction, lambda: exchange_screen(bot, c, _st().join(note, *paid)))


@action("ex_pick")
async def _ex_pick(interaction, arg):
    bot = interaction.client
    await _st().with_char(interaction, lambda c, n: exchange_buy_screen(bot, c, arg, n))


@action("ex_buy")
async def _ex_buy(interaction, arg):
    bot = interaction.client
    lid, _, q = arg.partition("-")
    await _st().act(interaction, lambda c: X.buy(bot.db, c, lid, int(q) if q.isdigit() else 1, time.time()),
                    lambda c, n: exchange_screen(bot, c, n))


@action("ex_sell")
@action("ex_sellg")
async def _ex_sell(interaction, arg):
    bot = interaction.client
    await _st().with_char(interaction, lambda c, n: exchange_sell_screen(bot, c, arg, n))


@action("ex_list")
async def _ex_list(interaction, arg):
    bot = interaction.client
    code, q, price = (arg.split("~") + ["", "", ""])[:3]
    await _st().act(interaction, lambda c: X.create(bot.db, c, code, int(q) if q.isdigit() else 1,
                                                    int(price) if price.isdigit() else 0, time.time()),
                    lambda c, n: exchange_screen(bot, c, n))


@action("ex_cancel")
async def _ex_cancel(interaction, arg):
    bot = interaction.client
    await _st().act(interaction, lambda c: X.cancel(bot.db, c, arg, time.time()), lambda c, n: exchange_screen(bot, c, n))


# ================================================================ 🤝 direct trades between pilots at one station
TRADE = discord.Color.from_rgb(120, 200, 190)


def ptrade_screen(bot, c, note: str | None = None) -> dict:
    S = _st()
    lock = S.needs_ship(c)
    now = time.time()
    notes = TD.expire(bot.db, c, now)
    if notes:
        bot.db.save(c)
    here = TD.pilots_here(bot.db, c)
    mine = bot.db.trades_of(c.user_id)
    incoming = [t for t in mine if t["to_id"] == c.user_id]
    outgoing = [t for t in mine if t["from_id"] == c.user_id]
    lines = []
    if not c.docked:
        lines.append("Dock at a station to trade with pilots docked there.")
    else:
        lines.append(f"**{U.station(c)['name']}** · 💰 **{c.gold:,} Cr** · docked here: "
                     + (", ".join(f"**{p.name}**" for p in here) if here else "nobody else right now"))
    if incoming:
        lines += ["", "**Offers to you**"]
        for t in incoming:
            where = "" if t["station"] == c.docked else f" · at {STATIONS[t['station']]['name']} (dock there to accept)"
            lines.append(f"• From **{t['from_name']}**: {TD.offer_text(t)} · lapses <t:{int(t['expires'])}:R>{where}")
    if outgoing:
        lines += ["", f"**Your offers** ({len(outgoing)}/{TD.MAX_OFFERS})"]
        for t in outgoing:
            lines.append(f"• To **{t['to_name']}**: {TD.offer_text(t)} · {STATIONS[t['station']]['name']} · lapses "
                         f"<t:{int(t['expires'])}:R>")
    lines.append("\n-# Trade straight with another pilot docked at this station: offer something from your storage "
                 "here (or credits) at a price you type, 0 for a gift. It's held until they accept or decline, and "
                 f"lapses after {TD.TRADE_HOURS} h. You both have to be docked here for the deal to go through. "
                 "No fees or tax.")
    items: list[discord.ui.Item] = []
    if not lock:
        answer = []
        for t in incoming:
            if t["station"] == c.docked:
                answer.append(discord.SelectOption(label=f"Accept: {TD.thing_text(t)}"[:100], value=f"ok.{t['id']}",
                                                   emoji="✅", description=(f"Pay {t['price']:,} Cr to {t['from_name']}"
                                                                           if t["price"] else
                                                                           f"A gift from {t['from_name']}")[:100]))
            answer.append(discord.SelectOption(label=f"Decline: {TD.thing_text(t)}"[:100], value=f"no.{t['id']}",
                                               emoji="✖️", description=f"From {t['from_name']}"[:100]))
        if answer:
            items.append(NavSelect("ptr_answer", answer[:25], placeholder="Answer an offer…", row=0))
        if here:
            stock = [(code, name, n) for code, name, n in X.listable(c)]
            opts = [discord.SelectOption(label="Credits", value="cr", emoji="💰", description=f"You have {c.gold:,} Cr")]
            opts += [discord.SelectOption(label=f"Offer: {name}"[:100], value=code, emoji="🤝",
                                          description=f"{n:,} here") for code, name, n in stock if not code.startswith("g-")]
            items.append(NavSelect("ptr_pick", opts[:25], placeholder="Offer something to a pilot here…", row=1))
            goods = sorted((s for s in stock if s[0].startswith("g-")), key=lambda s: -s[2])
            if goods:
                items.append(NavSelect("ptr_pickg", [discord.SelectOption(
                    label=f"Offer: {name}"[:100], value=code, emoji="📦", description=f"{n:,} in your hangar and hold")
                    for code, name, n in goods][:25], placeholder="Offer goods (ore, minerals, colony goods…)…", row=3))
        if outgoing:
            items.append(NavSelect("ptr_cancel", [discord.SelectOption(
                label=f"Cancel: {TD.thing_text(t)}"[:100], value=f"no.{t['id']}", emoji="↩️",
                description=f"To {t['to_name']}"[:100]) for t in outgoing], placeholder="Cancel one of your offers…",
                row=2))
    items.append(NavButton("ptrade", label="Refresh", emoji="🔄", row=4))
    if c.docked:
        items.append(NavButton("storage", label="Station storage", emoji="📦", row=4))
    items.append(NavButton("hub", row=4, **BACK))
    return embed_screen("🤝 Trade", "\n".join(lines), nav_view(*items), S.join(lock, note, *notes), TRADE)


def ptrade_to_screen(bot, c, code: str, note: str | None = None) -> dict:
    """Who gets the offer."""
    here = TD.pilots_here(bot.db, c)
    if not here:
        return ptrade_screen(bot, c, _st().join(note, "Nobody else is docked here any more."))
    what = "credits" if code == "cr" else next((name for cd, name, n in X.listable(c) if cd == code), None)
    if not what:
        return ptrade_screen(bot, c, _st().join(note, "That isn't in this station's storage any more."))
    items = [NavSelect("ptr_to", [discord.SelectOption(label=p.name[:100], value=f"{code}~{p.user_id}", emoji="🧑‍🚀",
                                                       description=f"Lv {p.level} · docked here")
                                  for p in here][:25], placeholder="Offer it to…", row=0),
             NavButton("ptrade", label="Back", emoji="⬅️", row=1)]
    return embed_screen("🤝 Trade", f"Who should get **{what}**? Next you'll type the price.", nav_view(*items), note,
                        TRADE)


class TradeModal(discord.ui.Modal, title="Make an offer"):
    def __init__(self, bot, code: str, to_id: int, have: int, name: str):
        super().__init__()
        self.bot, self.code, self.to_id = bot, code, to_id
        self.qty = None
        if code == "cr":
            self.qty = discord.ui.TextInput(label="How many credits to give", default="100", max_length=12)
        elif have > 1:
            self.qty = discord.ui.TextInput(label=f"How many (you have {have:,})"[:45], default=str(have), max_length=9)
        if self.qty:
            self.add_item(self.qty)
        self.price = None
        if code != "cr":
            self.price = discord.ui.TextInput(label=f"Price for all of it, in Cr (0 = gift)"[:45], default="0",
                                              max_length=12)
            self.add_item(self.price)

    async def on_submit(self, interaction: discord.Interaction):
        def num(field, fallback):
            raw = str(field.value).replace(",", "").replace(" ", "").strip() if field else ""
            return int(raw) if raw.isdigit() else fallback
        qty, price = num(self.qty, 1), num(self.price, 0)
        bot = self.bot
        c, note = _st().load(bot, interaction.user.id)
        if not c:
            return await _st().with_char(interaction, lambda c, n: None)
        ok, msg = TD.make_offer(bot.db, c, self.code, self.to_id, qty, price, time.time())
        if ok:
            bot.db.save(c)
        await show(interaction, lambda: ptrade_screen(bot, c, _st().join(note, ("✅ " if ok else "❌ ") + msg)))


@action("ptrade")
async def _ptrade(interaction, arg):
    bot = interaction.client
    await _st().with_char(interaction, lambda c, n: ptrade_screen(bot, c, n))


@action("ptr_pick")
@action("ptr_pickg")
async def _ptr_pick(interaction, arg):
    bot = interaction.client
    await _st().with_char(interaction, lambda c, n: ptrade_to_screen(bot, c, arg, n))


@action("ptr_to")
async def _ptr_to(interaction, arg):
    bot = interaction.client
    code, _, uid = arg.partition("~")
    c = bot.db.get(interaction.user.id)
    if not c or not uid.isdigit():
        return await _st().with_char(interaction, lambda c, n: ptrade_screen(bot, c, n))
    if code == "cr":
        have, name = c.gold, "credits"
    else:
        d = X.describe(c, code)
        if not d:
            return await _st().with_char(interaction, lambda c, n: ptrade_screen(
                bot, c, _st().join(n, "That isn't in this station's storage any more.")))
        have, name = d[3], X.thing_name(d[0], d[1], d[2])
    await interaction.response.send_modal(TradeModal(bot, code, int(uid), have, name))


@action("ptr_answer")
@action("ptr_cancel")
async def _ptr_answer(interaction, arg):
    bot = interaction.client
    kind, _, tid = arg.partition(".")
    fn = (lambda c: TD.accept(bot.db, c, tid, time.time())) if kind == "ok" else (lambda c: TD.decline(bot.db, c, tid))
    await _st().act(interaction, fn, lambda c, n: ptrade_screen(bot, c, n))
