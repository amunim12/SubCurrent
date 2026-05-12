from pydantic import BaseModel, Field
from datetime import datetime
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
    num_comments: int
    created_utc: datetime
    url: str
    coin_symbol: str           # Which coin this was attributed to
    collected_at: datetime = Field(default_factory=datetime.utcnow)


class ScoredPost(RedditPost):
    sentiment: SentimentLabel
    sentiment_score: float     # -1.0 (bearish) to +1.0 (bullish)
    sentiment_reasoning: str   # One-sentence LLM explanation
    scored_at: datetime = Field(default_factory=datetime.utcnow)
    model_version: str


class PriceSnapshot(BaseModel):
    coin_symbol: str
    price_usd: float
    market_cap_usd: float
    volume_24h_usd: float
    price_change_24h_pct: float
    fetched_at: datetime = Field(default_factory=datetime.utcnow)
