# POCKET — Wallet Report for `6hWnsE...RATz`

Wallet: [6hWnsExD6hv5J2uRP92yu62m4K1pQonQo6eiHEgPRATz](https://solscan.io/account/6hWnsExD6hv5J2uRP92yu62m4K1pQonQo6eiHEgPRATz)
Generated: 2026-12-12T05:44:19.600788+00:00 (UTC) — prices live from CoinGecko at run time.

## In plain English

- This wallet is worth $41,051.48 across 2 priced holding(s).
- In the last 24 hours it went up $5.47 (0.0%).
- Over the last 7 days it went up $18.99 (0.0%).
- The biggest holding is USDC at $41,023.77 (100% of the wallet).
- 100% of the wallet sits in stablecoins — it barely moves with the market.

### What changed since the last check

- Since the last check the wallet moved $+5.70 (+0.0%).
- USDC: $41,018.19 -> $41,023.77 (+5.58).

## The wallet at a glance

- **Total value:** $41,051
- **Last 24 hours:** $5.47 (+0.0%)
- **Last 7 days:** $18.99 (+0.0%)
- **Priced holdings:** 2
- **Stablecoins:** $41,024 (100% of the wallet)
- **Wallet shape:** MOSTLY STABLE

## Holdings

| Token | Balance | Price | 24h | 7d | Value | Share |
|---|---|---|---|---|---|---|
| [USDC](https://solscan.io/token/EPjFWdd5AufqSSqeM2qN1xzybapC8G4wEGGkZwyTDt1v) | 4.103e+04 | $1.00 | +0.0% | +0.0% | $41,024 | 99.9% |
| SOL (native) | 0.4781 | $57.95 | +0.7% | +3.1% | $27.70 | 0.1% |

### Market context

- **USDC** — #4 by market cap, 4% below its all-time high.
- **SOL** — #7 by market cap, 80% below its all-time high.

## How this was made

- Token balances were read from Solana mainnet RPC (`getTokenAccountsByOwner` + `getBalance`) — read-only, no wallet connection, no transaction, no private key.
- Every price, 24h change and market cap comes from the [CoinGecko API](https://www.coingecko.com/en/api): `GET /coins/list?include_platform=true` maps each Solana mint to its CoinGecko coin, and one batched `GET /simple/price` call prices them all (plus SOL) live. The per-token endpoint (`/simple/token_price/solana`) allows only one address per call on the free tier, so POCKET deliberately uses the batched route.
- With an API key set, one more batched `GET /coins/markets` call adds each holding's 7-day move, distance from its all-time high and market-cap rank.
- With a Pro/Analyst key, mints that `/coins/list` does not know are also checked via batched `GET /simple/token_price/solana`. A token only joins the total if real trading backs its price (at least $1,000 of 24h volume and $10,000 market cap); nominal spam prices are listed separately, never counted.
- 24h P&L is estimated from the live 24h price change: value now minus value now / (1 + change). It is an estimate, not an audited statement.

*Market data: [CoinGecko API](https://www.coingecko.com/en/api). POCKET is a wallet companion, not financial advice.*
