```
╔══════════════════════════════════════════════════════════════════╗
║                                                                  ║
║   Reddit  ──►  Kafka  ──►  Lambda/Ollama  ──►  S3  ──►  Streamlit  ║
║                                                                  ║
║              [ SubCurrent ]  Real-time sentiment pipeline        ║
╚══════════════════════════════════════════════════════════════════╝
```

**SubCurrent: Real-time Reddit sentiment vs crypto price correlation dashboard.**

---

## Business Problem & Impact

Crypto traders lack a real-time signal that correlates Reddit community sentiment with
price movements. Manually monitoring dozens of subreddits while tracking five
cryptocurrency prices is impossible at scale: by the time a human reads and synthesises
hundreds of posts, the market has already moved.

SubCurrent solves this with a fully automated pipeline. It streams Reddit posts about the
top 5 cryptocurrencies (BTC, ETH, SOL, DOGE, ADA), scores each post with a locally-hosted
LLM (no per-inference API cost), persists every result to S3 in Hive-partitioned layout,
and surfaces a live Streamlit dashboard that overlays Reddit sentiment with CoinGecko price
data — giving traders a continuous, quantitative signal without any manual effort.

---

## Pipeline Architecture

```
Reddit API (PRAW)
     │
     ▼ stream submissions
Kafka Producer ──────────────────────────────┐
     │                                        │
     ▼ reddit.raw.posts                       │
Kafka Broker                                  │
     │                                        │
     ▼ batch (25 posts)                       │
Kafka Consumer                                │
     │                                        │
     ▼ invoke                                 │
AWS Lambda                                    │
     │                    CoinGecko API       │
     ▼                         │              │
Ollama (llama3.2:3b)           ▼              │
     │                   Price Fetcher        │
     ▼ sentiment result       │               │
S3 Scored Bucket ◄────────────┘               │
S3 Raw Bucket ◄────────────────────────────────┘
     │
     ▼
Streamlit Dashboard ──► CloudWatch/SNS Alerts
```

---

## Tech Stack

| Layer | Tool | Tier |
|---|---|---|
| Data source | Reddit PRAW + CoinGecko API | Free |
| Message bus | Kafka (Docker) | Free |
| Sentiment engine | Ollama (llama3.2:3b) | Free/local |
| Trigger + scoring | AWS Lambda | Free (1M req/mo) |
| Storage | AWS S3 | Free (5 GB) |
| Observability | AWS CloudWatch + SNS | Free tier |
| Dashboard | Streamlit | Free |
| Local cloud emulation | LocalStack (dev only) | Free |

---

## Quick Start

```bash
git clone <repo>
cd subcurrent
make setup          # installs deps, copies .env
# Edit .env with your Reddit API credentials
make start          # starts Docker services (Kafka, Ollama, LocalStack, Dashboard)
make all-services   # starts producer, consumer, price-fetcher
# Open http://localhost:8501
```

`make start` pulls the `llama3.2:3b` model into the Ollama container automatically via
`make seed-ollama`. On first run this may take a few minutes depending on connection speed.

---

## Configuration Reference

All configuration is loaded from `.env` (copied from `.env.example` by `make setup`).

| Variable | Purpose | Default |
|---|---|---|
| `REDDIT_CLIENT_ID` | Reddit OAuth app client ID | *(required)* |
| `REDDIT_CLIENT_SECRET` | Reddit OAuth app client secret | *(required)* |
| `REDDIT_USER_AGENT` | PRAW user-agent string | `subcurrent/1.0 by u/yourusername` |
| `AWS_ACCESS_KEY_ID` | AWS credentials (use `test` for LocalStack) | `test` |
| `AWS_SECRET_ACCESS_KEY` | AWS credentials (use `test` for LocalStack) | `test` |
| `AWS_DEFAULT_REGION` | AWS region | `us-east-1` |
| `AWS_ENDPOINT_URL` | Override AWS endpoint for LocalStack. **Remove in prod.** | `http://localhost:4566` |
| `S3_RAW_BUCKET` | S3 bucket for raw posts and price snapshots | `subcurrent-raw` |
| `S3_SCORED_BUCKET` | S3 bucket for sentiment-scored posts | `subcurrent-scored` |
| `KAFKA_BOOTSTRAP_SERVERS` | Kafka broker address | `localhost:9092` |
| `KAFKA_TOPIC_RAW_POSTS` | Topic for raw Reddit posts | `reddit.raw.posts` |
| `KAFKA_TOPIC_PRICES` | Topic for price snapshots | `crypto.prices` |
| `KAFKA_CONSUMER_GROUP` | Consumer group ID | `sentiment-processor` |
| `OLLAMA_BASE_URL` | Ollama API base URL | `http://localhost:11434` |
| `OLLAMA_MODEL` | Model to use for sentiment scoring | `llama3.2:3b` |
| `LAMBDA_FUNCTION_NAME` | Name of the deployed Lambda function | `sentiment-scorer` |
| `LAMBDA_BATCH_SIZE` | Posts per Lambda invocation | `25` |
| `SNS_ALERT_TOPIC_ARN` | SNS topic ARN for pipeline alerts | *(required for alerts)* |
| `PIPELINE_LAG_THRESHOLD_SECONDS` | Seconds lag before PipelineLagHigh alarm fires | `300` |
| `ERROR_RATE_THRESHOLD_PERCENT` | Error % before ErrorRateHigh alarm fires | `5.0` |
| `STREAMLIT_PORT` | Dashboard server port | `8501` |
| `PRICE_POLL_INTERVAL_SECONDS` | How often price fetcher polls CoinGecko | `60` |
| `DASHBOARD_LOOKBACK_HOURS` | Hours of history shown in dashboard | `24` |

---

## AWS Deployment

For production, swap LocalStack for real AWS credentials.

```bash
# Set up real AWS credentials in .env (remove AWS_ENDPOINT_URL line)
scripts/setup_aws.sh   # creates S3 buckets, SNS, CloudWatch alarms, Lambda
# Deploy dashboard to your server
docker-compose -f docker-compose.prod.yml up -d
```

`scripts/setup_aws.sh` creates:
- Two S3 buckets (`subcurrent-raw`, `subcurrent-scored`) with versioning enabled
- SNS topic `subcurrent-alerts`
- CloudWatch alarms: `SubCurrent-PipelineLagHigh` and `SubCurrent-ErrorRateHigh`
- Lambda function `sentiment-scorer` deployed as a container image via ECR

The Lambda requires an IAM role `lambda-sentiment-role` with S3 write and CloudWatch
`PutMetricData` permissions. Create this role manually before running the script.

---

## Running Tests

```bash
make test
# or
pytest tests/ -v
```

The test suite uses `pytest` with `moto` for S3/CloudWatch mocking and `pytest-mock` for
unit isolation. Integration tests (`tests/integration/`) require LocalStack to be running
(`make start`).

---

## Project Structure

```
subcurrent/
├── README.md                      # This file
├── Makefile                       # Dev workflow targets
├── docker-compose.yml             # Local dev services (Kafka, Ollama, LocalStack, Dashboard)
├── docker-compose.prod.yml        # Production: dashboard only
├── Dockerfile.dashboard           # Dashboard container image
├── .env.example                   # Environment variable template
├── requirements.txt               # Runtime dependencies
├── requirements-dev.txt           # Dev/test dependencies
│
├── config/
│   ├── coins.py                   # COINS dict: symbol → CoinGecko ID, subreddits, keywords
│   └── settings.py                # Pydantic-settings config loaded from .env
│
├── ingestion/
│   ├── reddit_producer.py         # PRAW stream → Kafka producer
│   ├── price_fetcher.py           # CoinGecko poll → Kafka + S3
│   └── schemas.py                 # Pydantic models: RedditPost, ScoredPost, PriceSnapshot
│
├── processing/
│   ├── kafka_consumer.py          # Batch consumer → Lambda invocation
│   ├── lambda_handler.py          # Lambda entry point: score batch, write S3, emit metrics
│   └── sentiment.py               # Ollama HTTP call + JSON parsing → SentimentResult
│
├── storage/
│   ├── s3_client.py               # Thin boto3 wrapper for put_json / get_json
│   └── paths.py                   # Hive-partitioned S3 key builders
│
├── monitoring/
│   ├── cloudwatch.py              # MetricsPublisher: put_metric_data wrapper
│   └── alerts.py                  # AlertSender: SNS publish wrapper
│
├── dashboard/
│   ├── app.py                     # Streamlit app entry point
│   ├── charts.py                  # Altair/Plotly chart builders
│   └── data_loader.py             # Reads scored posts + prices from S3
│
├── scripts/
│   ├── setup_aws.sh               # One-time prod AWS resource creation
│   ├── seed_ollama.sh             # Pull llama3.2:3b into running Ollama container
│   └── backfill.py                # Historical price backfill from CoinGecko
│
├── infra/
│   ├── lambda/
│   │   ├── Dockerfile             # Lambda container image
│   │   └── requirements.txt       # Lambda-specific deps
│   └── localstack/
│       └── init-aws.sh            # Auto-init S3/SNS/CloudWatch on LocalStack start
│
├── tests/
│   ├── conftest.py                # Shared fixtures (moto mocks, sample data)
│   ├── unit/
│   │   ├── test_schemas.py        # Pydantic model validation
│   │   ├── test_s3_paths.py       # S3 key generation
│   │   ├── test_s3_client.py      # S3 put/get with moto
│   │   ├── test_sentiment.py      # Ollama call mocking
│   │   ├── test_kafka_consumer.py # Consumer batch logic
│   │   ├── test_price_fetcher.py  # CoinGecko response parsing
│   │   └── test_monitoring.py     # CloudWatch metric publishing
│   └── integration/
│       └── test_lambda_handler.py # Full handler invocation with LocalStack
│
└── docs/
    ├── architecture.md            # Mermaid component diagram + data flow
    ├── data_dictionary.md         # All schema fields documented
    └── runbook.md                 # Operational playbook
```

---

## Key Design Decisions

- **Local Ollama instead of OpenAI API**: Zero inference cost, data privacy, and model
  swap without code changes — just update `OLLAMA_MODEL` in `.env`.

- **LocalStack for dev**: Full AWS stack locally without cloud costs during development.
  The `AWS_ENDPOINT_URL` toggle in `.env` is the only difference between local and prod.

- **Kafka as message bus**: Decouples producers from consumers, enables replay and
  backpressure. If the Lambda quota is exhausted, posts queue in Kafka rather than dropping.

- **Hive-partitioned S3 keys**: Keys like
  `posts/scored/coin=BTC/sentiment=bullish/year=2026/month=05/day=13/<id>.json`
  enable cheap Athena queries by partition without maintaining a database.

- **Batch Lambda invocation**: 25-post batches reduce Lambda invocations 25x vs per-post
  calls, keeping the pipeline within the free tier and reducing Ollama round-trip overhead.

---

## Monitoring & Alerting

CloudWatch alarms (namespace `SubCurrent`):

| Alarm | Condition | Action |
|---|---|---|
| `SubCurrent-PipelineLagHigh` | `PipelineLagSeconds` avg > 300s for 3 consecutive minutes | Publish to SNS |
| `SubCurrent-ErrorRateHigh` | `PostsFailed` sum > 10 in 5 minutes | Publish to SNS |

SNS topic `subcurrent-alerts` delivers email/SMS to subscribed endpoints.

Metrics published on every Lambda invocation:

| Metric | Unit | Description |
|---|---|---|
| `PostsScored` | Count | Successfully scored posts in batch |
| `PostsFailed` | Count | Posts that raised an exception during scoring |
| `AvgScoringLatencyMs` | Milliseconds | Mean Ollama round-trip per batch |
| `Sentiment_Bullish` | Count | Bullish-labelled posts in batch |
| `Sentiment_Bearish` | Count | Bearish-labelled posts in batch |
| `Sentiment_Neutral` | Count | Neutral-labelled posts in batch |
| `PipelineLagSeconds` | Seconds | Time between last flush and current flush |

---

## Known Limitations & Future Work

- **Rate limiting**: CoinGecko free tier is 5-50 req/min. The price fetcher polls every
  60 seconds which stays within limits for 5 coins, but production should use a paid API
  key to avoid 429 errors during traffic spikes.

- **Ollama latency**: `llama3.2:3b` on CPU averages 2-5 seconds per post. Running on a
  GPU host reduces this significantly; swapping to a larger model improves accuracy at the
  cost of more latency.

- **No deduplication**: If the Kafka consumer restarts mid-batch and the offset was not
  committed, the same posts can be scored a second time. S3 object keys are deterministic
  (post ID in path), so the duplicate write is idempotent, but CloudWatch metrics will be
  double-counted.

- **Future**: Add more coins, support Twitter/X sentiment, add a price prediction model
  trained on the correlation signal, support Kafka Streams for stateful windowed aggregation.
