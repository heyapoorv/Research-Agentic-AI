.PHONY: help up down test lint format

help:
	@echo "Available commands:"
	@echo "  up      : Start the docker-compose stack"
	@echo "  down    : Stop the docker-compose stack"
	@echo "  test    : Run pytest in the backend"
	@echo "  lint    : Run ruff and mypy"
	@echo "  format  : Run black and ruff format"

up:
	docker-compose up -d

down:
	docker-compose down

test:
	cd backend && pytest

lint:
	cd backend && ruff check . && mypy .

format:
	cd backend && black . && ruff format .
