# POCKET — Solana Wallet Companion

> **Give it a wallet address. It tells you, in plain English, what that
> wallet is worth, what moved in the last 24 hours, and what to watch out for.**

POCKET is a consumer wallet companion for Solana. Paste any public wallet
address — no connection, no signature, no private key — and it reads the
wallet's token accounts **directly from Solana RPC**, prices every holding
live with the **CoinGecko API**, and writes a short report a non-crypto
person can actually read: total value, 24h profit/loss, allocation, and
alerts when one token dominates the wallet or a holding crashes.

Built for the **Long Tail hackathon — Consumer Apps with CoinGecko Data**
(CoinGecko × Superteam Earn), 1–15 Dec 2026. Built entirely during the
hackathon; this is a new project, not a re-skin of anything existing.

![POCKET terminal run](docs/screenshot-terminal.png)
![POCKET report](docs/screenshot-report.png)
![POCKET watchlist run](docs/screenshot-watchlist.png)

## What it does

```
$ python3 pocket.py CPZmKkAhD2wv1Z21EUZvdH8ZeSD13geAnSfyVBwcW8XK
[plan] wallet CPZmKk...W8XK (previous snapshot: no — first run)
[execute] reading token accounts + SOL balance from Solana RPC ...
[execute] -> 101 token account(s) with a balance, 1.001350482 SOL
[execute] pricing holdings live with the CoinGecko API ...
[execute] -> CoinGecko priced 21 of 101 token(s)
[iterate] total $28,805,334.70 | 24h -1,611,538.01 | shape CONCENTRATED | 2 alert(s)
[done] report -> reports/report-CPZmKk-W8XK.md
CPZmKk...W8XK: $28,805,334.70 (-1,611,538.01 in 24h) [CONCENTRATED] -> reports/report-CPZmKk-W8XK.md
```

The report answers the questions a normal wallet owner actually asks:

- **What is my wallet worth?** — every holding priced live, summed in USD.
- **Did I make or lose money today?** — 24h P&L in dollars and percent,
  estimated from each token's live 24h price change.
- **What do I own most of?** — allocation per holding, with a **wallet
  shape** verdict: CONCENTRATED / BALANCED / MOSTLY STABLE / MOSTLY UNPRICED.
- **Should I worry?** — alerts when one (non-stable) token is over 50% of
  the wallet, or a holding moved more than 20% in 24h.
- **What changed since last time?** — run it again and the report diffs
  against the previous snapshot: new holdings, gone holdings, value moved.
- **What is that random token?** — tokens CoinGecko cannot price (usually
  airdrop spam) are listed separately and valued at $0, never guessed.

## Quick start

```bash
git clone <repo-url>
cd long-tail-consumer
pip install -r requirements.txt

# One wallet (any public Solana address — try the example below)
python3 pocket.py CPZmKkAhD2wv1Z21EUZvdH8ZeSD13geAnSfyVBwcW8XK

# Several wallets, autonomously
python3 pocket.py --watchlist wallets.txt
```

No API key required. Reports land in `reports/` as Markdown, with a JSON
snapshot next to each report (that snapshot is what the next run diffs
against).

## How CoinGecko API is used

CoinGecko data is the core of the product — without it, a wallet is just a
list of mint addresses with no dollar value:

| Call | What it powers |
|---|---|
| `GET /coins/list?include_platform=true` | Mapping every Solana mint in the wallet to its CoinGecko coin (id, symbol, name) — one call for 6,900+ Solana tokens |
| `GET /simple/price?ids=…` | Live price, 24h change, 24h volume and market cap for every holding (plus SOL) in one batched call |
| `GET /coins/markets?ids=…` *(with API key)* | 7-day move, distance from all-time high and market-cap rank per holding — the "is this token doing well?" context |
| `GET /simple/token_price/solana?contract_addresses=…` *(Pro/Analyst key)* | Checking mints `/coins/list` does not know, 30 addresses per call, behind a liquidity guardrail (below) |

Two free-tier facts shaped this design, and the README of the code says so
too: the per-token endpoint (`/simple/token_price/solana`) allows only **one
contract address per call** on the public tier, so pricing a 101-token
wallet that way would take ~100 calls; and the onchain endpoints require an
API key at all. The batched `/simple/price` route prices the whole wallet
in 2 calls. Calls are spaced with exponential backoff on HTTP 429 (≥2s on
the public/demo tiers, 0.25s with a Pro key).

An optional `COINGECKO_API_KEY` unlocks the richer report — see
`.env.example`. Key routing is automatic: a Pro/Analyst key (`CG-…`, e.g.
the complimentary hackathon Analyst key) is sent to
`pro-api.coingecko.com` with the `x-cg-pro-api-key` header (the public
host rejects Pro keys with error 10010); a Demo key uses the public host.
**Never commit a real key.**

**Liquidity guardrail.** With a Pro key, unknown mints get checked instead
of written off — but a nominal price is not money. On the example DAO
vault, 6 of the 80 unknown tokens have a per-contract price, including
one "worth" ~$470,000 on paper with $0 market cap and $3.65 of trading
in 24h. POCKET only counts a per-contract price toward the total when
real trading backs it (≥$1,000 of 24h volume and ≥$10,000 market cap);
the rest are listed as *priced on paper, not counted*, so the total is
never flattered by spam.

Data attribution: every figure in a report links to its source, per the
[CoinGecko attribution guide](https://brand.coingecko.com), and each report
ends with "Market data: CoinGecko API".

## How Solana is used

Solana is not a label on this project — the wallet contents come straight
from the chain:

- `getTokenAccountsByOwner` (parsed, SPL Token program + Token-2022
  program): every token account the wallet owns, with mint and balance.
- `getBalance`: native SOL balance.

Read-only throughout: POCKET never sends a transaction, never connects a
wallet, never asks for a private key. It only ever reads public data about
a public address.

## How the agent operates autonomously

POCKET runs a plan → execute → iterate loop with no human in the middle:

1. **Plan.** It validates the address itself and loads the previous
   snapshot for that wallet, if one exists.
2. **Execute.** It reads the token accounts and SOL balance from Solana
   RPC, resolves every mint through CoinGecko, and prices the whole wallet
   in one batched call.
3. **Iterate.** It computes allocation, 24h P&L and alerts against a fixed,
   transparent rule set (`pocket/portfolio.py`), diffs the result against
   the last snapshot ("what changed"), writes the report, and — in
   `--watchlist` mode — moves on to the next wallet by itself.
   Anything it could not price is listed as unpriced, never valued by
   guessing. Run it again tomorrow (or on a cron) and the "what changed"
   section updates itself — that is the autonomous loop.

## Example reports

Generated live on 11 Dec 2026 (in `reports/`):

| Wallet | Total | 24h | Shape | Why |
|---|---|---|---|---|
| Jupiter DAO Multisig vault (`CPZmKk…W8XK`) | $28,805,335 | −$1,611,538 (−5.3%) | CONCENTRATED | JUP is 69% of the wallet; 80 unpriced (spam) tokens |
| Jupiter Catdet WG wallet (`6hWnsE…RATz`) | $41,046 | −$7.84 (−0.0%) | MOSTLY STABLE | 100% in USDC |

The example wallets are public treasuries published by Jupiter DAO — not
wallets belonging to the author. Never put your own address in a shared file.

## Demo video

`demo/pocket-demo.mp4` (43s, ≤3 min) — a real run: the Jupiter DAO vault
report end-to-end, then the watchlist run over both example wallets.

## Project structure

```
pocket.py                 CLI entry point
pocket/
  agent.py                orchestration: plan -> execute -> iterate
  coingecko.py            CoinGecko client (rate-limit aware, batched pricing)
  solana.py               Solana RPC client (read-only)
  portfolio.py            allocation / 24h P&L / alerts / plain-English summary
  report.py               report builder (every figure sourced)
reports/                  example reports generated live (+ JSON snapshots)
tests/test_smoke.py       end-to-end smoke test (live APIs)
wallets.txt               sample public wallets
demo/                     demo video + frame generator
docs/                     screenshots
```

## Tests

```bash
python3 tests/test_smoke.py   # runs POCKET on the DAO vault against the live APIs
```

## License

MIT — see [LICENSE](LICENSE).

---

*POCKET is a wallet companion, not financial advice. Verify before putting money in.*
*Market data: [CoinGecko API](https://www.coingecko.com/en/api).*
