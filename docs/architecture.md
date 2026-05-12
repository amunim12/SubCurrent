# SubCurrent — Architecture

## Component Diagram

```mermaid
flowchart LR
    RA[Reddit API\nPRAW] -->|stream submissions| KP[Kafka Producer]
    CG[CoinGecko API] -->|price poll 60s| PF[Price Fetcher]
    KP -->|reddit.raw.posts| KF[Kafka\nreddit.raw.posts]
    PF -->|crypto.prices| KF2[Kafka\ncrypto.prices]
    KF -->|batch of 25| KC[Kafka Consumer]
    KC -->|invoke async| LM[AWS Lambda\nsentiment scorer]
    LM -->|Ollama API| OL[Ollama\nllama3.2:3b]
    LM -->|put_object| S3R[S3 Raw Bucket]
    LM -->|put_object| S3S[S3 Scored Bucket]
    PF -->|put_object| S3R
    LM -->|put_metric_data| CW[CloudWatch]
    CW -->|alarm| SNS[SNS\nEmail Alert]
    S3S -->|read| SD[Streamlit\nDashboard]
    S3R -->|read prices| SD
```

---

## Data Flow

### Reddit Post Flow

1. **Reddit Producer** (`ingestion/reddit_producer.py`) opens a PRAW streaming connection
   to a multi-subreddit feed covering Bitcoin, Ethereum, Solana, Dogecoin, Cardano, and
   the general CryptoCurrency subreddit.
2. Each incoming submission is inspected for coin keywords. A post mentioning both "btc"
   and "eth" produces two separate `RedditPost` messages — one per coin.
3. Messages are serialised to JSON and published to the `reddit.raw.posts` Kafka topic with
   `acks=all` for durability.
4. The **Kafka Consumer** (`processing/kafka_consumer.py`) subscribes with consumer group
   `sentiment-processor` and accumulates posts into an in-memory batch. The batch flushes
   when either 25 posts have accumulated or 30 seconds have elapsed since the last flush.
5. The consumer invokes **AWS Lambda** (`processing/lambda_handler.py`) asynchronously
   (`InvocationType=Event`), passing `{"posts": [...]}` as the event payload.
6. Lambda calls **Ollama** (`processing/sentiment.py`) with a structured prompt and parses
   the JSON response into a `SentimentResult` (label + float score + one-sentence reasoning).
7. Lambda writes both the raw `RedditPost` and the enriched `ScoredPost` to S3, then
   publishes batch metrics to CloudWatch.

### Price Snapshot Flow

1. **Price Fetcher** (`ingestion/price_fetcher.py`) polls the CoinGecko `/simple/price`
   endpoint every `PRICE_POLL_INTERVAL_SECONDS` (default 60s) for all five coins in a
   single HTTP request.
2. Each `PriceSnapshot` is published to the `crypto.prices` Kafka topic (consumed by the
   dashboard for live display) and simultaneously written to the raw S3 bucket.
3. The **Streamlit Dashboard** reads price data directly from S3 to build the correlation
   chart alongside sentiment data.

---

## S3 Bucket Structure

### `subcurrent-raw` — Raw Bucket

Stores every Reddit post and price snapshot before any enrichment.

```
subcurrent-raw/
├── posts/raw/
│   └── coin=BTC/
│       └── year=2026/month=05/day=13/
│           └── abc123.json          ← RedditPost JSON
└── prices/
    └── coin=ETH/
        └── year=2026/month=05/day=13/
            └── 1747123456.json      ← PriceSnapshot JSON (Unix timestamp)
```

Example raw post key:
```
posts/raw/coin=BTC/year=2026/month=05/day=13/abc123xyz.json
```

Example price key:
```
prices/coin=ETH/year=2026/month=05/day=13/1747123456.json
```

### `subcurrent-scored` — Scored Bucket

Stores only posts that have been through the Lambda sentiment scorer. Sentiment is added
as a Hive partition so Athena can filter by label without scanning all data.

```
subcurrent-scored/
└── posts/scored/
    └── coin=BTC/
        └── sentiment=bullish/
            └── year=2026/month=05/day=13/
                └── abc123.json      ← ScoredPost JSON
```

Example scored post key:
```
posts/scored/coin=BTC/sentiment=bullish/year=2026/month=05/day=13/abc123xyz.json
```

The key is deterministic (based on `post_id`), so re-scoring the same post overwrites the
previous result rather than creating a duplicate object.

---

## Lambda Invocation Pattern

The Kafka consumer invokes Lambda with `InvocationType="Event"` (asynchronous). This means:

- The consumer does not wait for the Lambda response before committing the Kafka offset.
- Lambda retries automatically up to two times on failure (AWS default).
- In **local dev mode** (`use_local_lambda=True`), the consumer calls `handler()` directly
  in-process, bypassing the Lambda service entirely. This is how `make consumer` runs in
  development.
- In **production**, the Lambda container image is deployed via ECR and needs network
  access to an Ollama host (configured via `OLLAMA_BASE_URL` in the Lambda environment).

Batch size is controlled by `LAMBDA_BATCH_SIZE` (default 25). The consumer also flushes
after 30 seconds of inactivity regardless of batch size, preventing indefinite delay when
post volume is low.

---

## Local Dev vs. Production Differences

| Concern | Local Dev | Production |
|---|---|---|
| AWS services | LocalStack at `localhost:4566` | Real AWS |
| `AWS_ENDPOINT_URL` | `http://localhost:4566` | Not set (remove from `.env`) |
| AWS credentials | `test` / `test` | Real IAM credentials |
| Lambda invocation | Direct Python function call (`use_local_lambda=True`) | Async Lambda invoke via boto3 |
| Ollama | Docker container on `localhost:11434` | Dedicated host (EC2/GPU server) |
| Kafka | Docker container on `localhost:9092` | Managed Kafka (MSK) or self-hosted |
| Dashboard | `make dashboard` or Docker service | `docker-compose.prod.yml` |
| S3 persistence | Lost on `make stop` unless `localstack_data` volume is retained | Persistent, versioned |
| CloudWatch alarms | Created by `infra/localstack/init-aws.sh` at LocalStack boot | Created by `scripts/setup_aws.sh` |
