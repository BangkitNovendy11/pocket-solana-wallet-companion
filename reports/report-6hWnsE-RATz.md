# POCKET — Wallet Report for `6hWnsE...RATz`

Wallet: [6hWnsExD6hv5J2uRP92yu62m4K1pQonQo6eiHEgPRATz](https://solscan.io/account/6hWnsExD6hv5J2uRP92yu62m4K1pQonQo6eiHEgPRATz)
Generated: 2026-12-11T05:31:19.175697+00:00 (UTC) — prices live from CoinGecko at run time.

## In plain English

- This wallet is worth $41,045.78 across 2 priced holding(s).
- In the last 24 hours it went down $7.84 (0.0%).
- The biggest holding is USDC at $41,018.19 (100% of the wallet).
- SOL is down 5.2% in 24h.
- 100% of the wallet sits in stablecoins — it barely moves with the market.

### What changed since the last check

- Since the last check the wallet moved $-0.57 (-0.0%).

## The wallet at a glance

- **Total value:** $41,046
- **Last 24 hours:** $-7.84 (-0.0%)
- **Priced holdings:** 2
- **Stablecoins:** $41,018 (100% of the wallet)
- **Wallet shape:** MOSTLY STABLE

## Holdings

| Token | Balance | Price | 24h | Value | Share |
|---|---|---|---|---|---|
| [USDC](https://solscan.io/token/EPjFWdd5AufqSSqeM2qN1xzybapC8G4wEGGkZwyTDt1v) | 4.103e+04 | $1.00 | -0.0% | $41,018 | 99.9% |
| SOL (native) | 0.4781 | $57.70 | -5.2% | $27.58 | 0.1% |

## How this was made

- Token balances were read from Solana mainnet RPC (`getTokenAccountsByOwner` + `getBalance`) — read-only, no wallet connection, no transaction, no private key.
- Every price, 24h change and market cap comes from the [CoinGecko API](https://www.coingecko.com/en/api): `GET /coins/list?include_platform=true` maps each Solana mint to its CoinGecko coin, and one batched `GET /simple/price` call prices them all (plus SOL) live. The per-token endpoint (`/simple/token_price/solana`) allows only one address per call on the free tier, so POCKET deliberately uses the batched route.
- 24h P&L is estimated from the live 24h price change: value now minus value now / (1 + change). It is an estimate, not an audited statement.

*Market data: [CoinGecko API](https://www.coingecko.com/en/api). POCKET is a wallet companion, not financial advice.*
