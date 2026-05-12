.PHONY: setup start stop test lint seed-ollama

setup:
	cp .env.example .env
	pip install -r requirements.txt -r requirements-dev.txt
	pre-commit install

seed-ollama:
	docker exec $$(docker ps -q -f name=ollama) ollama pull llama3.2:3b

start:
	docker-compose up -d
	@echo "Waiting for services..."
	sleep 10
	$(MAKE) seed-ollama

stop:
	docker-compose down

producer:
	python -m ingestion.reddit_producer

price-fetcher:
	python -m ingestion.price_fetcher

consumer:
	python -m processing.kafka_consumer

dashboard:
	streamlit run dashboard/app.py --server.port 8501

test:
	pytest tests/ -v --tb=short

lint:
	ruff check .
	mypy . --ignore-missing-imports

all-services:
	# Run all pipeline services in parallel (dev only)
	$(MAKE) producer & $(MAKE) price-fetcher & $(MAKE) consumer & $(MAKE) dashboard
