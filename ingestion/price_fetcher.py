import httpx, json, time
import structlog
from tenacity import retry, wait_fixed, stop_after_attempt, retry_if_exception_type
from kafka import KafkaProducer
from config.settings import settings
from config.coins import COINS
from ingestion.schemas import PriceSnapshot
from storage.s3_client import S3Client
from storage.paths import price_s3_key
from datetime import datetime, timezone

log = structlog.get_logger()
COINGECKO_URL = "https://api.coingecko.com/api/v3/simple/price"

@retry(wait=wait_fixed(60), stop=stop_after_attempt(5),
       retry=retry_if_exception_type(httpx.HTTPStatusError))
def fetch_prices() -> list[PriceSnapshot]:
    ids = ",".join(c.coingecko_id for c in COINS.values())
    params = {"ids": ids, "vs_currencies": "usd",
              "include_market_cap": "true",
              "include_24hr_vol": "true",
              "include_24hr_change": "true"}
    with httpx.Client(timeout=10) as client:
        resp = client.get(COINGECKO_URL, params=params)
        resp.raise_for_status()
        data = resp.json()
    snapshots = []
    for symbol, coin in COINS.items():
        d = data.get(coin.coingecko_id, {})
        snapshots.append(PriceSnapshot(
            coin_symbol=symbol,
            price_usd=d.get("usd", 0.0),
            market_cap_usd=d.get("usd_market_cap", 0.0),
            volume_24h_usd=d.get("usd_24h_vol", 0.0),
            price_change_24h_pct=d.get("usd_24h_change", 0.0),
        ))
    return snapshots

def run():
    producer = KafkaProducer(
        bootstrap_servers=settings.kafka_bootstrap_servers,
        value_serializer=lambda v: json.dumps(v).encode("utf-8"),
    )
    s3 = S3Client()
    while True:
        try:
            snapshots = fetch_prices()
            for snap in snapshots:
                payload = snap.model_dump(mode="json")
                producer.send(settings.kafka_topic_prices, value=payload)
                s3.put_json(settings.s3_raw_bucket, price_s3_key(snap), payload)
                log.info("price.fetched", coin=snap.coin_symbol, price=snap.price_usd)
        except Exception as e:
            log.error("price.fetch_failed", error=str(e))
        time.sleep(settings.price_poll_interval_seconds)

if __name__ == "__main__":
    run()
