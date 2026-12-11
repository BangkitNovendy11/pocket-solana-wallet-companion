"""Solana RPC client (read-only). No keys, no transactions, no wallet.

Primary RPC: api.mainnet-beta.solana.com (needs a non-browser User-Agent).
Fallback for token accounts: solana-rpc.publicnode.com.
"""
import os

import requests

DEFAULT_RPC = "https://api.mainnet-beta.solana.com"
FALLBACK_RPC = "https://solana-rpc.publicnode.com"
USER_AGENT = "pocket-agent/1.0"

TOKEN_PROGRAM = "TokenkegQfeZyiNwAJbNbGKPFXCWuBvf9Ss623VQ5DA"
TOKEN_2022_PROGRAM = "TokenzQdBNbLqP5VEhdkAS6EPFLC1PHnBqCXEpPxuEb"


class SolanaError(Exception):
    pass


class SolanaClient:
    def __init__(self, rpc_url=None, timeout=30):
        self.rpc_url = rpc_url or os.environ.get(
            "SOLANA_RPC_URL", DEFAULT_RPC
        )
        self.timeout = timeout
        self.session = requests.Session()
        self.session.headers.update(
            {"Content-Type": "application/json", "User-Agent": USER_AGENT}
        )

    def _call(self, url, method, params):
        resp = self.session.post(
            url,
            json={"jsonrpc": "2.0", "id": 1, "method": method, "params": params},
            timeout=self.timeout,
        )
        data = resp.json()
        if "error" in data:
            raise SolanaError(f"{method}: {data['error']}")
        return data.get("result")

    def _call_with_fallback(self, method, params):
        try:
            return self._call(self.rpc_url, method, params)
        except Exception:
            return self._call(FALLBACK_RPC, method, params)

    def sol_balance(self, owner):
        """Native SOL balance in SOL (float) or None."""
        result = self._call_with_fallback("getBalance", [owner])
        if not result:
            return None
        return result["value"] / 1e9

    def token_accounts(self, owner):
        """All SPL token accounts owned by the wallet (Token program +
        Token-2022 program), parsed.

        Returns a list of dicts: {mint, amount (uiAmount float), decimals}.
        Zero-balance accounts are dropped. Raises SolanaError if both RPCs
        fail; returns [] only when the wallet truly holds no tokens.
        """
        accounts = []
        for program in (TOKEN_PROGRAM, TOKEN_2022_PROGRAM):
            result = self._call_with_fallback(
                "getTokenAccountsByOwner",
                [owner, {"programId": program}, {"encoding": "jsonParsed"}],
            )
            if not result:
                continue
            for entry in result.get("value", []):
                info = entry["account"]["data"]["parsed"]["info"]
                amount = info["tokenAmount"]
                ui = float(amount.get("uiAmount") or 0)
                if ui <= 0:
                    continue
                accounts.append(
                    {
                        "mint": info["mint"],
                        "amount": ui,
                        "decimals": amount.get("decimals"),
                    }
                )
        return accounts
