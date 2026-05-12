import json, time
import boto3
import structlog
from kafka import KafkaConsumer
from config.settings import settings
from processing.lambda_handler import handler as local_handler
from monitoring.cloudwatch import MetricsPublisher

log = structlog.get_logger()

def build_lambda_client():
    kwargs = dict(region_name=settings.aws_default_region)
    if settings.aws_endpoint_url:
        kwargs["endpoint_url"] = settings.aws_endpoint_url
    return boto3.client("lambda", **kwargs)

def run(use_local_lambda: bool = False):
    consumer = KafkaConsumer(
        settings.kafka_topic_raw_posts,
        bootstrap_servers=settings.kafka_bootstrap_servers,
        group_id=settings.kafka_consumer_group,
        value_deserializer=lambda m: json.loads(m.decode("utf-8")),
        auto_offset_reset="latest",
        enable_auto_commit=False,
        max_poll_records=settings.lambda_batch_size,
    )
    lambda_client = None if use_local_lambda else build_lambda_client()
    metrics = MetricsPublisher()
    batch = []
    last_flush = time.time()

    log.info("consumer.started", topic=settings.kafka_topic_raw_posts)

    for message in consumer:
        batch.append(message.value)
        lag_seconds = time.time() - last_flush

        should_flush = (
            len(batch) >= settings.lambda_batch_size
            or lag_seconds >= 30  # flush every 30s regardless
        )

        if should_flush:
            metrics.put("PipelineLagSeconds", lag_seconds, unit="Seconds")
            event = {"posts": batch}

            if use_local_lambda:
                local_handler(event, context=None)
            else:
                lambda_client.invoke(
                    FunctionName=settings.lambda_function_name,
                    InvocationType="Event",  # async
                    Payload=json.dumps(event).encode(),
                )

            log.info("batch.flushed", size=len(batch), lag_s=round(lag_seconds, 1))
            consumer.commit()
            batch.clear()
            last_flush = time.time()

if __name__ == "__main__":
    # In dev: use_local_lambda=True bypasses real Lambda
    run(use_local_lambda=True)
