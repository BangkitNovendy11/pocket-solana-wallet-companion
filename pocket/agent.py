"""POCKET agent — autonomous loop per wallet:
  plan    -> validate the wallet address, load the previous snapshot (if any)
  execute -> read token accounts + SOL balance from Solana RPC, price every
             holding live with the CoinGecko API, resolve names
  iterate -> analyze allocation / 24h P&L / alerts, diff against the last
             snapshot ("what changed"), write the report + new snapshot
"""
import json
import os
import re
from datetime import datetime, timezone

from .coingecko import CoinGeckoClient, CoinGeckoError
from .portfolio import (
    analyze,
    build_holdings,
    diff_against_previous,
    passes_liquidity,
)
from .report import build_report, short_addr
from .solana import SolanaClient, SolanaError

BASE58_RE = re.compile(r"^[1-9A-HJ-NP-Za-km-z]{32,44}$")


class AgentError(Exception):
    pass


class PocketAgent:
    def __init__(self, coingecko=None, solana=None, out_dir="reports"):
        self.cg = coingecko or CoinGeckoClient()
        self.sol = solana or SolanaClient()
        self.out_dir = out_dir
        os.makedirs(out_dir, exist_ok=True)

    def _snapshot_path(self, wallet):
        return os.path.join(self.out_dir, f"{short_addr(wallet, 6, 4).replace('...', '-')}-latest.json")

    def _load_snapshot(self, wallet):
        path = self._snapshot_path(wallet)
        if not os.path.exists(path):
            return None
        try:
            with open(path) as f:
                return json.load(f)
        except Exception:
            return None

    def run(self, wallet, verbose=True):
        def log(msg):
            if verbose:
                print(msg, flush=True)

        wallet = wallet.strip()
        if not BASE58_RE.match(wallet):
            raise AgentError(f"{wallet!r} is not a Solana wallet address.")
        previous = self._load_snapshot(wallet)
        log(f"[plan] wallet {short_addr(wallet)} (previous snapshot: {'yes' if previous else 'no — first run'})")

        log("[execute] reading token accounts + SOL balance from Solana RPC ...")
        try:
            accounts = self.sol.token_accounts(wallet)
            sol_balance = self.sol.sol_balance(wallet)
        except SolanaError as exc:
            raise AgentError(f"Solana RPC failed: {exc}")
        log(f"[execute] -> {len(accounts)} token account(s) with a balance, {sol_balance} SOL")
        if not accounts and (sol_balance is None or sol_balance == 0):
            log("[execute] wallet looks empty on-chain; continuing with what we have")

        log(f"[execute] pricing holdings live with the CoinGecko API "
            f"({self.cg.plan} tier) ...")
        mints = [a["mint"] for a in accounts]
        illiquid = []
        try:
            resolved = self.cg.resolve_mints(mints)
            ids = ["solana"] + [c["id"] for c in resolved.values()]
            prices = self.cg.simple_prices(ids)
            # With a key, one extra batched /coins/markets call adds the
            # context a wallet owner actually asks about: 7d/30d move,
            # distance from the all-time high, market-cap rank.
            market_ctx = {}
            if self.cg.plan in ("pro", "demo"):
                market_ctx = self.cg.markets(ids)
            # A Pro/Analyst key also prices many contract addresses per
            # call, so mints /coins/list does not know can be checked
            # instead of written off. A liquidity guardrail keeps
            # nominal spam prices out of the total (see portfolio.py).
            if self.cg.plan == "pro":
                unknown = [m for m in mints if m not in resolved]
                if unknown:
                    extra = self.cg.token_prices(unknown)
                    balances = {a["mint"]: a["amount"] for a in accounts}
                    for mint, quote in extra.items():
                        if passes_liquidity(quote):
                            coin = self.cg.coin_by_contract(mint) or {}
                            quote = dict(quote)
                            quote["name"] = coin.get("name") or "Unknown token"
                            quote["symbol"] = (
                                coin.get("symbol") or "???"
                            ).upper()
                            quote["source"] = "coingecko:simple/token_price"
                            quotes_extra = quote
                            resolved[mint] = {
                                "id": coin.get("id"),
                                "symbol": quote["symbol"],
                                "name": quote["name"],
                            }
                            prices.setdefault(f"mint:{mint}", quotes_extra)
                        else:
                            illiquid.append(
                                {
                                    "mint": mint,
                                    "balance": balances.get(mint, 0),
                                    "price_usd": quote["price_usd"],
                                    "volume_24h_usd": quote.get("volume_24h_usd"),
                                    "market_cap_usd": quote.get("market_cap_usd"),
                                    "nominal_value_usd": (
                                        balances.get(mint, 0) * quote["price_usd"]
                                    ),
                                }
                            )
                    log(f"[execute] -> per-contract check priced "
                        f"{len(extra) - len(illiquid)} more token(s); "
                        f"{len(illiquid)} illiquid (kept out of the total)")
        except CoinGeckoError as exc:
            raise AgentError(f"CoinGecko lookup failed: {exc}")
        sol_quote = dict(prices.get("solana") or {})
        sol_quote.update(market_ctx.get("solana") or {})
        quotes = {}
        for mint, coin in resolved.items():
            extra_quote = prices.get(f"mint:{mint}")
            if extra_quote:
                quotes[mint] = extra_quote
                continue
            quote = prices.get(coin["id"])
            if quote and quote.get("usd") is not None:
                ctx = market_ctx.get(coin["id"]) or {}
                quotes[mint] = {
                    "price_usd": quote["usd"],
                    "change_24h_pct": quote.get("usd_24h_change"),
                    "change_7d_pct": ctx.get("change_7d_pct"),
                    "ath_change_pct": ctx.get("ath_change_pct"),
                    "market_cap_rank": ctx.get("market_cap_rank"),
                    "volume_24h_usd": quote.get("usd_24h_vol"),
                    "market_cap_usd": quote.get("usd_market_cap"),
                    "name": coin["name"],
                    "symbol": coin["symbol"],
                }
        priced = list(quotes)
        log(f"[execute] -> CoinGecko priced {len(priced)} of {len(mints)} token(s)")

        log("[iterate] analyzing allocation, 24h P&L and alerts ...")
        holdings, unpriced = build_holdings(
            sol_balance, sol_quote, accounts, quotes
        )
        illiquid_mints = {i["mint"] for i in illiquid}
        unpriced = [u for u in unpriced if u["mint"] not in illiquid_mints]
        analysis = analyze(holdings, unpriced, illiquid=illiquid)
        analysis["data_plan"] = self.cg.plan
        changed = diff_against_previous(analysis, previous)
        log(f"[iterate] total ${analysis['total_usd']:,.2f} | "
            f"24h {analysis['pnl_24h_usd']:+,.2f} | shape {analysis['shape']} | "
            f"{len(analysis['alerts'])} alert(s)")

        slug = short_addr(wallet, 6, 4).replace("...", "-")
        report = build_report(wallet, analysis, changed)
        report_path = os.path.join(self.out_dir, f"report-{slug}.md")
        with open(report_path, "w") as f:
            f.write(report)
        snapshot = {
            "wallet": wallet,
            "generated_at": datetime.now(timezone.utc).isoformat(),
            "total_usd": analysis["total_usd"],
            "pnl_24h_usd": analysis["pnl_24h_usd"],
            "pnl_24h_pct": analysis["pnl_24h_pct"],
            "pnl_7d_usd": analysis.get("pnl_7d_usd"),
            "pnl_7d_pct": analysis.get("pnl_7d_pct"),
            "data_plan": analysis.get("data_plan"),
            "shape": analysis["shape"],
            "holdings": [
                {
                    "symbol": h["symbol"],
                    "mint": h["mint"],
                    "balance": h["balance"],
                    "value_usd": h["value_usd"],
                }
                for h in holdings
            ],
            "unpriced_count": len(unpriced),
            "illiquid_count": len(illiquid),
            "alerts": [a["text"] for a in analysis["alerts"]],
        }
        with open(self._snapshot_path(wallet), "w") as f:
            json.dump(snapshot, f, indent=2)
        log(f"[done] report -> {report_path}")
        return analysis, report_path
