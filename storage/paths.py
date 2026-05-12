import re

from ingestion.schemas import RedditPost, ScoredPost, PriceSnapshot

_COIN_PATTERN = re.compile(r"^[A-Z0-9]{1,10}$")


def _validate_coin_symbol(symbol: str) -> None:
    if not _COIN_PATTERN.match(symbol):
        raise ValueError(f"Invalid coin_symbol '{symbol}': must be 1-10 uppercase alphanumeric chars")


def raw_post_s3_key(post: RedditPost) -> str:
    _validate_coin_symbol(post.coin_symbol)
    dt = post.created_utc
    return (f"posts/raw/coin={post.coin_symbol}/year={dt.year}/"
            f"month={dt.month:02d}/day={dt.day:02d}/{post.post_id}.json")


def scored_post_s3_key(post: ScoredPost) -> str:
    _validate_coin_symbol(post.coin_symbol)
    dt = post.created_utc
    return (f"posts/scored/coin={post.coin_symbol}/sentiment={post.sentiment.value}/"
            f"year={dt.year}/month={dt.month:02d}/day={dt.day:02d}/{post.post_id}.json")


def price_s3_key(snap: PriceSnapshot) -> str:
    _validate_coin_symbol(snap.coin_symbol)
    dt = snap.fetched_at
    ts = int(dt.timestamp())
    return (f"prices/coin={snap.coin_symbol}/year={dt.year}/"
            f"month={dt.month:02d}/day={dt.day:02d}/{ts}.json")
