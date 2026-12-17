import json
from decimal import Decimal
import time
import uuid

from redis import Redis
from redis.exceptions import TimeoutError as RedisTimeoutError

from app.core.config import settings
from app.db.session import SessionLocal
from app.workers.price_worker import process_price_snapshot

QUEUE_NAME = "price_snapshot_jobs"


def enqueue_snapshot_job(
    product_id: uuid.UUID,
    price_amount: Decimal,
    original_price: Decimal | None = None,
    in_stock: bool = True,
) -> int:
    payload = {
        "product_id": str(product_id),
        "price_amount": str(price_amount),
        "original_price": str(original_price) if original_price is not None else None,
        "in_stock": in_stock,
    }
    client = Redis.from_url(settings.redis_url, decode_responses=True, socket_timeout=5)
    try:
        return int(client.rpush(QUEUE_NAME, json.dumps(payload)))
    finally:
        client.close()


def run_consumer_loop(poll_timeout: int = 5) -> None:
    print(f"[WORKER] Đang lắng nghe '{QUEUE_NAME}' tại {settings.redis_url} (Ctrl+C để dừng)", flush=True)
    client = Redis.from_url(
        settings.redis_url,
        decode_responses=True,
        socket_timeout=poll_timeout + 5,
    )
    try:
        while True:
            try:
                item = client.blpop(QUEUE_NAME, timeout=poll_timeout)
            except RedisTimeoutError:
                print("[WORKER] Queue đang trống, vẫn đang chờ...", flush=True)
                continue

            if not item:
                print("[WORKER] Queue đang trống, vẫn đang chờ...", flush=True)
                continue

            _, raw_job = item
            try:
                job = json.loads(raw_job)
                db = SessionLocal()
                try:
                    result = process_price_snapshot(
                        db=db,
                        product_id=uuid.UUID(job["product_id"]),
                        price_amount=Decimal(str(job["price_amount"])),
                        original_price=(
                            Decimal(str(job["original_price"]))
                            if job.get("original_price") is not None
                            else None
                        ),
                        in_stock=bool(job.get("in_stock", True)),
                    )
                    print(f"[WORKER OK] {result}", flush=True)
                finally:
                    db.close()
            except Exception as exc:
                print(f"[WORKER ERR] Lỗi xử lý job '{raw_job}': {exc}", flush=True)
                time.sleep(1)
    except KeyboardInterrupt:
        print("\n[WORKER] Đã dừng worker.", flush=True)
    finally:
        client.close()


if __name__ == "__main__":
    run_consumer_loop()
