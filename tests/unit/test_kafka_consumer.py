import pytest
from unittest.mock import patch, MagicMock


def test_build_lambda_client_includes_endpoint_url():
    """Test that endpoint_url is included in boto3.client call when aws_endpoint_url is set."""
    with patch("processing.kafka_consumer.settings") as mock_settings:
        mock_settings.aws_default_region = "us-east-1"
        mock_settings.aws_endpoint_url = "http://localhost:4566"
        with patch("processing.kafka_consumer.boto3") as mock_boto:
            mock_boto.client = MagicMock(return_value=MagicMock())
            from processing.kafka_consumer import build_lambda_client
            build_lambda_client()
            mock_boto.client.assert_called_once_with(
                "lambda",
                region_name="us-east-1",
                endpoint_url="http://localhost:4566"
            )


def test_build_lambda_client_no_endpoint_url():
    """Test that endpoint_url is not included when aws_endpoint_url is None."""
    with patch("processing.kafka_consumer.settings") as mock_settings:
        mock_settings.aws_default_region = "us-west-2"
        mock_settings.aws_endpoint_url = None
        with patch("processing.kafka_consumer.boto3") as mock_boto:
            mock_boto.client = MagicMock(return_value=MagicMock())
            from processing.kafka_consumer import build_lambda_client
            build_lambda_client()
            # Verify that boto3.client was called without endpoint_url
            call_kwargs = mock_boto.client.call_args[1]
            assert "endpoint_url" not in call_kwargs
            assert call_kwargs == {"region_name": "us-west-2"}
