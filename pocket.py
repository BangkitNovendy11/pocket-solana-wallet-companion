#!/usr/bin/env python3
"""POCKET — Solana wallet companion (CLI).

Usage:
    python3 pocket.py <wallet address>              # report for one wallet
    python3 pocket.py --watchlist wallets.txt       # reports for every wallet in the file
    python3 pocket.py <wallet> --out reports --quiet

No keys required (CoinGecko public tier + public Solana RPC).
Set COINGECKO_API_KEY for higher limits, SOLANA_RPC_URL for a custom RPC.
Read-only: POCKET never sends a transaction or asks for a private key.
"""
import argparse
import sys

from pocket.agent import AgentError, PocketAgent


def main():
    parser = argparse.ArgumentParser(description="POCKET — Solana wallet companion")
    parser.add_argument("wallet", nargs="?", help="Solana wallet address")
    parser.add_argument("--watchlist", help="file with one wallet address per line")
    parser.add_argument("--out", default="reports", help="output directory for reports")
    parser.add_argument("--quiet", action="store_true", help="less console output")
    args = parser.parse_args()

    if not args.wallet and not args.watchlist:
        parser.error("give a wallet address or --watchlist")

    agent = PocketAgent(out_dir=args.out)
    wallets = []
    if args.watchlist:
        with open(args.watchlist) as f:
            wallets = [ln.strip() for ln in f if ln.strip() and not ln.startswith("#")]
    if args.wallet:
        wallets.append(args.wallet)

    failed = 0
    for w in wallets:
        try:
            analysis, path = agent.run(w, verbose=not args.quiet)
            print(
                f"{w[:6]}...{w[-4:]}: ${analysis['total_usd']:,.2f} "
                f"({analysis['pnl_24h_usd']:+,.2f} in 24h) "
                f"[{analysis['shape']}] -> {path}"
            )
        except AgentError as exc:
            print(f"{w}: ERROR — {exc}", file=sys.stderr)
            failed += 1
        except Exception as exc:  # keep the batch going; report the failure
            print(f"{w}: ERROR — {type(exc).__name__}: {exc}", file=sys.stderr)
            failed += 1
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
