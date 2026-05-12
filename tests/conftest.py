import pytest
from unittest.mock import MagicMock
from faker import Faker
from datetime import datetime, timezone

fake = Faker()

@pytest.fixture
def sample_post():
    from ingestion.schemas import RedditPost
    return RedditPost(
        post_id=fake.uuid4()[:8],
        title="Bitcoin hits new ATH, community goes wild",
        body="This is amazing, BTC is going to the moon!",
        author="cryptofan123",
        subreddit="Bitcoin",
        score=500,
        num_comments=120,
        created_utc=datetime.now(tz=timezone.utc),
        url="https://reddit.com/r/Bitcoin/test",
        coin_symbol="BTC",
    )

@pytest.fixture
def mock_s3(mocker):
    return mocker.patch("storage.s3_client.S3Client")

@pytest.fixture
def mock_ollama(mocker):
    # Patch httpx.Client in the processing.sentiment module namespace where it will be used.
    # This will be updated once processing/sentiment.py is implemented to ensure the mock
    # is applied in the correct namespace (processing.sentiment.httpx.Client).
    mock = mocker.patch("processing.sentiment.httpx.Client")
    mock.return_value.__enter__.return_value.post.return_value.json.return_value = {
        "response": '{"sentiment": "bullish", "score": 0.8, "reasoning": "Very positive post."}'
    }
    mock.return_value.__enter__.return_value.post.return_value.raise_for_status = MagicMock()
    return mock
