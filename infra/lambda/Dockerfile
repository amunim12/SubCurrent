FROM public.ecr.aws/lambda/python:3.11
COPY requirements.txt .
RUN pip install -r requirements.txt
COPY processing/lambda_handler.py processing/sentiment.py ./processing/
COPY ingestion/schemas.py ./ingestion/
COPY storage/ ./storage/
COPY monitoring/ ./monitoring/
COPY config/ ./config/
CMD ["processing.lambda_handler.handler"]
