#!/bin/bash
# Auto-runs on LocalStack startup — creates all required resources

awslocal s3 mb s3://subcurrent-raw
awslocal s3 mb s3://subcurrent-scored

awslocal sns create-topic --name subcurrent-alerts

awslocal cloudwatch put-metric-alarm \
  --alarm-name "SubCurrentPipelineLagHigh" \
  --metric-name "PipelineLagSeconds" \
  --namespace "SubCurrent" \
  --statistic Average \
  --period 60 \
  --evaluation-periods 3 \
  --threshold 300 \
  --comparison-operator GreaterThanThreshold \
  --alarm-actions "arn:aws:sns:us-east-1:000000000000:subcurrent-alerts"

echo "LocalStack init complete."
