# Price Tracker Async Engine

He thong theo doi va canh bao bien dong gia bat dong bo dung FastAPI, Redis Queue, Background Worker, PostgreSQL va Dashboard HTML/Tailwind/Chart.js.

## Chay Local

- Backend API: uvicorn app.main:app --reload
- Worker: python -u -m app.workers.queue_consumer
- Scraper: python -m app.workers.scraper_runner --limit 10
- Test: python -m pytest -q

## Chay Docker Compose

- docker compose up --build
