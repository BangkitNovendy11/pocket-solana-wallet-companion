"""Report builder — turns an analysis into a Markdown report a non-crypto
person can read. Every dollar figure links to the data behind it:
CoinGecko for prices, Solscan for the wallet and each token.
"""
from datetime import datetime, timezone

SOLSCAN_WALLET = "https://solscan.io/account/{}"
SOLSCAN_TOKEN = "https://solscan.io/token/{}"
COINGECKO_ATTRIBUTION = "Market data: [CoinGecko API](https://www.coingecko.com/en/api)"


def short_addr(addr, head=6, tail=4):
    if len(addr) <= head + tail:
        return addr
    return f"{addr[:head]}...{addr[-tail:]}"


def _fmt_usd(value):
    if value is None:
        return "n/a"
    if abs(value) >= 1000:
        return f"${value:,.0f}"
    return f"${value:,.2f}"


def _fmt_pct(value):
    if value is None:
        return "n/a"
    sign = "+" if value >= 0 else ""
    return f"{sign}{value:.1f}%"


def build_report(wallet, analysis, changed_lines, generated_at=None):
    ts = generated_at or datetime.now(timezone.utc).isoformat()
    holdings = analysis["holdings"]
    total = analysis["total_usd"]
    lines = []
    lines.append(f"# POCKET — Wallet Report for `{short_addr(wallet)}`")
    lines.append("")
    lines.append(f"Wallet: [{wallet}]({SOLSCAN_WALLET.format(wallet)})")
    lines.append(f"Generated: {ts} (UTC) — prices live from CoinGecko at run time.")
    lines.append("")
    lines.append("## In plain English")
    lines.append("")
    for s in analysis["summary"]:
        lines.append(f"- {s}")
    if changed_lines:
        lines.append("")
        lines.append("### What changed since the last check")
        lines.append("")
        for s in changed_lines:
            lines.append(f"- {s}")
    lines.append("")
    lines.append("## The wallet at a glance")
    lines.append("")
    lines.append(f"- **Total value:** {_fmt_usd(total)}")
    pnl = analysis["pnl_24h_usd"]
    pnl_pct = analysis["pnl_24h_pct"]
    if pnl is not None:
        lines.append(
            f"- **Last 24 hours:** {_fmt_usd(pnl)} ({_fmt_pct(pnl_pct)})"
        )
    pnl_7d = analysis.get("pnl_7d_usd")
    if pnl_7d is not None:
        lines.append(
            f"- **Last 7 days:** {_fmt_usd(pnl_7d)} "
            f"({_fmt_pct(analysis.get('pnl_7d_pct'))})"
        )
    lines.append(f"- **Priced holdings:** {len(holdings)}")
    lines.append(
        f"- **Stablecoins:** {_fmt_usd(analysis['stable_value_usd'])} "
        f"({analysis['stable_pct']:.0f}% of the wallet)"
    )
    lines.append(f"- **Wallet shape:** {analysis['shape']}")
    lines.append("")
    if holdings:
        show_7d = any(
            h.get("change_7d_pct") is not None
            for h in analysis["display_holdings"]
        )
        lines.append("## Holdings")
        lines.append("")
        if show_7d:
            lines.append("| Token | Balance | Price | 24h | 7d | Value | Share |")
            lines.append("|---|---|---|---|---|---|---|")
        else:
            lines.append("| Token | Balance | Price | 24h | Value | Share |")
            lines.append("|---|---|---|---|---|---|")
        for h in analysis["display_holdings"]:
            mint_link = (
                h["mint"]
                if h["mint"] == "SOL (native)"
                else f"[{h['symbol']}]({SOLSCAN_TOKEN.format(h['mint'])})"
            )
            row = (
                f"| {mint_link} | {h['balance']:,.4g} | {_fmt_usd(h['price_usd'])} "
                f"| {_fmt_pct(h.get('change_24h_pct'))} "
            )
            if show_7d:
                row += f"| {_fmt_pct(h.get('change_7d_pct'))} "
            row += f"| {_fmt_usd(h['value_usd'])} | {h['share_pct']:.1f}% |"
            lines.append(row)
        lines.append("")
        # Market context for the biggest holdings: where each token sits
        # in the market, in words a non-trader can use.
        context = [
            h for h in analysis["display_holdings"]
            if h.get("market_cap_rank") or h.get("ath_change_pct") is not None
        ][:5]
        if context:
            lines.append("### Market context")
            lines.append("")
            for h in context:
                bits = []
                if h.get("market_cap_rank"):
                    bits.append(f"#{h['market_cap_rank']} by market cap")
                ath = h.get("ath_change_pct")
                if ath is not None:
                    bits.append(
                        f"{abs(ath):.0f}% below its all-time high"
                        if ath < 0
                        else "at its all-time high"
                    )
                if bits:
                    lines.append(f"- **{h['symbol']}** — {', '.join(bits)}.")
            lines.append("")
        dust = analysis.get("dust_holdings") or []
        if dust:
            dust_total = sum(h["value_usd"] for h in dust)
            lines.append(
                f"Plus {len(dust)} tiny holding(s) under $1 each "
                f"(total {_fmt_usd(dust_total)}) — counted in the total above, "
                f"not listed one by one."
            )
            lines.append("")
    if analysis["alerts"]:
        lines.append("## Watch out for")
        lines.append("")
        for a in analysis["alerts"]:
            mark = {"high": "🔴", "medium": "🟡", "info": "ℹ️"}.get(a["level"], "")
            lines.append(f"- {mark} {a['text']}")
        lines.append("")
    illiquid = analysis.get("illiquid") or []
    if illiquid:
        lines.append("## Priced on paper, not counted (almost no trading)")
        lines.append("")
        lines.append(
            "These tokens have a nominal CoinGecko price, but so little "
            "real trading behind it that the value could not actually be "
            "sold. POCKET lists them here instead of inflating the total "
            "— some wallet apps count them and flatter the balance."
        )
        lines.append("")
        for i in sorted(illiquid, key=lambda x: -x["nominal_value_usd"])[:20]:
            lines.append(
                f"- [{short_addr(i['mint'])}]({SOLSCAN_TOKEN.format(i['mint'])}) "
                f"— balance {i['balance']:,.4g}, nominal "
                f"{_fmt_usd(i['nominal_value_usd'])}, but only "
                f"{_fmt_usd(i.get('volume_24h_usd') or 0)} traded in 24h"
            )
        if len(illiquid) > 20:
            lines.append(f"- ...and {len(illiquid) - 20} more.")
        lines.append("")
    if analysis["unpriced"]:
        lines.append("## Tokens without a price (not counted)")
        lines.append("")
        lines.append(
            "These tokens sit in the wallet but CoinGecko has no price for "
            "them, so POCKET values them at $0 rather than guessing. "
            "Most are airdrop spam — do not interact with them."
        )
        lines.append("")
        for u in analysis["unpriced"][:20]:
            lines.append(
                f"- [{short_addr(u['mint'])}]({SOLSCAN_TOKEN.format(u['mint'])}) "
                f"— balance {u['balance']:,.4g}"
            )
        if len(analysis["unpriced"]) > 20:
            lines.append(f"- ...and {len(analysis['unpriced']) - 20} more.")
        lines.append("")
    lines.append("## How this was made")
    lines.append("")
    lines.append(
        "- Token balances were read from Solana mainnet RPC "
        "(`getTokenAccountsByOwner` + `getBalance`) — read-only, no wallet "
        "connection, no transaction, no private key."
    )
    lines.append(
        "- Every price, 24h change and market cap comes from the "
        "[CoinGecko API](https://www.coingecko.com/en/api): "
        "`GET /coins/list?include_platform=true` maps each Solana mint to "
        "its CoinGecko coin, and one batched `GET /simple/price` call "
        "prices them all (plus SOL) live. The per-token endpoint "
        "(`/simple/token_price/solana`) allows only one address per call "
        "on the free tier, so POCKET deliberately uses the batched route."
    )
    plan = analysis.get("data_plan")
    if plan in ("pro", "demo"):
        lines.append(
            "- With an API key set, one more batched `GET /coins/markets` "
            "call adds each holding's 7-day move, distance from its "
            "all-time high and market-cap rank."
        )
    if plan == "pro":
        lines.append(
            "- With a Pro/Analyst key, mints that `/coins/list` does not "
            "know are also checked via batched "
            "`GET /simple/token_price/solana`. A token only joins the "
            "total if real trading backs its price (at least $1,000 of "
            "24h volume and $10,000 market cap); nominal spam prices "
            "are listed separately, never counted."
        )
    lines.append(
        "- 24h P&L is estimated from the live 24h price change: "
        "value now minus value now / (1 + change). It is an estimate, "
        "not an audited statement."
    )
    lines.append("")
    lines.append(f"*{COINGECKO_ATTRIBUTION}. POCKET is a wallet companion, not financial advice.*")
    lines.append("")
    return "\n".join(lines)
