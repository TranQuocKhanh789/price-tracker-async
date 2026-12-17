from fastapi import Depends, FastAPI
from redis import Redis
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.core.config import settings
from app.db.session import get_db

app = FastAPI(title=settings.app_name)


@app.get("/health")
def health_check(db: Session = Depends(get_db)):
    db.execute(text("SELECT 1"))

    redis_client = Redis.from_url(settings.redis_url, decode_responses=True)
    try:
        redis_ok = redis_client.ping()
    finally:
        redis_client.close()

    return {
        "status": "ok",
        "env": settings.app_env,
        "database": "connected",
        "redis": "connected" if redis_ok else "unreachable",
    }
from fastapi import Depends, FastAPI
from redis import Redis
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.api.routes import router as tracker_router
from app.core.config import settings
from app.db.session import get_db

app = FastAPI(title=settings.app_name)
app.include_router(tracker_router)


@app.get("/health")
def health_check(db: Session = Depends(get_db)):
    db.execute(text("SELECT 1"))

    redis_client = Redis.from_url(settings.redis_url, decode_responses=True)
    try:
        redis_ok = redis_client.ping()
    finally:
        redis_client.close()

    return {
        "status": "ok",
        "env": settings.app_env,
        "database": "connected",
        "redis": "connected" if redis_ok else "unreachable",
    }

from pathlib import Path as _Path
from fastapi.responses import FileResponse as _FileResponse

@app.get("/", include_in_schema=False)
def serve_dashboard():
    html_path = _Path(__file__).resolve().parents[2] / "frontend" / "index.html"
    return _FileResponse(html_path)
