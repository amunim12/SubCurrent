import boto3
import structlog
from datetime import datetime, timezone
from config.settings import settings

log = structlog.get_logger()
NAMESPACE = "SubCurrent"


class MetricsPublisher:
    def __init__(self):
        kwargs = dict(region_name=settings.aws_default_region)
        if settings.aws_endpoint_url:
            kwargs["endpoint_url"] = settings.aws_endpoint_url
        self._client = boto3.client("cloudwatch", **kwargs)

    def put(self, metric_name: str, value: float, unit: str = "None",
            dimensions: dict | None = None) -> None:
        dims = [{"Name": k, "Value": v} for k, v in (dimensions or {}).items()]
        try:
            self._client.put_metric_data(
                Namespace=NAMESPACE,
                MetricData=[{
                    "MetricName": metric_name,
                    "Value": value,
                    "Unit": unit,
                    "Timestamp": datetime.now(tz=timezone.utc),
                    "Dimensions": dims,
                }],
            )
        except Exception as e:
            log.warning("cloudwatch.put_failed", metric=metric_name, error=str(e))
