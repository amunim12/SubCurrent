import json
import boto3
import structlog
from botocore.exceptions import ClientError
from tenacity import retry, wait_exponential, stop_after_attempt
from config.settings import settings

log = structlog.get_logger()


class S3Client:
    def __init__(self):
        kwargs = dict(
            region_name=settings.aws_default_region,
            aws_access_key_id=settings.aws_access_key_id,
            aws_secret_access_key=settings.aws_secret_access_key,
        )
        if settings.aws_endpoint_url:
            kwargs["endpoint_url"] = settings.aws_endpoint_url
        self._client = boto3.client("s3", **kwargs)

    @retry(wait=wait_exponential(min=1, max=8), stop=stop_after_attempt(3))
    def put_json(self, bucket: str, key: str, data: dict) -> None:
        body = json.dumps(data, default=str).encode("utf-8")
        self._client.put_object(Bucket=bucket, Key=key, Body=body,
                                ContentType="application/json")
        log.debug("s3.put", bucket=bucket, key=key, bytes=len(body))

    @retry(wait=wait_exponential(min=1, max=8), stop=stop_after_attempt(3))
    def get_json(self, bucket: str, key: str) -> dict:
        resp = self._client.get_object(Bucket=bucket, Key=key)
        return json.loads(resp["Body"].read())

    def list_keys(self, bucket: str, prefix: str) -> list[str]:
        paginator = self._client.get_paginator("list_objects_v2")
        keys = []
        for page in paginator.paginate(Bucket=bucket, Prefix=prefix):
            for obj in page.get("Contents", []):
                keys.append(obj["Key"])
        return keys

    def ensure_bucket(self, bucket: str) -> None:
        try:
            self._client.head_bucket(Bucket=bucket)
        except ClientError as e:
            if e.response["Error"]["Code"] not in ("404", "NoSuchBucket"):
                raise
            try:
                self._client.create_bucket(Bucket=bucket)
                log.info("s3.bucket_created", bucket=bucket)
            except ClientError as create_err:
                if create_err.response["Error"]["Code"] not in ("BucketAlreadyExists", "BucketAlreadyOwnedByYou"):
                    raise
                log.debug("s3.bucket_already_exists", bucket=bucket)
