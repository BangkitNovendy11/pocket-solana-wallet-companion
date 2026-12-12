"""CoinGecko API client (works without a key; demo/pro key via env).

All prices POCKET reports come through this module, so every dollar figure
in a report is traceable to a live CoinGecko API response.

Free-tier reality that shaped this client: the per-token price endpoint
(`/simple/token_price/solana`) allows only ONE contract address per call
on the public tier, so pricing a wallet with ~100 tokens that way would
take ~100 calls. Instead POCKET resolves mints to CoinGecko coins with one
`GET /coins/list?include_platform=true` call (6,900+ Solana tokens) and
then prices all of them in one batched `GET /simple/price` call.

Key routing matters: a Pro/Analyst key (prefix ``CG-``) is rejected by
``api.coingecko.com`` with error 10010 — it only works against
``pro-api.coingecko.com`` with the ``x-cg-pro-api-key`` header. A demo key
goes to the public host with ``x-cg-demo-api-key``. POCKET picks the host,
header and pacing from the key it is given, so the complimentary
hackathon Analyst key works by simply setting ``COINGECKO_API_KEY``.
With a Pro key, two extra batched calls enrich the report:
``GET /coins/markets`` (7d/30d change, distance from ATH, market-cap
rank) and ``GET /simple/token_price/solana`` with many addresses per call
to check mints that ``/coins/list`` does not know.
"""
import os
import time

import requests

PUBLIC_BASE_URL = "https://api.coingecko.com/api/v3"
PRO_BASE_URL = "https://pro-api.coingecko.com/api/v3"
USER_AGENT = "POCKET-Solana-Wallet-Companion/1.0 (+https://github.com/BangkitNovendy11)"


class CoinGeckoError(Exception):
    pass


class CoinGeckoClient:
    def __init__(self, api_key=None, min_interval=None, timeout=60):
        self.api_key = api_key or os.environ.get("COINGECKO_API_KEY", "")
        self.timeout = timeout
        self.rate_limited = False  # set True if any call hits HTTP 429
        # Plan detection: CG- prefix = Pro/Analyst key (pro host only);
        # any other key = demo key (public host); no key = public tier.
        if self.api_key.startswith("CG-"):
            self.plan = "pro"
        elif self.api_key:
            self.plan = "demo"
        else:
            self.plan = "public"
        self.base_url = os.environ.get("COINGECKO_BASE_URL") or (
            PRO_BASE_URL if self.plan == "pro" else PUBLIC_BASE_URL
        )
        if min_interval is None:
            # Analyst allows ~500 req/min; public/demo tiers are far
            # tighter, so stay polite there.
            min_interval = 0.25 if self.plan == "pro" else 2.0
        self.min_interval = min_interval
        self.session = requests.Session()
        self.session.headers.update(
            {"User-Agent": USER_AGENT, "Accept": "application/json"}
        )
        if self.plan == "pro":
            self.session.headers.update({"x-cg-pro-api-key": self.api_key})
        elif self.plan == "demo":
            self.session.headers.update({"x-cg-demo-api-key": self.api_key})
        self._last_call = 0.0
        self._coins_list_cache = None

    def _get(self, path, params=None, retries=3):
        """GET with politeness delay + exponential backoff on 429/5xx."""
        for attempt in range(retries):
            wait = self.min_interval - (time.time() - self._last_call)
            if wait > 0:
                time.sleep(wait)
            try:
                resp = self.session.get(
                    self.base_url + path, params=params or {}, timeout=self.timeout
                )
            except requests.RequestException as exc:
                if attempt == retries - 1:
                    raise CoinGeckoError(f"network error on {path}: {exc}")
                time.sleep(2 ** attempt)
                continue
            self._last_call = time.time()
            if resp.status_code == 200:
                return resp.json()
            if resp.status_code == 429:
                self.rate_limited = True
            if resp.status_code in (429, 500, 502, 503) and attempt < retries - 1:
                # 429 windows are per-minute: wait it out instead of hammering.
                time.sleep(15 * (attempt + 1))
                continue
            if resp.status_code == 404:
                return None
            raise CoinGeckoError(f"{path} -> HTTP {resp.status_code}: {resp.text[:200]}")
        raise CoinGeckoError(f"{path} failed after {retries} retries")

    def ping(self):
        return self._get("/ping")

    def coins_list(self):
        """All coins with their platform addresses (cached per process).

        One call (~3.8 MB) that lets POCKET map any Solana mint to a
        CoinGecko coin id, symbol and name without one call per token.
        """
        if self._coins_list_cache is None:
            self._coins_list_cache = self._get(
                "/coins/list", {"include_platform": "true"}
            ) or []
        return self._coins_list_cache

    def resolve_mints(self, mints):
        """Map Solana mint addresses to CoinGecko coins.

        Returns {mint: {"id", "symbol", "name"}}. Mints CoinGecko does not
        list are simply absent — never invented.
        """
        wanted = set(mints)
        resolved = {}
        for coin in self.coins_list():
            addr = (coin.get("platforms") or {}).get("solana")
            if addr and addr in wanted:
                resolved[addr] = {
                    "id": coin["id"],
                    "symbol": (coin.get("symbol") or "???").upper(),
                    "name": coin.get("name") or "Unknown token",
                }
        return resolved

    def simple_prices(self, coin_ids):
        """Live price + 24h change/volume/market cap for many coins in
        batched calls (50 ids per call). Returns {coin_id: {...}}; ids
        CoinGecko cannot price are absent, never invented."""
        out = {}
        ids = sorted(set(coin_ids))
        for i in range(0, len(ids), 50):
            chunk = ids[i : i + 50]
            data = self._get(
                "/simple/price",
                {
                    "ids": ",".join(chunk),
                    "vs_currencies": "usd",
                    "include_24hr_change": "true",
                    "include_24hr_vol": "true",
                    "include_market_cap": "true",
                },
            )
            out.update(data or {})
        return out

    def markets(self, coin_ids):
        """Richer per-coin context in batched calls (250 ids per call):
        1h/7d/30d change, distance from all-time high, market-cap rank.

        Returns {coin_id: {"change_1h_pct", "change_7d_pct",
        "change_30d_pct", "ath_change_pct", "market_cap_rank"}}.
        Works on every tier, but only worth the extra call when a key
        lifts the rate limit — the agent decides.
        """
        out = {}
        ids = sorted(set(coin_ids))
        for i in range(0, len(ids), 250):
            chunk = ids[i : i + 250]
            data = self._get(
                "/coins/markets",
                {
                    "vs_currency": "usd",
                    "ids": ",".join(chunk),
                    "price_change_percentage": "1h,24h,7d,30d",
                },
            )
            for coin in data or []:
                out[coin["id"]] = {
                    "change_1h_pct": coin.get(
                        "price_change_percentage_1h_in_currency"
                    ),
                    "change_7d_pct": coin.get(
                        "price_change_percentage_7d_in_currency"
                    ),
                    "change_30d_pct": coin.get(
                        "price_change_percentage_30d_in_currency"
                    ),
                    "ath_change_pct": coin.get("ath_change_percentage"),
                    "market_cap_rank": coin.get("market_cap_rank"),
                }
        return out

    def token_prices(self, mints):
        """Price Solana mints directly by contract address, many per call.

        Pro/Analyst only in practice: the public tier allows one address
        per call, which makes checking ~80 unknown mints infeasible.
        Returns {mint: {"price_usd", "change_24h_pct", "volume_24h_usd",
        "market_cap_usd"}} for mints CoinGecko can price at all — the
        caller must still apply a liquidity sanity check, because a
        nominal DEX price on a token with $0 market cap and a few
        dollars of daily volume is not real money.
        """
        out = {}
        addrs = sorted(set(mints))
        for i in range(0, len(addrs), 30):
            chunk = addrs[i : i + 30]
            data = self._get(
                "/simple/token_price/solana",
                {
                    "contract_addresses": ",".join(chunk),
                    "vs_currencies": "usd",
                    "include_24hr_change": "true",
                    "include_24hr_vol": "true",
                    "include_market_cap": "true",
                },
            )
            for mint, quote in (data or {}).items():
                if quote.get("usd") is None:
                    continue
                out[mint] = {
                    "price_usd": quote["usd"],
                    "change_24h_pct": quote.get("usd_24h_change"),
                    "volume_24h_usd": quote.get("usd_24h_vol"),
                    "market_cap_usd": quote.get("usd_market_cap"),
                }
        return out

    def coin_by_contract(self, address):
        """Resolve one Solana mint to a CoinGecko coin (name, symbol, links).
        Fallback for mints missing from /coins/list; not used on the hot path."""
        return self._get(f"/coins/solana/contract/{address}")
