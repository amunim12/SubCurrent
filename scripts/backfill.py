"""
One-time historical data backfill script.
Fetches historical Reddit data and prices for the past N days and loads them into S3.

Usage:
    python scripts/backfill.py --days 7
"""
import argparse
import httpx
import structlog
from datetime import datetime, timezone

from config.coins import COINS
from storage.s3_client import S3Client
from storage.paths import price_s3_key
from ingestion.schemas import PriceSnapshot
from config.settings import settings

log = structlog.get_logger()
COINGECKO_URL = "https://api.coingecko.com/api/v3/coins/{coin_id}/market_chart"


def backfill_prices(days: int) -> None:
    s3 = S3Client()
    for symbol, coin in COINS.items():
        log.info("backfill.prices.start", coin=symbol, days=days)
        url = COINGECKO_URL.format(coin_id=coin.coingecko_id)
        params = {"vs_currency": "usd", "days": days, "interval": "hourly"}
        with httpx.Client(timeout=30) as client:
            resp = client.get(url, params=params)
            resp.raise_for_status()
            data = resp.json()

        prices = data.get("prices", [])
        for ts_ms, price in prices:
            dt = datetime.fromtimestamp(ts_ms / 1000, tz=timezone.utc)
            snap = PriceSnapshot(
                coin_symbol=symbol,
                price_usd=price,
                market_cap_usd=0.0,
                volume_24h_usd=0.0,
                price_change_24h_pct=0.0,
                fetched_at=dt,
            )
            payload = snap.model_dump(mode="json")
            key = price_s3_key(snap)
            s3.put_json(settings.s3_raw_bucket, key, payload)
            log.info("backfill.price.written", coin=symbol, ts=dt.isoformat())

        log.info("backfill.prices.done", coin=symbol, count=len(prices))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Backfill historical price data")
    parser.add_argument("--days", type=int, default=7, help="Number of days to backfill")
    args = parser.parse_args()
    backfill_prices(args.days)
