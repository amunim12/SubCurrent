import json, time
import structlog
from ingestion.schemas import RedditPost, ScoredPost, SentimentLabel
from processing.sentiment import score_post
from storage.s3_client import S3Client
from storage.paths import raw_post_s3_key, scored_post_s3_key
from monitoring.cloudwatch import MetricsPublisher
from config.settings import settings

log = structlog.get_logger()

def handler(event: dict, context) -> dict:
    """
    Lambda event format:
    {
      "posts": [ <RedditPost JSON>, ... ]
    }
    """
    posts_raw = event.get("posts", [])
    s3 = S3Client()
    metrics = MetricsPublisher()

    results = {"scored": 0, "failed": 0, "sentiment_counts": {"bullish": 0, "bearish": 0, "neutral": 0}}
    latencies = []

    for post_dict in posts_raw:
        try:
            post = RedditPost(**post_dict)
            t0 = time.time()
            sentiment_result = score_post(post.coin_symbol, post.title, post.body)
            latency_ms = (time.time() - t0) * 1000
            latencies.append(latency_ms)

            scored = ScoredPost(
                **post.model_dump(),
                sentiment=sentiment_result.sentiment,
                sentiment_score=sentiment_result.score,
                sentiment_reasoning=sentiment_result.reasoning,
                model_version=settings.ollama_model,
            )

            # Write raw post
            s3.put_json(settings.s3_raw_bucket, raw_post_s3_key(post), post.model_dump(mode="json"))
            # Write scored post
            s3.put_json(settings.s3_scored_bucket, scored_post_s3_key(scored), scored.model_dump(mode="json"))

            results["scored"] += 1
            results["sentiment_counts"][sentiment_result.sentiment.value] += 1

        except Exception as e:
            log.error("post.scoring_failed", post_id=post_dict.get("post_id"), error=str(e))
            results["failed"] += 1

    # Publish metrics
    metrics.put("PostsScored", results["scored"], unit="Count")
    metrics.put("PostsFailed", results["failed"], unit="Count")
    if latencies:
        metrics.put("AvgScoringLatencyMs", sum(latencies) / len(latencies), unit="Milliseconds")
    for label, count in results["sentiment_counts"].items():
        metrics.put(f"Sentiment_{label.title()}", count, unit="Count")

    log.info("batch.complete", **results)
    return results
