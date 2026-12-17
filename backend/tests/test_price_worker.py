import importlib
import inspect
import pkgutil
import uuid
from decimal import Decimal

import app.models as models_pkg
from app.db.session import SessionLocal
from app.workers.price_worker import process_price_snapshot
from app.workers.queue_consumer import QUEUE_NAME, enqueue_snapshot_job


def _find_product_model():
    for attr in dir(models_pkg):
        obj = getattr(models_pkg, attr)
        if hasattr(obj, "__table__") and "product" in attr.lower():
            return obj
    if hasattr(models_pkg, "__path__"):
        for _, mod_name, _ in pkgutil.iter_modules(models_pkg.__path__):
            m = importlib.import_module(f"app.models.{mod_name}")
            for attr in dir(m):
                obj = getattr(m, attr)
                if hasattr(obj, "__table__") and "product" in attr.lower():
                    return obj
    return None


def test_enqueue_snapshot_job_pushes_to_redis(monkeypatch):
    pushed_items = []

    class DummyRedis:
        def __init__(self, *args, **kwargs):
            pass

        def rpush(self, queue_name, payload):
            pushed_items.append((queue_name, payload))
            return len(pushed_items)

        def close(self):
            pass

    monkeypatch.setattr("app.workers.queue_consumer.Redis.from_url", lambda *a, **kw: DummyRedis())

    pid = uuid.uuid4()
    q_len = enqueue_snapshot_job(product_id=pid, price_amount=Decimal("1500000"), in_stock=True)

    assert q_len == 1
    assert len(pushed_items) == 1
    assert pushed_items[0][0] == QUEUE_NAME
    assert str(pid) in pushed_items[0][1]


def test_process_price_snapshot_signature_and_callable():
    assert callable(process_price_snapshot)
    sig = inspect.signature(process_price_snapshot)
    assert len(sig.parameters) >= 2


def test_sample_product_exists_in_db():
    ProductModel = _find_product_model()
    assert ProductModel is not None, "Không tìm thấy model Product trong app.models"
    db = SessionLocal()
    try:
        count = db.query(ProductModel).count()
        assert count >= 1
    finally:
        db.close()
