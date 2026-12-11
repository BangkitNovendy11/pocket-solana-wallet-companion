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
from .portfolio import analyze, build_holdings, diff_against_previous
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

        log("[execute] pricing holdings live with the CoinGecko API ...")
        mints = [a["mint"] for a in accounts]
        try:
            resolved = self.cg.resolve_mints(mints)
            ids = ["solana"] + [c["id"] for c in resolved.values()]
            prices = self.cg.simple_prices(ids)
        except CoinGeckoError as exc:
            raise AgentError(f"CoinGecko lookup failed: {exc}")
        sol_quote = prices.get("solana")
        quotes = {}
        for mint, coin in resolved.items():
            quote = prices.get(coin["id"])
            if quote and quote.get("usd") is not None:
                quotes[mint] = {
                    "price_usd": quote["usd"],
                    "change_24h_pct": quote.get("usd_24h_change"),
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
        analysis = analyze(holdings, unpriced)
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
            "alerts": [a["text"] for a in analysis["alerts"]],
        }
        with open(self._snapshot_path(wallet), "w") as f:
            json.dump(snapshot, f, indent=2)
        log(f"[done] report -> {report_path}")
        return analysis, report_path
