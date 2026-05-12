"""Unit tests for storage/s3_client.py — uses mocked boto3, no moto."""

import json
import pytest
from unittest.mock import MagicMock, patch
from botocore.exceptions import ClientError


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def make_client_error(code: str) -> ClientError:
    return ClientError({"Error": {"Code": code, "Message": ""}}, "TestOperation")


@pytest.fixture
def mock_s3_client():
    with patch("storage.s3_client.boto3") as mock_boto:
        mock_client = MagicMock()
        mock_boto.client.return_value = mock_client
        yield mock_client


# ---------------------------------------------------------------------------
# 1. put_json encodes dict as UTF-8 JSON and calls put_object correctly
# ---------------------------------------------------------------------------

def test_put_json_calls_put_object(mock_s3_client):
    from storage.s3_client import S3Client
    client = S3Client()
    client._client = mock_s3_client

    client.put_json("my-bucket", "my-key", {"foo": "bar"})

    mock_s3_client.put_object.assert_called_once()
    call_kwargs = mock_s3_client.put_object.call_args[1]
    assert call_kwargs["Bucket"] == "my-bucket"
    assert call_kwargs["Key"] == "my-key"
    assert json.loads(call_kwargs["Body"]) == {"foo": "bar"}
    assert call_kwargs["ContentType"] == "application/json"


# ---------------------------------------------------------------------------
# 2. get_json deserializes the response body
# ---------------------------------------------------------------------------

def test_get_json_returns_parsed_data(mock_s3_client):
    from storage.s3_client import S3Client
    client = S3Client()
    client._client = mock_s3_client

    payload = {"price": 42000, "coin": "BTC"}
    mock_body = MagicMock()
    mock_body.read.return_value = json.dumps(payload).encode("utf-8")
    mock_s3_client.get_object.return_value = {"Body": mock_body}

    result = client.get_json("my-bucket", "my-key")

    mock_s3_client.get_object.assert_called_once_with(Bucket="my-bucket", Key="my-key")
    assert result == payload


# ---------------------------------------------------------------------------
# 3. list_keys paginates correctly (2 pages × 2 keys)
# ---------------------------------------------------------------------------

def test_list_keys_returns_all_keys_from_pages(mock_s3_client):
    from storage.s3_client import S3Client
    client = S3Client()
    client._client = mock_s3_client

    page1 = {"Contents": [{"Key": "prefix/a.json"}, {"Key": "prefix/b.json"}]}
    page2 = {"Contents": [{"Key": "prefix/c.json"}, {"Key": "prefix/d.json"}]}

    mock_paginator = MagicMock()
    mock_paginator.paginate.return_value = [page1, page2]
    mock_s3_client.get_paginator.return_value = mock_paginator

    keys = client.list_keys("my-bucket", "prefix/")

    mock_s3_client.get_paginator.assert_called_once_with("list_objects_v2")
    mock_paginator.paginate.assert_called_once_with(Bucket="my-bucket", Prefix="prefix/")
    assert keys == ["prefix/a.json", "prefix/b.json", "prefix/c.json", "prefix/d.json"]


# ---------------------------------------------------------------------------
# 4. ensure_bucket calls create_bucket when head_bucket raises 404
# ---------------------------------------------------------------------------

def test_ensure_bucket_creates_if_missing(mock_s3_client):
    from storage.s3_client import S3Client
    client = S3Client()
    client._client = mock_s3_client

    mock_s3_client.head_bucket.side_effect = make_client_error("404")

    client.ensure_bucket("new-bucket")

    mock_s3_client.create_bucket.assert_called_once_with(Bucket="new-bucket")


# ---------------------------------------------------------------------------
# 5. ensure_bucket skips create_bucket when head_bucket succeeds
# ---------------------------------------------------------------------------

def test_ensure_bucket_skips_if_exists(mock_s3_client):
    from storage.s3_client import S3Client
    client = S3Client()
    client._client = mock_s3_client

    # head_bucket succeeds (no exception)
    mock_s3_client.head_bucket.return_value = {}

    client.ensure_bucket("existing-bucket")

    mock_s3_client.create_bucket.assert_not_called()


# ---------------------------------------------------------------------------
# 6. ensure_bucket handles race condition (head_bucket 404, create_bucket races)
# ---------------------------------------------------------------------------

def test_ensure_bucket_handles_race_condition(mock_s3_client):
    from storage.s3_client import S3Client
    client = S3Client()
    client._client = mock_s3_client

    mock_s3_client.head_bucket.side_effect = make_client_error("404")
    mock_s3_client.create_bucket.side_effect = make_client_error("BucketAlreadyExists")

    # Must not raise
    client.ensure_bucket("contested-bucket")

    mock_s3_client.create_bucket.assert_called_once_with(Bucket="contested-bucket")
