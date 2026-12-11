"""Portfolio analysis — pure functions over priced holdings.

Inputs are plain dicts; nothing here touches the network, so the rules are
easy to test and easy to explain to a user:

  * value of a holding        = balance x live CoinGecko price
  * 24h P&L of a holding     = value_now - value_now / (1 + change_24h)
  * concentration alert      = one token is more than 50% of the wallet
  * big-move alert           = a token moved more than 20% in 24h
  * dust note                = tokens CoinGecko cannot price (usually
                               airdrop spam) are listed, never valued

The "wallet shape" is a one-line verdict a non-crypto person can read:
CONCENTRATED / BALANCED / MOSTLY STABLE / MOSTLY UNPRICED / EMPTY.
"""
import math

CONCENTRATION_PCT = 50.0   # one token above this share of the wallet = alert
BIG_MOVE_PCT = 20.0        # |24h change| above this = alert
DUST_USD = 1.0             # holdings below this value are dust: counted in
                           # the total, listed separately, not in the table
STABLECOINS = {"USDC", "USDT", "USD1", "PYUSD", "USDS", "DAI", "FDUSD",
               "USDe", "JUPUSD", "USDH", "UXD"}


def is_stable(holding):
    """A holding counts as a stablecoin if it is a known USD stable, or its
    symbol ends in USD and its live price sits within 5% of $1."""
    if holding["symbol"] in STABLECOINS:
        return True
    price = holding.get("price_usd")
    return (
        holding["symbol"].endswith("USD")
        and price is not None
        and 0.95 <= price <= 1.05
    )


def build_holdings(sol_balance, sol_quote, token_accounts, quotes):
    """Attach live prices to on-chain balances.

    sol_quote: dict from CoinGecko /simple/price for "solana"
               (usd, usd_24h_change) or None.
    quotes:    dict {mint: {"price_usd", "change_24h_pct", "volume_24h_usd",
               "market_cap_usd", "name", "symbol"}} — one entry per mint
               CoinGecko could price. Mints without a quote are unpriced.

    Returns (holdings, unpriced) where a holding is:
    {mint, symbol, name, balance, price_usd, change_24h_pct, value_usd,
     pnl_24h_usd, share_pct (filled in by analyze), source}
    and an unpriced entry is {mint, balance}.
    """
    holdings = []
    if sol_balance is not None and sol_balance > 0:
        price = (sol_quote or {}).get("usd")
        change = (sol_quote or {}).get("usd_24h_change")
        if price:
            holdings.append(
                {
                    "mint": "SOL (native)",
                    "symbol": "SOL",
                    "name": "Solana",
                    "balance": sol_balance,
                    "price_usd": price,
                    "change_24h_pct": change,
                    "value_usd": sol_balance * price,
                    "source": "coingecko:simple/price",
                }
            )
    for acct in token_accounts:
        mint = acct["mint"]
        quote = quotes.get(mint)
        if not quote or quote.get("price_usd") is None:
            continue  # unpriced: handled by the caller, never valued
        holdings.append(
            {
                "mint": mint,
                "symbol": quote["symbol"],
                "name": quote["name"],
                "balance": acct["amount"],
                "price_usd": quote["price_usd"],
                "change_24h_pct": quote.get("change_24h_pct"),
                "value_usd": acct["amount"] * quote["price_usd"],
                "volume_24h_usd": quote.get("volume_24h_usd"),
                "market_cap_usd": quote.get("market_cap_usd"),
                "source": "coingecko:simple/price",
            }
        )
    priced_mints = {h["mint"] for h in holdings}
    unpriced = [
        {"mint": a["mint"], "balance": a["amount"]}
        for a in token_accounts
        if a["mint"] not in priced_mints
    ]
    return holdings, unpriced


def analyze(holdings, unpriced):
    """Totals, allocation, 24h P&L, alerts, wallet shape, plain summary."""
    total = sum(h["value_usd"] for h in holdings)
    for h in holdings:
        h["share_pct"] = (h["value_usd"] / total * 100) if total else 0.0
        change = h.get("change_24h_pct")
        if change is None:
            h["pnl_24h_usd"] = None
        else:
            # value 24h ago ~= value_now / (1 + change); P&L = difference.
            h["pnl_24h_usd"] = h["value_usd"] - h["value_usd"] / (1 + change / 100.0)
    pnl_total = sum(
        h["pnl_24h_usd"] for h in holdings if h.get("pnl_24h_usd") is not None
    )
    pnl_pct = (pnl_total / (total - pnl_total) * 100) if (total - pnl_total) > 0 else None

    alerts = []
    holdings_sorted = sorted(holdings, key=lambda h: -h["value_usd"])
    if holdings_sorted:
        top = holdings_sorted[0]
        # A stablecoin dominating the wallet is not a concentration risk
        # in the same way — it barely moves. Only flag volatile holdings.
        if top["share_pct"] > CONCENTRATION_PCT and not is_stable(top):
            alerts.append(
                {
                    "level": "high",
                    "kind": "concentration",
                    "text": (
                        f"{top['symbol']} is {top['share_pct']:.0f}% of this wallet "
                        f"(${top['value_usd']:,.0f} of ${total:,.0f}). If {top['symbol']} "
                        f"falls, almost the whole wallet falls with it."
                    ),
                }
            )
    for h in holdings_sorted:
        change = h.get("change_24h_pct")
        if change is not None and abs(change) >= BIG_MOVE_PCT:
            direction = "fell" if change < 0 else "jumped"
            alerts.append(
                {
                    "level": "high" if change < 0 else "medium",
                    "kind": "big_move",
                    "text": (
                        f"{h['symbol']} {direction} {abs(change):.1f}% in the last 24h "
                        f"(${h['value_usd']:,.0f} in this wallet)."
                    ),
                }
            )
    stable_value = sum(
        h["value_usd"] for h in holdings if is_stable(h)
    )
    stable_pct = (stable_value / total * 100) if total else 0.0
    if unpriced:
        alerts.append(
            {
                "level": "info",
                "kind": "unpriced",
                "text": (
                    f"{len(unpriced)} token(s) in this wallet have no CoinGecko "
                    f"price, so they are not counted in the total. Most such "
                    f"tokens are airdrop spam — never interact with a token "
                    f"just because it appeared in your wallet."
                ),
            }
        )

    if not holdings:
        shape = "EMPTY"
    elif unpriced and total == 0:
        shape = "MOSTLY UNPRICED"
    elif stable_pct >= 80:
        shape = "MOSTLY STABLE"
    elif holdings_sorted and holdings_sorted[0]["share_pct"] > CONCENTRATION_PCT:
        shape = "CONCENTRATED"
    else:
        shape = "BALANCED"

    # --- plain-language summary ("what changed") ---
    summary = []
    if not holdings:
        summary.append("This wallet holds nothing POCKET can price right now.")
    else:
        summary.append(
            f"This wallet is worth ${total:,.2f} across {len(holdings)} priced holding(s)."
        )
        if pnl_pct is not None:
            direction = "up" if pnl_total >= 0 else "down"
            summary.append(
                f"In the last 24 hours it went {direction} "
                f"${abs(pnl_total):,.2f} ({abs(pnl_pct):.1f}%)."
            )
        if holdings_sorted:
            top = holdings_sorted[0]
            summary.append(
                f"The biggest holding is {top['symbol']} at "
                f"${top['value_usd']:,.2f} ({top['share_pct']:.0f}% of the wallet)."
            )
        movers = [
            h for h in holdings_sorted
            if h.get("change_24h_pct") is not None and abs(h["change_24h_pct"]) >= 5
        ]
        for h in movers[:3]:
            direction = "up" if h["change_24h_pct"] >= 0 else "down"
            summary.append(
                f"{h['symbol']} is {direction} {abs(h['change_24h_pct']):.1f}% in 24h."
            )
        if stable_pct >= 50:
            summary.append(
                f"{stable_pct:.0f}% of the wallet sits in stablecoins — "
                f"it barely moves with the market."
            )
        if unpriced:
            summary.append(
                f"{len(unpriced)} token(s) could not be priced and are not in the total."
            )
    return {
        "holdings": holdings_sorted,
        "display_holdings": [h for h in holdings_sorted if h["value_usd"] >= DUST_USD],
        "dust_holdings": [h for h in holdings_sorted if h["value_usd"] < DUST_USD],
        "unpriced": unpriced,
        "total_usd": total,
        "pnl_24h_usd": pnl_total,
        "pnl_24h_pct": pnl_pct,
        "stable_value_usd": stable_value,
        "stable_pct": stable_pct,
        "alerts": alerts,
        "shape": shape,
        "summary": summary,
    }


def diff_against_previous(current, previous):
    """What changed since the last snapshot (same wallet).

    previous: the JSON snapshot saved by the last run, or None.
    Returns a list of plain-language lines (empty on first run).
    """
    if not previous:
        return []
    lines = []
    prev_total = previous.get("total_usd") or 0
    delta = current["total_usd"] - prev_total
    if prev_total > 0:
        lines.append(
            f"Since the last check the wallet moved "
            f"${delta:+,.2f} ({delta / prev_total * 100:+.1f}%)."
        )
    prev_hold = {h["symbol"]: h for h in previous.get("holdings", [])}
    cur_syms = {h["symbol"] for h in current["holdings"]}
    for h in current["holdings"]:
        prev = prev_hold.get(h["symbol"])
        if prev is None:
            lines.append(
                f"New holding: {h['symbol']} (${h['value_usd']:,.2f})."
            )
        else:
            d = h["value_usd"] - prev.get("value_usd", 0)
            if abs(d) >= 1.0:
                lines.append(
                    f"{h['symbol']}: ${prev.get('value_usd', 0):,.2f} -> "
                    f"${h['value_usd']:,.2f} ({d:+,.2f})."
                )
    for sym in prev_hold:
        if sym not in cur_syms:
            lines.append(f"{sym} is gone from the wallet since the last check.")
    return lines
