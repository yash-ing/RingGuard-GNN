.PHONY: install test quality demo api dashboard docker-up
install:
	uv sync --extra dev --extra analytics
quality:
	uv run ruff check .
	uv run pyright
test:
	uv run pytest
demo:
	uv run ringguard prepare
api:
	uv run uvicorn app.api:app --host 127.0.0.1 --port 8000
dashboard:
	cd frontend && npm run dev
docker-up:
	docker compose up --build
