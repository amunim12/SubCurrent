"""Unit tests for ingestion/reddit_producer.attribute_coins and ingestion/price_fetcher.fetch_prices."""

import pytest
from unittest.mock import MagicMock, patch

from ingestion.reddit_producer import attribute_coins
from config.coins import COINS


# ---------------------------------------------------------------------------
# attribute_coins tests
# ---------------------------------------------------------------------------

def test_attribute_coins_btc():
    result = attribute_coins("Bitcoin is going to moon", None)
    assert result == ["BTC"]


def test_attribute_coins_multiple():
    result = attribute_coins("ETH and BTC analysis", None)
    assert set(result) == {"ETH", "BTC"}


def test_attribute_coins_no_match():
    result = attribute_coins("Stock market crash", None)
    assert result == []


def test_attribute_coins_case_insensitive():
    # "BITCOIN" in title should be lowercased and matched against "bitcoin" keyword
    result = attribute_coins("BITCOIN is great", None)
    assert "BTC" in result


# ---------------------------------------------------------------------------
# fetch_prices tests
# ---------------------------------------------------------------------------

def test_fetch_prices_returns_all_5_coins():
    """Mock httpx.Client so fetch_prices returns 5 PriceSnapshot objects."""
    # Build fake CoinGecko response with data for all 5 coins
    fake_data = {}
    for symbol, coin in COINS.items():
        fake_data[coin.coingecko_id] = {
            "usd": 100.0,
            "usd_market_cap": 1_000_000_000.0,
            "usd_24h_vol": 50_000_000.0,
            "usd_24h_change": 1.5,
        }

    mock_response = MagicMock()
    mock_response.json.return_value = fake_data
    mock_response.raise_for_status = MagicMock()

    mock_client = MagicMock()
    mock_client.__enter__ = MagicMock(return_value=mock_client)
    mock_client.__exit__ = MagicMock(return_value=False)
    mock_client.get.return_value = mock_response

    with patch("ingestion.price_fetcher.httpx.Client", return_value=mock_client):
        from ingestion.price_fetcher import fetch_prices
        snapshots = fetch_prices()

    assert len(snapshots) == 5
    symbols = {snap.coin_symbol for snap in snapshots}
    assert symbols == set(COINS.keys())  # {"BTC", "ETH", "SOL", "DOGE", "ADA"}
