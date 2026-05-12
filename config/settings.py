from pydantic_settings import BaseSettings, SettingsConfigDict
from pydantic import Field


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    # Reddit
    reddit_client_id: str = ""
    reddit_client_secret: str = ""
    reddit_user_agent: str = ""

    # AWS
    aws_access_key_id: str = "test"
    aws_secret_access_key: str = "test"
    aws_default_region: str = "us-east-1"
    aws_endpoint_url: str | None = None   # None = real AWS, set for LocalStack

    # S3
    s3_raw_bucket: str = "subcurrent-raw"
    s3_scored_bucket: str = "subcurrent-scored"

    # Kafka
    kafka_bootstrap_servers: str = "localhost:9092"
    kafka_topic_raw_posts: str = "reddit.raw.posts"
    kafka_topic_prices: str = "crypto.prices"
    kafka_consumer_group: str = "sentiment-processor"

    # Ollama
    ollama_base_url: str = "http://localhost:11434"
    ollama_model: str = "llama3.2:3b"

    # Lambda
    lambda_function_name: str = "sentiment-scorer"
    lambda_batch_size: int = 25

    # Monitoring
    sns_alert_topic_arn: str = ""
    pipeline_lag_threshold_seconds: int = 300
    error_rate_threshold_percent: float = 5.0

    # Dashboard
    streamlit_port: int = 8501
    price_poll_interval_seconds: int = 60
    dashboard_lookback_hours: int = 24


settings = Settings()
