import signal, json, time
import praw
import structlog
from kafka import KafkaProducer
from tenacity import retry, wait_exponential, stop_after_attempt
from config.settings import settings
from config.coins import COINS, ALL_SUBREDDITS
from ingestion.schemas import RedditPost
from datetime import datetime, timezone

log = structlog.get_logger()

def attribute_coins(title: str, body: str | None) -> list[str]:
    """Return list of coin symbols mentioned in post text."""
    text = f"{title} {body or ''}".lower()
    return [symbol for symbol, coin in COINS.items()
            if any(kw in text for kw in coin.keywords)]

def build_producer() -> KafkaProducer:
    return KafkaProducer(
        bootstrap_servers=settings.kafka_bootstrap_servers,
        value_serializer=lambda v: json.dumps(v).encode("utf-8"),
        acks="all",
        retries=5,
    )

def run():
    reddit = praw.Reddit(
        client_id=settings.reddit_client_id,
        client_secret=settings.reddit_client_secret,
        user_agent=settings.reddit_user_agent,
    )
    producer = build_producer()
    subreddit = reddit.subreddit("+".join(ALL_SUBREDDITS))

    shutdown = False
    def _handle_signal(sig, frame):
        nonlocal shutdown
        shutdown = True

    signal.signal(signal.SIGINT, _handle_signal)
    signal.signal(signal.SIGTERM, _handle_signal)

    log.info("producer.started", subreddits=ALL_SUBREDDITS)

    for submission in subreddit.stream.submissions(skip_existing=True, pause_after=5):
        if shutdown:
            break
        if submission is None:
            continue
        coins = attribute_coins(submission.title, submission.selftext)
        if not coins:
            continue
        for coin in coins:
            post = RedditPost(
                post_id=submission.id,
                title=submission.title,
                body=submission.selftext or None,
                author=str(submission.author),
                subreddit=submission.subreddit.display_name,
                score=submission.score,
                num_comments=submission.num_comments,
                created_utc=datetime.fromtimestamp(submission.created_utc, tz=timezone.utc),
                url=submission.url,
                coin_symbol=coin,
            )
            producer.send(settings.kafka_topic_raw_posts, value=post.model_dump(mode="json"))
            log.info("post.produced", post_id=post.post_id, coin=coin, subreddit=post.subreddit)

    producer.flush()
    producer.close()
    log.info("producer.stopped")

if __name__ == "__main__":
    run()
