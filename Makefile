.PHONY: help build up down logs test clean install dev

help: ## Show this help message
	@echo 'Usage: make [target]'
	@echo ''
	@echo 'Available targets:'
	@grep -E '^[a-zA-Z_-]+:.*?## .*$$' $(MAKEFILE_LIST) | sort | awk 'BEGIN {FS = ":.*?## "}; {printf "  \033[36m%-15s\033[0m %s\n", $$1, $$2}'

build: ## Build Docker images
	docker-compose build

up: ## Start all services
	docker-compose up -d
	@echo "Services starting... Wait 30 seconds for initialization"
	@echo "API will be available at http://localhost:8000"
	@echo "API docs at http://localhost:8000/docs"

up-build: ## Build and start all services
	docker-compose up --build -d
	@echo "Services starting... Wait 30 seconds for initialization"

down: ## Stop all services
	docker-compose down

down-clean: ## Stop all services and remove volumes
	docker-compose down -v
	@echo "Cleaned up all containers and volumes"

logs: ## Show logs from all services
	docker-compose logs -f

logs-api: ## Show API logs
	docker-compose logs -f api

logs-worker: ## Show worker logs
	docker-compose logs -f worker

logs-kafka: ## Show Kafka logs
	docker-compose logs -f kafka

restart: ## Restart all services
	docker-compose restart

restart-api: ## Restart API service
	docker-compose restart api

restart-worker: ## Restart worker service
	docker-compose restart worker

status: ## Show status of all services
	docker-compose ps

install: ## Install Python dependencies locally
	pip install -r requirements.txt

test: ## Run tests
	pytest -v

test-cov: ## Run tests with coverage
	pytest --cov=src --cov-report=html --cov-report=term

test-api: ## Run API tests only
	pytest tests/test_api.py -v

test-tasks: ## Run task tests only
	pytest tests/test_tasks.py -v

dev-api: ## Run API in development mode (local)
	uvicorn src.main:app --reload --host 0.0.0.0 --port 8000

dev-worker: ## Run Celery worker in development mode (local)
	celery -A src.worker.celery_app worker -l info --concurrency=2

dev-consumer: ## Run Kafka consumer in development mode (local)
	python -m src.tasks

clean: ## Clean up Python cache files
	find . -type d -name __pycache__ -exec rm -rf {} + 2>/dev/null || true
	find . -type f -name "*.pyc" -delete
	find . -type d -name "*.egg-info" -exec rm -rf {} + 2>/dev/null || true
	find . -type d -name ".pytest_cache" -exec rm -rf {} + 2>/dev/null || true
	rm -rf htmlcov .coverage

health: ## Check API health
	@curl -s http://localhost:8000/health | python -m json.tool

docs: ## Open API documentation
	@echo "Opening API docs in browser..."
	@python -m webbrowser http://localhost:8000/docs

scale-workers: ## Scale workers to 3 instances
	docker-compose up -d --scale worker=3

format: ## Format code with black (if installed)
	@command -v black >/dev/null 2>&1 && black src/ tests/ || echo "black not installed"

lint: ## Lint code with flake8 (if installed)
	@command -v flake8 >/dev/null 2>&1 && flake8 src/ tests/ || echo "flake8 not installed"
