import boto3
import structlog
from config.settings import settings

log = structlog.get_logger()


class AlertSender:
    def __init__(self):
        kwargs = dict(region_name=settings.aws_default_region)
        if settings.aws_endpoint_url:
            kwargs["endpoint_url"] = settings.aws_endpoint_url
        self._client = boto3.client("sns", **kwargs)

    def send(self, subject: str, message: str) -> None:
        try:
            self._client.publish(
                TopicArn=settings.sns_alert_topic_arn,
                Subject=subject[:100],
                Message=message,
            )
            log.info("alert.sent", subject=subject)
        except Exception as e:
            log.error("alert.failed", subject=subject, error=str(e))
