from dataclasses import dataclass


@dataclass
class Coin:
    symbol: str          # e.g. "BTC"
    coingecko_id: str    # e.g. "bitcoin"
    subreddits: list[str]
    keywords: list[str]


COINS: dict[str, Coin] = {
    "BTC": Coin("BTC", "bitcoin",    ["Bitcoin", "CryptoCurrency"],             ["bitcoin", "btc", "satoshi"]),
    "ETH": Coin("ETH", "ethereum",   ["ethereum", "CryptoCurrency"],            ["ethereum", "eth", "vitalik"]),
    "SOL": Coin("SOL", "solana",     ["solana", "CryptoCurrency"],              ["solana", "sol"]),
    "DOGE": Coin("DOGE", "dogecoin", ["dogecoin", "CryptoCurrency"],            ["dogecoin", "doge"]),
    "ADA": Coin("ADA", "cardano",    ["cardano", "CryptoCurrency"],             ["cardano", "ada"]),
}

ALL_SUBREDDITS: list[str] = list({s for coin in COINS.values() for s in coin.subreddits})
