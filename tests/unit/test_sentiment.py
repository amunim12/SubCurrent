import json
import pytest
from unittest.mock import MagicMock, patch
from pydantic import ValidationError
from tenacity import wait_none

from processing.sentiment import score_post, SentimentResult
from ingestion.schemas import SentimentLabel


@pytest.fixture
def mock_ollama_response():
    """Returns a factory for creating mock httpx responses."""
    def _make_mock(response_json_str: str, status_code: int = 200):
        mock_resp = MagicMock()
        mock_resp.json.return_value = {"response": response_json_str}
        mock_resp.raise_for_status = MagicMock()
        return mock_resp
    return _make_mock


@pytest.fixture
def mock_ollama_client(mock_ollama_response):
    valid_json = '{"sentiment": "bullish", "score": 0.8, "reasoning": "Strong upward momentum."}'
    with patch("processing.sentiment.httpx.Client") as mock_client_cls:
        mock_client = MagicMock()
        mock_client_cls.return_value.__enter__ = MagicMock(return_value=mock_client)
        mock_client_cls.return_value.__exit__ = MagicMock(return_value=False)
        mock_client.post.return_value = mock_ollama_response(valid_json)
        yield mock_client


def test_happy_path(mock_ollama_client):
    """Valid JSON response returns correct SentimentResult."""
    result = score_post("BTC", "Bitcoin is mooning!", "Everyone is buying BTC right now.")

    assert isinstance(result, SentimentResult)
    assert result.sentiment == SentimentLabel.BULLISH
    assert result.score == 0.8
    assert result.reasoning == "Strong upward momentum."


def test_malformed_json_raises(mock_ollama_response):
    """Ollama returns garbled text → json.JSONDecodeError raised after 3 retries."""
    with patch("processing.sentiment.httpx.Client") as mock_client_cls:
        mock_client = MagicMock()
        mock_client_cls.return_value.__enter__ = MagicMock(return_value=mock_client)
        mock_client_cls.return_value.__exit__ = MagicMock(return_value=False)
        mock_client.post.return_value = mock_ollama_response("this is not json at all!!!")

        # Eliminate exponential backoff wait so the test runs fast
        score_post.retry.wait = wait_none()
        try:
            with pytest.raises(json.JSONDecodeError):
                score_post("BTC", "test title", None)
        finally:
            # Restore original wait to avoid polluting other tests
            from tenacity import wait_exponential
            score_post.retry.wait = wait_exponential(min=1, max=10)


def test_score_clamping(mock_ollama_response):
    """Ollama returns score: 2.5 → result.score is clamped to 1.0."""
    over_score_json = '{"sentiment": "bullish", "score": 2.5, "reasoning": "Extremely bullish call."}'
    with patch("processing.sentiment.httpx.Client") as mock_client_cls:
        mock_client = MagicMock()
        mock_client_cls.return_value.__enter__ = MagicMock(return_value=mock_client)
        mock_client_cls.return_value.__exit__ = MagicMock(return_value=False)
        mock_client.post.return_value = mock_ollama_response(over_score_json)

        result = score_post("ETH", "ETH to the moon", None)

    assert result.score == 1.0
    assert result.sentiment == SentimentLabel.BULLISH


def test_markdown_fence_stripping(mock_ollama_response):
    """Response wrapped in ```json\\n...\\n``` is still parsed correctly."""
    inner_json = '{"sentiment": "bearish", "score": -0.6, "reasoning": "Market looks very weak."}'
    fenced_response = f"```json\n{inner_json}\n```"

    with patch("processing.sentiment.httpx.Client") as mock_client_cls:
        mock_client = MagicMock()
        mock_client_cls.return_value.__enter__ = MagicMock(return_value=mock_client)
        mock_client_cls.return_value.__exit__ = MagicMock(return_value=False)
        mock_client.post.return_value = mock_ollama_response(fenced_response)

        result = score_post("SOL", "SOL dumping hard", "Big sell-off happening.")

    assert result.sentiment == SentimentLabel.BEARISH
    assert result.score == pytest.approx(-0.6)
    assert result.reasoning == "Market looks very weak."


def test_invalid_sentiment_label_raises(mock_ollama_response):
    """Ollama returns 'very_bullish' as sentiment → ValidationError is raised."""
    bad_label_json = '{"sentiment": "very_bullish", "score": 0.9, "reasoning": "Off-the-charts bullish."}'

    with patch("processing.sentiment.httpx.Client") as mock_client_cls:
        mock_client = MagicMock()
        mock_client_cls.return_value.__enter__ = MagicMock(return_value=mock_client)
        mock_client_cls.return_value.__exit__ = MagicMock(return_value=False)
        mock_client.post.return_value = mock_ollama_response(bad_label_json)

        # Eliminate wait so the test runs fast
        score_post.retry.wait = wait_none()
        try:
            with pytest.raises(ValidationError):
                score_post("DOGE", "DOGE surging", None)
        finally:
            from tenacity import wait_exponential
            score_post.retry.wait = wait_exponential(min=1, max=10)
