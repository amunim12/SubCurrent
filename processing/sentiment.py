import httpx, json, time
import structlog
from tenacity import retry, wait_exponential, stop_after_attempt
from pydantic import BaseModel
from config.settings import settings
from ingestion.schemas import SentimentLabel

log = structlog.get_logger()

class SentimentResult(BaseModel):
    sentiment: SentimentLabel
    score: float
    reasoning: str

@retry(wait=wait_exponential(min=1, max=10), stop=stop_after_attempt(3), reraise=True)
def score_post(coin: str, title: str, body: str | None) -> SentimentResult:
    body_text = body or "(no body)"
    prompt = f"""You are a crypto sentiment analyst. Analyze the following Reddit post about {coin}.

POST TITLE: {title}
POST BODY: {body_text}

Respond ONLY with valid JSON in this exact format, no other text:
{{
  "sentiment": "bullish",
  "score": 0.8,
  "reasoning": "Post expresses strong optimism about {coin} price increase."
}}

Valid sentiment values: "bullish", "bearish", "neutral"
Score: float from -1.0 (max bearish) to 1.0 (max bullish)"""

    start = time.time()
    with httpx.Client(timeout=30) as client:
        resp = client.post(
            f"{settings.ollama_base_url}/api/generate",
            json={"model": settings.ollama_model, "prompt": prompt, "stream": False},
        )
        resp.raise_for_status()
    latency_ms = (time.time() - start) * 1000

    raw = resp.json()["response"].strip()
    # Strip markdown code fences if present
    if raw.startswith("```"):
        raw = raw.split("```")[1]
        if raw.startswith("json"):
            raw = raw[4:]

    parsed = json.loads(raw)
    result = SentimentResult(**parsed)
    # Clamp score to [-1, 1]
    result = SentimentResult(
        sentiment=result.sentiment,
        score=max(-1.0, min(1.0, result.score)),
        reasoning=result.reasoning
    )

    log.info("sentiment.scored", coin=coin, sentiment=result.sentiment,
             score=result.score, latency_ms=round(latency_ms, 1))
    return result
