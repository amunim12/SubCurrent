"""
End-to-end pipeline integration tests.

These tests simulate the full flow:
  RedditPost (simulated) -> Lambda handler -> S3 (raw + scored) -> CloudWatch metrics

No real Kafka, Reddit, or Ollama connections are made.
"""
import pytest
import boto3
import json
from unittest.mock import patch
from datetime import datetime, timezone
from moto import mock_aws

from ingestion.schemas import RedditPost, ScoredPost, SentimentLabel, PriceSnapshot
from processing.lambda_handler import handler
from processing.sentiment import SentimentResult
from storage.s3_client import S3Client
from storage.paths import raw_post_s3_key, scored_post_s3_key, price_s3_key
from config.settings import settings


def make_post(post_id: str, coin: str = "BTC", **kwargs) -> dict:
    """Build a serializable RedditPost dict."""
    defaults = dict(
        post_id=post_id,
        title=f"{coin} looking very strong today",
        body=f"Analysis of {coin}: strong buy signal",
        author="cryptoanalyst",
        subreddit="CryptoCurrency",
        score=250,
        num_comments=40,
        created_utc=datetime.now(timezone.utc).isoformat(),
        url=f"https://reddit.com/r/CryptoCurrency/{post_id}",
        coin_symbol=coin,
        collected_at=datetime.now(timezone.utc).isoformat(),
    )
    defaults.update(kwargs)
    return defaults


@pytest.fixture
def mock_score_post_bullish():
    with patch("processing.lambda_handler.score_post") as mock:
        mock.return_value = SentimentResult(
            sentiment=SentimentLabel.BULLISH,
            score=0.85,
            reasoning="Strong positive sentiment detected."
        )
        yield mock


@pytest.fixture
def mock_score_post_bearish():
    with patch("processing.lambda_handler.score_post") as mock:
        mock.return_value = SentimentResult(
            sentiment=SentimentLabel.BEARISH,
            score=-0.6,
            reasoning="Negative market outlook expressed."
        )
        yield mock


class TestFullPipelineFlow:
    """Full pipeline: raw post → scoring → S3 storage."""

    @mock_aws
    def test_single_post_full_flow(self, mock_score_post_bullish):
        """
        A single Reddit post flows through the full pipeline:
        - raw post written to subcurrent-raw bucket
        - scored post written to subcurrent-scored bucket
        - handler returns scored=1, failed=0
        """
        s3 = boto3.client("s3", region_name="us-east-1")
        s3.create_bucket(Bucket="subcurrent-raw")
        s3.create_bucket(Bucket="subcurrent-scored")

        post = make_post("e2e_001", "BTC")
        result = handler({"posts": [post]}, context=None)

        assert result["scored"] == 1
        assert result["failed"] == 0
        assert result["sentiment_counts"]["bullish"] == 1

        # Raw post must exist in S3
        raw_list = s3.list_objects_v2(Bucket="subcurrent-raw", Prefix="posts/raw/coin=BTC/")
        assert raw_list["KeyCount"] == 1

        # Scored post must exist in S3
        scored_list = s3.list_objects_v2(Bucket="subcurrent-scored", Prefix="posts/scored/coin=BTC/sentiment=bullish/")
        assert scored_list["KeyCount"] == 1

        # Scored post content is valid JSON with correct fields
        scored_key = scored_list["Contents"][0]["Key"]
        scored_obj = s3.get_object(Bucket="subcurrent-scored", Key=scored_key)
        scored_data = json.loads(scored_obj["Body"].read())
        assert scored_data["coin_symbol"] == "BTC"
        assert scored_data["sentiment"] == "bullish"
        assert scored_data["sentiment_score"] == pytest.approx(0.85, abs=0.01)
        assert scored_data["post_id"] == "e2e_001"

    @mock_aws
    def test_mixed_sentiment_batch(self, mock_score_post_bullish):
        """
        A batch with posts for different coins produces correct sentiment counts.
        """
        s3 = boto3.client("s3", region_name="us-east-1")
        s3.create_bucket(Bucket="subcurrent-raw")
        s3.create_bucket(Bucket="subcurrent-scored")

        posts = [
            make_post("e2e_010", "BTC"),
            make_post("e2e_011", "ETH"),
            make_post("e2e_012", "SOL"),
        ]
        result = handler({"posts": posts}, context=None)

        assert result["scored"] == 3
        assert result["failed"] == 0
        assert result["sentiment_counts"]["bullish"] == 3

        # Verify all 3 raw posts written
        raw_list = s3.list_objects_v2(Bucket="subcurrent-raw", Prefix="posts/raw/")
        assert raw_list["KeyCount"] == 3

    @mock_aws
    def test_partial_failure_recovery(self, mock_score_post_bullish):
        """
        If one post fails scoring, others still succeed (no batch abort).
        """
        s3 = boto3.client("s3", region_name="us-east-1")
        s3.create_bucket(Bucket="subcurrent-raw")
        s3.create_bucket(Bucket="subcurrent-scored")

        # Make second call fail
        call_count = [0]
        original_return_value = SentimentResult(
            sentiment=SentimentLabel.BULLISH,
            score=0.85,
            reasoning="Strong positive sentiment detected."
        )

        def side_effect(*args, **kwargs):
            call_count[0] += 1
            if call_count[0] == 2:
                raise RuntimeError("Ollama timeout")
            return original_return_value

        mock_score_post_bullish.side_effect = side_effect

        posts = [make_post(f"e2e_02{i}", "BTC") for i in range(3)]
        result = handler({"posts": posts}, context=None)

        assert result["scored"] == 2
        assert result["failed"] == 1

    @mock_aws
    def test_s3_key_structure_matches_paths_module(self, mock_score_post_bullish):
        """
        Keys written to S3 match the path structure from storage/paths.py.
        """
        s3 = boto3.client("s3", region_name="us-east-1")
        s3.create_bucket(Bucket="subcurrent-raw")
        s3.create_bucket(Bucket="subcurrent-scored")

        post_dict = make_post("e2e_key_test", "ETH")
        handler({"posts": [post_dict]}, context=None)

        # Reconstruct expected key using the paths module
        post = RedditPost(**post_dict)
        expected_raw_key = raw_post_s3_key(post)

        # Verify that key exists in S3
        raw_list = s3.list_objects_v2(Bucket="subcurrent-raw", Prefix="posts/raw/coin=ETH/")
        actual_keys = [obj["Key"] for obj in raw_list.get("Contents", [])]
        assert expected_raw_key in actual_keys, f"Expected {expected_raw_key} in {actual_keys}"


class TestDataSchemaRoundTrip:
    """Verify Pydantic schemas serialize/deserialize correctly through the pipeline."""

    def test_reddit_post_serializes_to_json_and_back(self):
        """RedditPost can be serialized to JSON dict and reconstructed."""
        original = RedditPost(
            post_id="roundtrip_001",
            title="Test post",
            body=None,
            author="tester",
            subreddit="Bitcoin",
            score=100,
            num_comments=5,
            created_utc=datetime.now(timezone.utc),
            url="https://example.com",
            coin_symbol="BTC",
        )
        serialized = original.model_dump(mode="json")
        reconstructed = RedditPost(**serialized)
        assert reconstructed.post_id == original.post_id
        assert reconstructed.coin_symbol == original.coin_symbol

    def test_scored_post_has_all_fields(self):
        """ScoredPost includes all RedditPost fields plus scoring fields."""
        base = RedditPost(
            post_id="score_check",
            title="Score test",
            body="test body",
            author="tester",
            subreddit="ethereum",
            score=50,
            num_comments=10,
            created_utc=datetime.now(timezone.utc),
            url="https://example.com",
            coin_symbol="ETH",
        )
        scored = ScoredPost(
            **base.model_dump(),
            sentiment=SentimentLabel.NEUTRAL,
            sentiment_score=0.0,
            sentiment_reasoning="No strong signal.",
            model_version="llama3.2:3b",
        )
        # Has RedditPost fields
        assert scored.post_id == "score_check"
        assert scored.coin_symbol == "ETH"
        # Has ScoredPost fields
        assert scored.sentiment == SentimentLabel.NEUTRAL
        assert scored.model_version == "llama3.2:3b"

    def test_price_snapshot_serializes_correctly(self):
        """PriceSnapshot serializes to JSON with correct field names."""
        snap = PriceSnapshot(
            coin_symbol="SOL",
            price_usd=150.0,
            market_cap_usd=50_000_000_000.0,
            volume_24h_usd=1_000_000_000.0,
            price_change_24h_pct=5.2,
        )
        data = snap.model_dump(mode="json")
        assert data["coin_symbol"] == "SOL"
        assert data["price_usd"] == 150.0
        assert "fetched_at" in data
