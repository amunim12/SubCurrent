#!/bin/bash
# Run once to set up production AWS resources
set -e

REGION="us-east-1"
ACCOUNT_ID=$(aws sts get-caller-identity --query Account --output text)

echo "Creating S3 buckets..."
aws s3 mb s3://subcurrent-raw --region $REGION || true
aws s3 mb s3://subcurrent-scored --region $REGION || true

# Enable versioning
aws s3api put-bucket-versioning \
  --bucket subcurrent-raw \
  --versioning-configuration Status=Enabled

echo "Creating SNS topic..."
TOPIC_ARN=$(aws sns create-topic --name subcurrent-alerts --query TopicArn --output text)
echo "SNS Topic: $TOPIC_ARN"

echo "Creating CloudWatch alarms..."
aws cloudwatch put-metric-alarm \
  --alarm-name "SubCurrent-PipelineLagHigh" \
  --alarm-description "Pipeline lag exceeded 5 minutes" \
  --metric-name "PipelineLagSeconds" \
  --namespace "SubCurrent" \
  --statistic Average \
  --period 60 \
  --evaluation-periods 3 \
  --threshold 300 \
  --comparison-operator GreaterThanThreshold \
  --alarm-actions "$TOPIC_ARN" \
  --region $REGION

aws cloudwatch put-metric-alarm \
  --alarm-name "SubCurrent-ErrorRateHigh" \
  --alarm-description "Scoring error rate exceeded 5%" \
  --metric-name "PostsFailed" \
  --namespace "SubCurrent" \
  --statistic Sum \
  --period 300 \
  --evaluation-periods 2 \
  --threshold 10 \
  --comparison-operator GreaterThanThreshold \
  --alarm-actions "$TOPIC_ARN" \
  --region $REGION

echo "Deploying Lambda..."
aws ecr create-repository --repository-name sentiment-scorer --region $REGION || true
ECR_URI="$ACCOUNT_ID.dkr.ecr.$REGION.amazonaws.com/sentiment-scorer"
aws ecr get-login-password --region $REGION | docker login --username AWS --password-stdin "$ECR_URI"
docker build -t sentiment-scorer -f infra/lambda/Dockerfile .
docker tag sentiment-scorer:latest "$ECR_URI:latest"
docker push "$ECR_URI:latest"

aws lambda create-function \
  --function-name sentiment-scorer \
  --package-type Image \
  --code ImageUri="$ECR_URI:latest" \
  --role "arn:aws:iam::$ACCOUNT_ID:role/lambda-sentiment-role" \
  --timeout 300 \
  --memory-size 512 \
  --environment "Variables={OLLAMA_BASE_URL=http://your-ollama-host:11434}" \
  --region $REGION || \
aws lambda update-function-code \
  --function-name sentiment-scorer \
  --image-uri "$ECR_URI:latest" \
  --region $REGION

echo "Setup complete."
