from ingestion.schemas import RedditPost, ScoredPost, PriceSnapshot


def raw_post_s3_key(post: RedditPost) -> str:
    dt = post.created_utc
    return (f"posts/raw/coin={post.coin_symbol}/year={dt.year}/"
            f"month={dt.month:02d}/day={dt.day:02d}/{post.post_id}.json")


def scored_post_s3_key(post: ScoredPost) -> str:
    dt = post.created_utc
    return (f"posts/scored/coin={post.coin_symbol}/sentiment={post.sentiment.value}/"
            f"year={dt.year}/month={dt.month:02d}/day={dt.day:02d}/{post.post_id}.json")


def price_s3_key(snap: PriceSnapshot) -> str:
    dt = snap.fetched_at
    ts = int(dt.timestamp())
    return (f"prices/coin={snap.coin_symbol}/year={dt.year}/"
            f"month={dt.month:02d}/day={dt.day:02d}/{ts}.json")
