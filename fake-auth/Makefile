format:
	uv run ruff format .

lint:
	uv run ruff check .
	uv run ty check

test:
	uv run pytest --cov=fake_auth --cov-fail-under=90
