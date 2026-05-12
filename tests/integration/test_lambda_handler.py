import pytest
import boto3
import json
from unittest.mock import patch
from moto import mock_aws
from processing.lambda_handler import handler
from processing.sentiment import SentimentResult
from ingestion.schemas import SentimentLabel

@pytest.fixture
def sample_post_dict():
    from datetime import datetime, timezone
    return {
        "post_id": "test123",
        "title": "Bitcoin hits new ATH!",
        "body": "Very bullish on BTC right now",
        "author": "cryptofan",
        "subreddit": "Bitcoin",
        "score": 500,
        "num_comments": 120,
        "created_utc": datetime.now(timezone.utc).isoformat(),
        "url": "https://reddit.com/r/Bitcoin/test",
        "coin_symbol": "BTC",
        "collected_at": datetime.now(timezone.utc).isoformat(),
    }

@pytest.fixture
def mock_score_post():
    with patch("processing.lambda_handler.score_post") as mock:
        mock.return_value = SentimentResult(
            sentiment=SentimentLabel.BULLISH,
            score=0.8,
            reasoning="Very positive post."
        )
        yield mock

@mock_aws
def test_handler_scores_and_writes_to_s3(sample_post_dict, mock_score_post):
    # Create mock S3 buckets
    s3 = boto3.client("s3", region_name="us-east-1")
    s3.create_bucket(Bucket="subcurrent-raw")
    s3.create_bucket(Bucket="subcurrent-scored")

    event = {"posts": [sample_post_dict]}
    result = handler(event, context=None)

    assert result["scored"] == 1
    assert result["failed"] == 0
    assert result["sentiment_counts"]["bullish"] == 1

    # Verify scored post was written to S3
    resp = s3.list_objects_v2(Bucket="subcurrent-scored", Prefix="posts/scored/coin=BTC/")
    assert resp["KeyCount"] == 1

    # Verify raw post was written to S3
    resp2 = s3.list_objects_v2(Bucket="subcurrent-raw", Prefix="posts/raw/coin=BTC/")
    assert resp2["KeyCount"] == 1

@mock_aws
def test_handler_handles_scoring_failure(sample_post_dict, mock_score_post):
    """If scoring fails, failed count increments and scored count stays 0."""
    mock_score_post.side_effect = Exception("Ollama unavailable")

    s3 = boto3.client("s3", region_name="us-east-1")
    s3.create_bucket(Bucket="subcurrent-raw")
    s3.create_bucket(Bucket="subcurrent-scored")

    event = {"posts": [sample_post_dict]}
    result = handler(event, context=None)

    assert result["scored"] == 0
    assert result["failed"] == 1

@mock_aws
def test_handler_empty_batch():
    """Empty posts list returns all zeros."""
    event = {"posts": []}
    result = handler(event, context=None)
    assert result["scored"] == 0
    assert result["failed"] == 0

@mock_aws
def test_handler_multiple_posts(sample_post_dict, mock_score_post):
    """Multiple posts in batch all get scored."""
    s3 = boto3.client("s3", region_name="us-east-1")
    s3.create_bucket(Bucket="subcurrent-raw")
    s3.create_bucket(Bucket="subcurrent-scored")

    # Create 3 posts with different IDs
    posts = []
    for i in range(3):
        post = dict(sample_post_dict)
        post["post_id"] = f"test{i}"
        posts.append(post)

    event = {"posts": posts}
    result = handler(event, context=None)
    assert result["scored"] == 3
    assert result["failed"] == 0
