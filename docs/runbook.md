# SubCurrent — Operational Runbook

This runbook covers day-to-day operation of the SubCurrent pipeline in both local
development and production environments.

---

## 1. Starting and Stopping Services

### Local Development

All services run via Docker Compose or direct Python invocation.

```bash
# Start infrastructure (Kafka, Ollama, LocalStack, Dashboard container)
make start

# Stop all infrastructure
make stop

# Start individual pipeline processes in separate terminals
make producer        # ingestion/reddit_producer.py — streams Reddit posts to Kafka
make price-fetcher   # ingestion/price_fetcher.py  — polls CoinGecko every 60s
make consumer        # processing/kafka_consumer.py — batches posts, invokes Lambda
make dashboard       # dashboard/app.py via Streamlit on http://localhost:8501

# Start all pipeline processes at once (runs in background via &)
make all-services
```

All pipeline processes handle `SIGINT` and `SIGTERM` gracefully. Press `Ctrl-C` in the
terminal running a process to stop it cleanly. The Kafka consumer commits its offset
before shutting down so no messages are replayed unnecessarily.

### Production

```bash
# Start dashboard (only Docker service in prod)
docker-compose -f docker-compose.prod.yml up -d

# Stop dashboard
docker-compose -f docker-compose.prod.yml down

# Pipeline processes (producer, consumer, price-fetcher) should be run as systemd
# services or inside a process manager like supervisord or pm2 on the host.
# Example systemd invocation:
python -m ingestion.reddit_producer
python -m ingestion.price_fetcher
python -m processing.kafka_consumer
```

---

## 2. Checking Pipeline Health

### CloudWatch Metrics (AWS Console or CLI)

The pipeline publishes to the `SubCurrent` namespace in CloudWatch. Key metrics to monitor:

| Metric | Healthy range | Alert threshold |
|---|---|---|
| `PostsScored` | > 0 per Lambda invocation | No alarm; monitor trend |
| `PostsFailed` | 0 | > 10 in 5 minutes |
| `AvgScoringLatencyMs` | < 5000 ms | No alarm; monitor for Ollama degradation |
| `PipelineLagSeconds` | < 60s under normal load | > 300s |
| `Sentiment_Bullish/Bearish/Neutral` | Non-zero | No alarm; monitor distribution |

```bash
# Fetch the latest PipelineLagSeconds data point
aws cloudwatch get-metric-statistics \
  --namespace SubCurrent \
  --metric-name PipelineLagSeconds \
  --statistics Average \
  --period 60 \
  --start-time $(date -u -d '10 minutes ago' +%Y-%m-%dT%H:%M:%SZ) \
  --end-time $(date -u +%Y-%m-%dT%H:%M:%SZ)

# Check alarm states
aws cloudwatch describe-alarms --alarm-names \
  SubCurrent-PipelineLagHigh SubCurrent-ErrorRateHigh \
  --query 'MetricAlarms[*].[AlarmName,StateValue,StateReason]'
```

### Kafka Consumer Lag

Kafka lag measures how many messages the consumer has not yet processed.

```bash
# Using Kafka CLI tools (must be run where kafka-consumer-groups.sh is available,
# e.g. inside the Kafka Docker container)
docker exec -it $(docker ps -q -f name=kafka) \
  kafka-consumer-groups.sh \
  --bootstrap-server localhost:9092 \
  --describe \
  --group sentiment-processor
```

Look at the `LAG` column for the `reddit.raw.posts` topic. A lag above a few hundred
messages under normal traffic indicates the consumer or Lambda is falling behind.

### Checking S3 Data Flow

```bash
# Count raw posts written today (LocalStack example)
aws --endpoint-url http://localhost:4566 s3 ls \
  s3://subcurrent-raw/posts/raw/ --recursive | wc -l

# Count scored posts written today
aws --endpoint-url http://localhost:4566 s3 ls \
  s3://subcurrent-scored/posts/scored/ --recursive | wc -l

# Remove --endpoint-url flag for real AWS
```

If raw posts are accumulating but scored posts are not, the Lambda or Ollama service is
likely the bottleneck (see section 3).

---

## 3. Responding to a PipelineLagHigh Alert

The `SubCurrent-PipelineLagHigh` alarm fires when `PipelineLagSeconds` exceeds 300 seconds
averaged over 3 consecutive minutes. This means posts are queuing in Kafka faster than
they are being consumed and scored.

**Diagnostic steps:**

1. Check whether the Kafka consumer process is running:
   ```bash
   ps aux | grep kafka_consumer
   ```
   If it is not running, restart it: `make consumer` (dev) or restart the systemd service.

2. Check whether Lambda is being invoked successfully:
   ```bash
   aws logs tail /aws/lambda/sentiment-scorer --since 5m
   ```
   Lambda errors will appear here. Common causes: Ollama unreachable, S3 permissions,
   memory exhaustion.

3. Check Ollama availability:
   ```bash
   curl http://localhost:11434/api/tags
   ```
   If Ollama is not responding, restart the container: `docker restart $(docker ps -q -f name=ollama)`

4. If the Lambda invocation is backing up due to concurrency limits, consider reducing
   `LAMBDA_BATCH_SIZE` temporarily to allow more parallel invocations.

5. Once the root cause is resolved, the consumer will automatically drain the Kafka backlog.
   The alarm will auto-resolve once `PipelineLagSeconds` drops below 300s.

---

## 4. Manual Data Backfill

Use the backfill script to ingest historical CoinGecko price data into S3. This is useful
after a pipeline outage or when starting fresh with an existing dashboard that needs
historical context.

```bash
# Backfill the last 7 days of price data
python scripts/backfill.py --days 7

# Backfill the last 30 days
python scripts/backfill.py --days 30
```

The script fetches hourly price data from CoinGecko's `/coins/{id}/market_chart` endpoint
for all five coins and writes each data point as a `PriceSnapshot` JSON to the raw S3
bucket. Because CoinGecko's free tier limits historical granularity to hourly data for
periods longer than 90 days, use a paid API key for longer backfills.

Note: The backfill script does not replay Reddit posts — historical sentiment data from
Reddit is not available via PRAW. For sentiment backfill, use a third-party dataset such
as Pushshift (if available) and load it manually using the same `ScoredPost` schema and
`scored_post_s3_key` path builder.

---

## 5. Changing the Ollama Model

To swap out the sentiment model (e.g. upgrading from `llama3.2:3b` to `llama3.1:8b`):

1. Edit `.env`:
   ```
   OLLAMA_MODEL=llama3.1:8b
   ```

2. Pull the new model into the running Ollama container:
   ```bash
   docker exec $(docker ps -q -f name=ollama) ollama pull llama3.1:8b
   ```
   Or use the convenience target:
   ```bash
   make seed-ollama   # re-reads OLLAMA_MODEL from environment if overridden
   ```

3. Restart the consumer (which re-reads settings on startup):
   ```bash
   # Stop the running consumer (Ctrl-C or kill the process), then:
   make consumer
   ```

4. Restart Lambda (production only). The Lambda environment variable `OLLAMA_MODEL` is not
   currently read by the function — the model name comes from `settings.ollama_model` which
   reads `OLLAMA_MODEL` from the Lambda environment. Update the Lambda environment:
   ```bash
   aws lambda update-function-configuration \
     --function-name sentiment-scorer \
     --environment "Variables={OLLAMA_BASE_URL=http://your-ollama-host:11434,OLLAMA_MODEL=llama3.1:8b}"
   ```

The `model_version` field on every `ScoredPost` records which model produced the score,
so historical scores remain queryable by model version after the change.

---

## 6. Adding a New Coin

To track an additional cryptocurrency (e.g. XRP):

1. Edit `config/coins.py` and add an entry to the `COINS` dict:
   ```python
   COINS: dict[str, Coin] = {
       # ... existing entries ...
       "XRP": Coin(
           symbol="XRP",
           coingecko_id="ripple",
           subreddits=["Ripple", "CryptoCurrency"],
           keywords=["xrp", "ripple"],
       ),
   }
   ```
   - `coingecko_id` must match the ID used in CoinGecko's API (check at
     `https://api.coingecko.com/api/v3/coins/list`).
   - `subreddits` are the subreddits the producer will stream.
   - `keywords` are the lowercase terms used to attribute posts to this coin.

2. Restart the Reddit producer (`make producer`) so it subscribes to the new subreddits.

3. Restart the price fetcher (`make price-fetcher`) so it includes the new coin in its
   CoinGecko request.

4. No changes are needed to the Lambda handler, S3 paths, or dashboard — all components
   read from `COINS` dynamically.

5. In production, also subscribe to the new subreddits in your Reddit app settings if
   you have per-subreddit restrictions.
