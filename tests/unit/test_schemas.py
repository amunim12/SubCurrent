"""Unit tests for ingestion/schemas.py data contracts."""

import pytest
from datetime import datetime, timezone
from pydantic import ValidationError

from ingestion.schemas import RedditPost, ScoredPost, SentimentLabel, PriceSnapshot


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _base_post_kwargs() -> dict:
    """Minimal valid kwargs for RedditPost."""
    return {
        "post_id": "abc123",
        "title": "Bitcoin surges past $100k",
        "body": "Community is ecstatic.",
        "author": "cryptofan",
        "subreddit": "Bitcoin",
        "score": 1500,
        "num_comments": 300,
        "created_utc": datetime(2025, 1, 1, 12, 0, 0, tzinfo=timezone.utc),
        "url": "https://reddit.com/r/Bitcoin/abc123",
        "coin_symbol": "BTC",
    }


def _scored_post_kwargs() -> dict:
    """Minimal valid kwargs for ScoredPost (superset of RedditPost)."""
    return {
        **_base_post_kwargs(),
        "sentiment": SentimentLabel.BULLISH,
        "sentiment_score": 0.9,
        "sentiment_reasoning": "Highly positive community reaction.",
        "model_version": "llama3.2:3b",
    }


# ---------------------------------------------------------------------------
# 1. Happy path: RedditPost with all valid fields passes validation
# ---------------------------------------------------------------------------

def test_reddit_post_happy_path():
    post = RedditPost(**_base_post_kwargs())
    assert post.post_id == "abc123"
    assert post.coin_symbol == "BTC"
    assert post.score == 1500
    # collected_at should be auto-populated
    assert isinstance(post.collected_at, datetime)


# ---------------------------------------------------------------------------
# 2. Missing required field raises ValidationError
# ---------------------------------------------------------------------------

def test_reddit_post_missing_post_id_raises():
    kwargs = _base_post_kwargs()
    del kwargs["post_id"]
    with pytest.raises(ValidationError):
        RedditPost(**kwargs)


# ---------------------------------------------------------------------------
# 3. ScoredPost inherits RedditPost fields
# ---------------------------------------------------------------------------

def test_scored_post_has_reddit_and_sentiment_fields():
    scored = ScoredPost(**_scored_post_kwargs())
    # RedditPost fields
    assert scored.post_id == "abc123"
    assert scored.title == "Bitcoin surges past $100k"
    assert scored.score == 1500
    # ScoredPost-specific fields
    assert scored.sentiment == SentimentLabel.BULLISH
    assert scored.sentiment_score == pytest.approx(0.9)


# ---------------------------------------------------------------------------
# 4. SentimentLabel enum: only valid values accepted
# ---------------------------------------------------------------------------

def test_sentiment_label_valid_values():
    assert SentimentLabel("bullish") is SentimentLabel.BULLISH
    assert SentimentLabel("bearish") is SentimentLabel.BEARISH
    assert SentimentLabel("neutral") is SentimentLabel.NEUTRAL


def test_sentiment_label_invalid_value_raises():
    kwargs = _scored_post_kwargs()
    kwargs["sentiment"] = "moon"   # not a valid enum member
    with pytest.raises(ValidationError):
        ScoredPost(**kwargs)


# ---------------------------------------------------------------------------
# 5. PriceSnapshot default timestamp auto-populated
# ---------------------------------------------------------------------------

def test_price_snapshot_default_fetched_at():
    snap = PriceSnapshot(
        coin_symbol="ETH",
        price_usd=3500.00,
        market_cap_usd=420_000_000_000.0,
        volume_24h_usd=15_000_000_000.0,
        price_change_24h_pct=2.5,
    )
    assert isinstance(snap.fetched_at, datetime)


# ---------------------------------------------------------------------------
# 6. Body can be None
# ---------------------------------------------------------------------------

def test_reddit_post_body_can_be_none():
    kwargs = _base_post_kwargs()
    kwargs["body"] = None
    post = RedditPost(**kwargs)
    assert post.body is None


# ---------------------------------------------------------------------------
# 7. ScoredPost.model_version is required
# ---------------------------------------------------------------------------

def test_scored_post_missing_model_version_raises():
    kwargs = _scored_post_kwargs()
    del kwargs["model_version"]
    with pytest.raises(ValidationError):
        ScoredPost(**kwargs)


# ---------------------------------------------------------------------------
# 8. Validator: num_comments must be non-negative (>= 0)
# ---------------------------------------------------------------------------

def test_reddit_post_num_comments_negative_raises():
    kwargs = _base_post_kwargs()
    kwargs["num_comments"] = -1
    with pytest.raises(ValidationError):
        RedditPost(**kwargs)


# ---------------------------------------------------------------------------
# 9. Validator: sentiment_score must be between -1.0 and 1.0 (inclusive)
# ---------------------------------------------------------------------------

def test_scored_post_sentiment_score_too_high_raises():
    kwargs = _scored_post_kwargs()
    kwargs["sentiment_score"] = 2.5
    with pytest.raises(ValidationError):
        ScoredPost(**kwargs)


def test_scored_post_sentiment_score_too_low_raises():
    kwargs = _scored_post_kwargs()
    kwargs["sentiment_score"] = -1.5
    with pytest.raises(ValidationError):
        ScoredPost(**kwargs)


# ---------------------------------------------------------------------------
# 10. Validator: price_usd must be non-negative (>= 0)
# ---------------------------------------------------------------------------

def test_price_snapshot_price_usd_negative_raises():
    with pytest.raises(ValidationError):
        PriceSnapshot(
            coin_symbol="BTC",
            price_usd=-100,
            market_cap_usd=1_000_000_000.0,
            volume_24h_usd=1_000_000.0,
            price_change_24h_pct=0.0,
        )
