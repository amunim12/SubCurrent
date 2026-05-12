# SubCurrent — Data Dictionary

All data models are defined in `ingestion/schemas.py` using Pydantic v2.

---

## `SentimentLabel` (Enum)

String enumeration used as the `sentiment` field on `ScoredPost`.

| Value | Description |
|---|---|
| `"bullish"` | Post expresses positive outlook or price increase expectation |
| `"bearish"` | Post expresses negative outlook or price decrease expectation |
| `"neutral"` | Post is informational, mixed, or does not express a directional view |

---

## `RedditPost`

A single Reddit submission attributed to one or more cryptocurrencies. If a post mentions
two coins, the producer emits two separate `RedditPost` messages — one per coin.

| Field | Type | Required | Description | Source | Example | Notes |
|---|---|---|---|---|---|---|
| `post_id` | `str` | Yes | Reddit submission ID (base-36) | PRAW `submission.id` | `"abc123"` | Unique within Reddit; not globally unique across coins — same post ID may appear once per attributed coin |
| `title` | `str` | Yes | Full submission title | PRAW `submission.title` | `"BTC just broke $100k"` | Truncated at Reddit's 300-character limit |
| `body` | `str \| None` | No | Submission selftext (body). `None` for link posts | PRAW `submission.selftext` | `"This is huge for the ecosystem"` | Empty string from PRAW is stored as `None` |
| `author` | `str` | Yes | Reddit username of the post author | `str(submission.author)` | `"u/cryptofan"` | May be `"[deleted]"` if account was removed |
| `subreddit` | `str` | Yes | Subreddit display name (no `r/` prefix) | `submission.subreddit.display_name` | `"Bitcoin"` | One of: Bitcoin, CryptoCurrency, ethereum, solana, dogecoin, cardano |
| `score` | `int` | Yes | Reddit post score (upvotes minus downvotes) at collection time | PRAW `submission.score` | `1247` | Snapshot at collection; does not update |
| `num_comments` | `int` | Yes | Number of comments at collection time | PRAW `submission.num_comments` | `83` | Minimum value: 0 |
| `created_utc` | `datetime` | Yes | UTC timestamp when the post was created on Reddit | `datetime.fromtimestamp(submission.created_utc, tz=timezone.utc)` | `"2026-05-13T10:30:00+00:00"` | Timezone-aware; used for S3 Hive partitioning |
| `url` | `str` | Yes | Canonical URL of the submission | PRAW `submission.url` | `"https://reddit.com/r/Bitcoin/comments/abc123"` | For link posts this is the external URL, not the Reddit thread URL |
| `coin_symbol` | `str` | Yes | Uppercase ticker symbol this post was attributed to | Keyword matching in `ingestion/reddit_producer.py` | `"BTC"` | Must match 1-10 uppercase alphanumeric chars; validated in `storage/paths.py` |
| `collected_at` | `datetime` | Yes | UTC timestamp when the producer collected this post | `datetime.now(timezone.utc)` at producer runtime | `"2026-05-13T10:30:05+00:00"` | Differs from `created_utc` by the streaming delay (typically seconds) |

---

## `ScoredPost`

Extends `RedditPost` with sentiment analysis results from Ollama. Every field from
`RedditPost` is inherited and all additional fields below are added.

| Field | Type | Required | Description | Source | Example | Notes |
|---|---|---|---|---|---|---|
| `sentiment` | `SentimentLabel` | Yes | Categorical sentiment label | Ollama `llama3.2:3b` response | `"bullish"` | One of `bullish`, `bearish`, `neutral` |
| `sentiment_score` | `float` | Yes | Continuous sentiment score | Ollama `llama3.2:3b` response | `0.82` | Range: -1.0 (max bearish) to +1.0 (max bullish). Clamped to `[-1, 1]` after parsing |
| `sentiment_reasoning` | `str` | Yes | One-sentence LLM explanation of the label | Ollama `llama3.2:3b` response | `"Post expresses strong optimism about BTC price increase."` | Provided directly by the model; not post-processed |
| `scored_at` | `datetime` | Yes | UTC timestamp when sentiment scoring completed | `datetime.now(timezone.utc)` in Lambda | `"2026-05-13T10:30:08+00:00"` | Reflects Lambda execution time, not Kafka consumer time |
| `model_version` | `str` | Yes | Ollama model identifier used for scoring | `settings.ollama_model` from `.env` | `"llama3.2:3b"` | Enables reprocessing historical data if model changes |

---

## `PriceSnapshot`

A point-in-time price observation for one cryptocurrency fetched from CoinGecko.

| Field | Type | Required | Description | Source | Example | Notes |
|---|---|---|---|---|---|---|
| `coin_symbol` | `str` | Yes | Uppercase ticker symbol | `config/coins.py` `COINS` dict key | `"ETH"` | One of: BTC, ETH, SOL, DOGE, ADA |
| `price_usd` | `float` | Yes | Current price in US dollars | CoinGecko `/simple/price` `usd` field | `3521.47` | Minimum value: 0. Snapshot at fetch time |
| `market_cap_usd` | `float` | Yes | Total market capitalisation in US dollars | CoinGecko `usd_market_cap` | `423000000000.0` | Minimum value: 0 |
| `volume_24h_usd` | `float` | Yes | 24-hour trading volume in US dollars | CoinGecko `usd_24h_vol` | `18500000000.0` | Minimum value: 0 |
| `price_change_24h_pct` | `float` | Yes | Percentage price change over the past 24 hours | CoinGecko `usd_24h_change` | `-2.34` | Negative values indicate a price decrease. No range constraint |
| `fetched_at` | `datetime` | Yes | UTC timestamp when this snapshot was fetched | `datetime.now(timezone.utc)` in price fetcher | `"2026-05-13T10:30:00+00:00"` | Used as the filename (Unix timestamp) in S3 key for time-series ordering |

---

## S3 JSON Serialisation Notes

All models are serialised with `model.model_dump(mode="json")`, which converts:
- `datetime` fields → ISO 8601 strings with timezone offset (e.g. `"2026-05-13T10:30:00+00:00"`)
- `SentimentLabel` enum → string value (e.g. `"bullish"`)
- `float` fields → JSON numbers

The `scored_at` and `collected_at` fields with `default_factory` are evaluated at
serialisation time, not at class definition time, so they always reflect the actual
timestamp of the operation.
