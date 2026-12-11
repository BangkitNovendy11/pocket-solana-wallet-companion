"""Smoke test: run POCKET end-to-end on a real public wallet and check the report.

Requires network (live CoinGecko API + Solana RPC). Run:
    python3 -m pytest tests/test_smoke.py -v
or:
    python3 tests/test_smoke.py

The wallet used is the public Jupiter DAO Multisig vault — a real treasury
published by Jupiter DAO, not a wallet belonging to the author.
"""
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from pocket.agent import PocketAgent  # noqa: E402

DAO_VAULT = "CPZmKkAhD2wv1Z21EUZvdH8ZeSD13geAnSfyVBwcW8XK"


def test_dao_vault_report(tmp_path):
    agent = PocketAgent(out_dir=str(tmp_path))
    analysis, report_path = agent.run(DAO_VAULT, verbose=False)
    assert os.path.exists(report_path)
    with open(report_path) as f:
        report = f.read()
    assert "In plain English" in report
    assert "CoinGecko" in report
    assert "solscan.io" in report
    assert analysis["total_usd"] > 0, "expected a priced total for the DAO vault"
    assert len(analysis["holdings"]) >= 2, "expected at least SOL + one token priced"
    assert analysis["shape"] in (
        "CONCENTRATED", "BALANCED", "MOSTLY STABLE", "MOSTLY UNPRICED", "EMPTY",
    )
    symbols = {h["symbol"] for h in analysis["holdings"]}
    assert "SOL" in symbols or "USDC" in symbols or "JUP" in symbols
    print(
        f"OK: DAO vault ${analysis['total_usd']:,.2f} "
        f"({analysis['pnl_24h_usd']:+,.2f} in 24h) "
        f"[{analysis['shape']}] -> {report_path}"
    )


if __name__ == "__main__":
    import tempfile

    with tempfile.TemporaryDirectory() as d:
        test_dao_vault_report(d)
