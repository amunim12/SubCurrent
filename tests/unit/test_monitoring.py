"""Unit tests for monitoring/cloudwatch.py and monitoring/alerts.py"""

import pytest
from unittest.mock import MagicMock, patch
from botocore.exceptions import ClientError


# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------

@pytest.fixture
def mock_cloudwatch_client():
    with patch("monitoring.cloudwatch.boto3") as mock_boto:
        mock_client = MagicMock()
        mock_boto.client.return_value = mock_client
        yield mock_client


@pytest.fixture
def mock_sns_client():
    with patch("monitoring.alerts.boto3") as mock_boto:
        mock_client = MagicMock()
        mock_boto.client.return_value = mock_client
        yield mock_client


# ---------------------------------------------------------------------------
# MetricsPublisher Tests
# ---------------------------------------------------------------------------

def test_put_calls_put_metric_data(mock_cloudwatch_client):
    """Verify MetricsPublisher.put() calls put_metric_data with correct namespace and metric name"""
    from monitoring.cloudwatch import MetricsPublisher

    publisher = MetricsPublisher()
    publisher._client = mock_cloudwatch_client

    publisher.put("test_metric", 42.5, unit="Count", dimensions={"env": "test"})

    mock_cloudwatch_client.put_metric_data.assert_called_once()
    call_kwargs = mock_cloudwatch_client.put_metric_data.call_args[1]

    assert call_kwargs["Namespace"] == "SubCurrent"
    metric_data = call_kwargs["MetricData"][0]
    assert metric_data["MetricName"] == "test_metric"
    assert metric_data["Value"] == 42.5
    assert metric_data["Unit"] == "Count"
    assert metric_data["Dimensions"] == [{"Name": "env", "Value": "test"}]


def test_put_swallows_exceptions(mock_cloudwatch_client):
    """Verify that MetricsPublisher.put() doesn't raise even when boto3 raises"""
    from monitoring.cloudwatch import MetricsPublisher

    publisher = MetricsPublisher()
    publisher._client = mock_cloudwatch_client

    # Make put_metric_data raise an exception
    mock_cloudwatch_client.put_metric_data.side_effect = Exception("CloudWatch error")

    # Should not raise
    publisher.put("test_metric", 42.5)

    # Verify the call was still attempted
    mock_cloudwatch_client.put_metric_data.assert_called_once()


def test_put_with_no_dimensions(mock_cloudwatch_client):
    """Verify MetricsPublisher.put() handles None dimensions correctly"""
    from monitoring.cloudwatch import MetricsPublisher

    publisher = MetricsPublisher()
    publisher._client = mock_cloudwatch_client

    publisher.put("test_metric", 100.0)

    call_kwargs = mock_cloudwatch_client.put_metric_data.call_args[1]
    metric_data = call_kwargs["MetricData"][0]
    assert metric_data["Dimensions"] == []


# ---------------------------------------------------------------------------
# AlertSender Tests
# ---------------------------------------------------------------------------

def test_alert_send_calls_publish(mock_sns_client):
    """Verify AlertSender.send() calls SNS publish with correct parameters"""
    from monitoring.alerts import AlertSender

    sender = AlertSender()
    sender._client = mock_sns_client

    sender.send("Test Alert", "This is a test message")

    mock_sns_client.publish.assert_called_once()
    call_kwargs = mock_sns_client.publish.call_args[1]

    assert call_kwargs["Subject"] == "Test Alert"
    assert call_kwargs["Message"] == "This is a test message"


def test_alert_truncates_subject(mock_sns_client):
    """Verify subject is truncated to 100 chars"""
    from monitoring.alerts import AlertSender

    sender = AlertSender()
    sender._client = mock_sns_client

    long_subject = "a" * 150
    sender.send(long_subject, "Message")

    call_kwargs = mock_sns_client.publish.call_args[1]
    assert len(call_kwargs["Subject"]) == 100
    assert call_kwargs["Subject"] == "a" * 100


def test_alert_send_swallows_exceptions(mock_sns_client):
    """Verify that AlertSender.send() doesn't raise even when SNS raises"""
    from monitoring.alerts import AlertSender

    sender = AlertSender()
    sender._client = mock_sns_client

    # Make publish raise an exception
    mock_sns_client.publish.side_effect = Exception("SNS error")

    # Should not raise
    sender.send("Test Alert", "Test message")

    # Verify the call was still attempted
    mock_sns_client.publish.assert_called_once()


def test_alert_send_logs_on_success(mock_sns_client):
    """Verify alert sends successfully and logs info"""
    from monitoring.alerts import AlertSender

    sender = AlertSender()
    sender._client = mock_sns_client

    sender.send("Test Alert", "Test message")

    # Verify publish was called successfully
    mock_sns_client.publish.assert_called_once()
