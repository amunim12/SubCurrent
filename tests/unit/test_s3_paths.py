"""Unit tests for storage/paths.py key builders."""

import pytest
from datetime import datetime, timezone

from ingestion.schemas import RedditPost, ScoredPost, SentimentLabel, PriceSnapshot
from storage.paths import raw_post_s3_key, scored_post_s3_key, price_s3_key


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _base_post_kwargs() -> dict:
    return {
        "post_id": "abc123",
        "title": "Bitcoin surges",
        "body": "Community is ecstatic.",
        "author": "cryptofan",
        "subreddit": "Bitcoin",
        "score": 1500,
        "num_comments": 300,
        "created_utc": datetime(2025, 1, 5, 12, 0, 0, tzinfo=timezone.utc),
        "url": "https://reddit.com/r/Bitcoin/abc123",
        "coin_symbol": "BTC",
    }


def _scored_post_kwargs() -> dict:
    return {
        **_base_post_kwargs(),
        "sentiment": SentimentLabel.BULLISH,
        "sentiment_score": 0.9,
        "sentiment_reasoning": "Very positive post.",
        "model_version": "llama3.2:3b",
    }


# ---------------------------------------------------------------------------
# 1. raw_post_s3_key produces the correct key structure
# ---------------------------------------------------------------------------

def test_raw_post_s3_key_structure():
    post = RedditPost(**_base_post_kwargs())
    key = raw_post_s3_key(post)

    assert key.startswith("posts/raw/coin=BTC/year=")
    assert "month=01" in key
    assert "day=05" in key
    assert key.endswith("abc123.json")


# ---------------------------------------------------------------------------
# 2. scored_post_s3_key includes sentiment in the path
# ---------------------------------------------------------------------------

def test_scored_post_s3_key_includes_sentiment():
    post = ScoredPost(**_scored_post_kwargs())
    key = scored_post_s3_key(post)

    assert key.startswith("posts/scored/coin=BTC/")
    assert "sentiment=bullish" in key
    assert key.endswith("abc123.json")


# ---------------------------------------------------------------------------
# 3. price_s3_key produces correct key structure
# ---------------------------------------------------------------------------

def test_price_s3_key_structure():
    snap = PriceSnapshot(
        coin_symbol="BTC",
        price_usd=50000.0,
        market_cap_usd=1_000_000_000_000.0,
        volume_24h_usd=30_000_000_000.0,
        price_change_24h_pct=2.5,
        fetched_at=datetime(2025, 1, 5, 12, 0, 0, tzinfo=timezone.utc),
    )
    key = price_s3_key(snap)

    assert key.startswith("prices/coin=BTC/")
    assert key.endswith(".json")


# ---------------------------------------------------------------------------
# 4. Keys are deterministic: same input → same output
# ---------------------------------------------------------------------------

def test_raw_post_s3_key_is_deterministic():
    post = RedditPost(**_base_post_kwargs())
    assert raw_post_s3_key(post) == raw_post_s3_key(post)


def test_scored_post_s3_key_is_deterministic():
    post = ScoredPost(**_scored_post_kwargs())
    assert scored_post_s3_key(post) == scored_post_s3_key(post)


def test_price_s3_key_is_deterministic():
    snap = PriceSnapshot(
        coin_symbol="BTC",
        price_usd=50000.0,
        market_cap_usd=1_000_000_000_000.0,
        volume_24h_usd=30_000_000_000.0,
        price_change_24h_pct=2.5,
        fetched_at=datetime(2025, 1, 5, 12, 0, 0, tzinfo=timezone.utc),
    )
    assert price_s3_key(snap) == price_s3_key(snap)


# ---------------------------------------------------------------------------
# 5. Month and day are zero-padded (month=01 not month=1, day=05 not day=5)
# ---------------------------------------------------------------------------

def test_raw_post_s3_key_zero_padded_month_and_day():
    post = RedditPost(**_base_post_kwargs())  # created_utc: 2025-01-05
    key = raw_post_s3_key(post)

    assert "month=01" in key, f"Expected zero-padded month in: {key}"
    assert "day=05" in key, f"Expected zero-padded day in: {key}"
    assert "month=1/" not in key, f"Month should be zero-padded: {key}"
    assert "day=5/" not in key, f"Day should be zero-padded: {key}"


def test_scored_post_s3_key_zero_padded_month_and_day():
    post = ScoredPost(**_scored_post_kwargs())  # created_utc: 2025-01-05
    key = scored_post_s3_key(post)

    assert "month=01" in key, f"Expected zero-padded month in: {key}"
    assert "day=05" in key, f"Expected zero-padded day in: {key}"


# ---------------------------------------------------------------------------
# 6. Invalid coin_symbol raises ValueError in key builders
# ---------------------------------------------------------------------------

def test_invalid_coin_symbol_raises():
    post = RedditPost(
        post_id="abc123", title="test", body=None, author="user",
        subreddit="Bitcoin", score=100, num_comments=5,
        created_utc=datetime(2025, 1, 5, 12, 0, 0, tzinfo=timezone.utc),
        url="https://example.com",
        coin_symbol="BTC/../evil"
    )
    with pytest.raises(ValueError, match="Invalid coin_symbol"):
        raw_post_s3_key(post)
