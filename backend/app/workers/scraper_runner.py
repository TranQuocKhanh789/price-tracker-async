import argparse
import importlib
import pkgutil
import random
import time
from decimal import Decimal

import app.models as models_pkg
from app.db.session import SessionLocal
from app.workers.queue_consumer import enqueue_snapshot_job


def _resolve_product_model():
    for attr in dir(models_pkg):
        obj = getattr(models_pkg, attr)
        if hasattr(obj, '__table__') and 'product' in attr.lower():
            return obj
    if hasattr(models_pkg, '__path__'):
        for _, mod_name, _ in pkgutil.iter_modules(models_pkg.__path__):
            module = importlib.import_module(f'app.models.{mod_name}')
            for attr in dir(module):
                obj = getattr(module, attr)
                if hasattr(obj, '__table__') and 'product' in attr.lower():
                    return obj
    raise ImportError('Khong tim thay model Product trong app.models')


def run_batch_scrape(limit: int = 10, drop_chance: float = 0.45) -> int:
    ProductModel = _resolve_product_model()
    db = SessionLocal()
    pushed = 0
    try:
        products = db.query(ProductModel).limit(limit).all()
        for prod in products:
            base = random.choice([850_000, 1_200_000, 2_500_000, 5_400_000, 12_800_000, 24_500_000])
            factor = random.uniform(0.84, 0.96) if random.random() < drop_chance else random.uniform(0.97, 1.06)
            price_val = max(50_000, int(round((base * factor) / 10_000) * 10_000))
            in_stock = random.random() > 0.1
            enqueue_snapshot_job(product_id=prod.id, price_amount=Decimal(price_val), in_stock=in_stock)
            pushed += 1
        return pushed
    finally:
        db.close()


def main() -> None:
    parser = argparse.ArgumentParser(description='Push simulated price snapshots to Redis queue')
    parser.add_argument('--limit', type=int, default=10)
    parser.add_argument('--interval', type=int, default=0)
    args = parser.parse_args()
    if args.interval <= 0:
        count = run_batch_scrape(limit=args.limit)
        print(f'[SCRAPER] Da day {count} snapshot jobs vao Redis queue.', flush=True)
        return
    try:
        while True:
            count = run_batch_scrape(limit=args.limit)
            print(f'[SCRAPER] Da day {count} snapshot jobs vao Redis queue.', flush=True)
            time.sleep(args.interval)
    except KeyboardInterrupt:
        print('\n[SCRAPER] Da dung scraper.', flush=True)


if __name__ == '__main__':
    main()
