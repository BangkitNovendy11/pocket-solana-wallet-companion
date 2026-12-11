"""POCKET — a plain-English Solana wallet companion.

Point it at a public Solana wallet address. It reads the wallet's token
accounts from Solana RPC, prices every holding live with the CoinGecko API,
and writes a short report a non-crypto person can read: what the wallet
holds, what it is worth, what moved in the last 24 hours, and what to
watch out for (one token dominating the wallet, a token crashing).

Read-only: no transactions, no wallet connection, no private keys.
"""
