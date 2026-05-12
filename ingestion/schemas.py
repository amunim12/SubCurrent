from pydantic import BaseModel, Field
from datetime import datetime, timezone
from enum import Enum


class SentimentLabel(str, Enum):
    BULLISH = "bullish"
    BEARISH = "bearish"
    NEUTRAL = "neutral"


class RedditPost(BaseModel):
    post_id: str
    title: str
    body: str | None
    author: str
    subreddit: str
    score: int
    num_comments: int = Field(ge=0)
    created_utc: datetime
    url: str
    coin_symbol: str           # Which coin this was attributed to
    collected_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))


class ScoredPost(RedditPost):
    sentiment: SentimentLabel
    sentiment_score: float = Field(ge=-1.0, le=1.0)     # -1.0 (bearish) to +1.0 (bullish)
    sentiment_reasoning: str   # One-sentence LLM explanation
    scored_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    model_version: str


class PriceSnapshot(BaseModel):
    coin_symbol: str
    price_usd: float = Field(ge=0)
    market_cap_usd: float = Field(ge=0)
    volume_24h_usd: float = Field(ge=0)
    price_change_24h_pct: float
    fetched_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
