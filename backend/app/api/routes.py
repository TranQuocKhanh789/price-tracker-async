from urllib.parse import urlparse
import uuid

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import desc, func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.db.session import get_db
from app.models.tracker import PriceSnapshot, Product, User, WatchRule
from app.schemas.tracker import (
    PriceSnapshotRead,
    ProductCreate,
    ProductPriceStats,
    ProductRead,
    WatchRuleCreate,
    WatchRuleRead,
)

router = APIRouter(prefix="/api/v1", tags=["tracker"])


@router.post("/users/dev-seed", status_code=status.HTTP_201_CREATED)
def seed_dev_user(db: Session = Depends(get_db)):
    """Tạo tài khoản dev mẫu để test nhanh trước khi làm Auth đầy đủ."""
    dev_email = "dev@pricetracker.local"
    existing = db.scalar(select(User).where(User.email == dev_email))
    if existing:
        return {"id": existing.id, "email": existing.email}

    user = User(
        email=dev_email,
        password_hash="dev_only_not_for_production",
        role="user",
    )
    db.add(user)
    db.commit()
    db.refresh(user)
    return {"id": user.id, "email": user.email}


@router.post(
    "/products",
    response_model=ProductRead,
    status_code=status.HTTP_201_CREATED,
)
def create_product(payload: ProductCreate, db: Session = Depends(get_db)):
    url_str = str(payload.source_url)
    existing = db.scalar(select(Product).where(Product.source_url == url_str))
    if existing:
        return existing

    parsed = urlparse(url_str)
    domain = parsed.netloc.lower()
    if not domain:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Không xác định được domain từ source_url",
        )

    product = Product(
        source_domain=domain,
        source_url=url_str,
        title=payload.title,
        currency=payload.currency,
        image_url=str(payload.image_url) if payload.image_url else None,
    )
    db.add(product)
    try:
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Sản phẩm đã tồn tại trong hệ thống",
        ) from exc

    db.refresh(product)
    return product


@router.get("/products", response_model=list[ProductRead])
def list_products(
    limit: int = Query(default=20, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    db: Session = Depends(get_db),
):
    stmt = (
        select(Product)
        .where(Product.is_active.is_(True))
        .order_by(desc(Product.created_at))
        .limit(limit)
        .offset(offset)
    )
    return list(db.scalars(stmt).all())


@router.get("/products/{product_id}/stats", response_model=ProductPriceStats)
def get_product_price_stats(product_id: uuid.UUID, db: Session = Depends(get_db)):
    product = db.get(Product, product_id)
    if not product:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Không tìm thấy sản phẩm",
        )

    agg_row = db.execute(
        select(
            func.min(PriceSnapshot.price_amount),
            func.max(PriceSnapshot.price_amount),
            func.count(PriceSnapshot.id),
            func.max(PriceSnapshot.scraped_at),
        ).where(PriceSnapshot.product_id == product_id)
    ).one()

    latest_snapshot = db.scalar(
        select(PriceSnapshot)
        .where(PriceSnapshot.product_id == product_id)
        .order_by(desc(PriceSnapshot.scraped_at), desc(PriceSnapshot.id))
        .limit(1)
    )

    return ProductPriceStats(
        product_id=product_id,
        latest_price=latest_snapshot.price_amount if latest_snapshot else None,
        min_price=agg_row[0],
        max_price=agg_row[1],
        snapshot_count=agg_row[2] or 0,
        last_scraped_at=agg_row[3],
    )


@router.get("/products/{product_id}/history", response_model=list[PriceSnapshotRead])
def get_price_history(
    product_id: uuid.UUID,
    limit: int = Query(default=100, ge=1, le=1000),
    db: Session = Depends(get_db),
):
    product = db.get(Product, product_id)
    if not product:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Không tìm thấy sản phẩm",
        )

    stmt = (
        select(PriceSnapshot)
        .where(PriceSnapshot.product_id == product_id)
        .order_by(desc(PriceSnapshot.scraped_at), desc(PriceSnapshot.id))
        .limit(limit)
    )
    return list(db.scalars(stmt).all())


@router.post(
    "/watch-rules",
    response_model=WatchRuleRead,
    status_code=status.HTTP_201_CREATED,
)
def create_watch_rule(payload: WatchRuleCreate, db: Session = Depends(get_db)):
    if not db.get(User, payload.user_id):
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Không tìm thấy user_id",
        )
    if not db.get(Product, payload.product_id):
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Không tìm thấy product_id",
        )

    rule = WatchRule(
        user_id=payload.user_id,
        product_id=payload.product_id,
        target_price=payload.target_price,
        drop_percent_threshold=payload.drop_percent_threshold,
        notify_channel=payload.notify_channel,
        channel_target=payload.channel_target,
        cooldown_minutes=payload.cooldown_minutes,
    )
    db.add(rule)
    db.commit()
    db.refresh(rule)
    return rule


@router.get("/watch-rules", response_model=list[WatchRuleRead])
def list_watch_rules(
    user_id: uuid.UUID | None = Query(default=None),
    db: Session = Depends(get_db),
):
    stmt = select(WatchRule).order_by(desc(WatchRule.created_at))
    if user_id:
        stmt = stmt.where(WatchRule.user_id == user_id)
    return list(db.scalars(stmt).all())
from app.schemas.tracker import (
    PriceSnapshotIngest,
    PriceSnapshotRead,
    ProductCreate,
    ProductPriceStats,
    ProductRead,
    WatchRuleCreate,
    WatchRuleRead,
)
from app.workers.queue_consumer import enqueue_snapshot_job


@router.post("/products/{product_id}/snapshots", status_code=status.HTTP_202_ACCEPTED)
def ingest_price_snapshot(
    product_id: uuid.UUID,
    payload: PriceSnapshotIngest,
    db: Session = Depends(get_db),
):
    product = db.get(Product, product_id)
    if not product:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Kh?ng t?m th?y s?n ph?m {product_id}",
        )
    queue_length = enqueue_snapshot_job(
        product_id=product.id,
        price_amount=payload.price_amount,
        original_price=payload.original_price,
        in_stock=payload.in_stock,
    )
    return {
        "status": "queued",
        "queue": "price_snapshot_jobs",
        "queue_length": queue_length,
        "product_id": str(product.id),
        "price_amount": str(payload.price_amount),
    }

@router.post("/products/{product_id}/snapshots", status_code=status.HTTP_202_ACCEPTED)
def ingest_price_snapshot(
    product_id: uuid.UUID,
    payload: PriceSnapshotIngest,
    db: Session = Depends(get_db),
):
    product = db.get(Product, product_id)
    if not product:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Không tìm thấy sản phẩm {product_id}",
        )
    queue_length = enqueue_snapshot_job(
        product_id=product.id,
        price_amount=payload.price_amount,
        original_price=payload.original_price,
        in_stock=payload.in_stock,
    )
    return {
        "status": "queued",
        "queue": "price_snapshot_jobs",
        "queue_length": queue_length,
        "product_id": str(product.id),
        "price_amount": str(payload.price_amount),
    }


from typing import Optional
from pydantic import BaseModel, Field


class WatchRuleUpdate(BaseModel):
    target_price: Optional[float] = Field(default=None, gt=0)
    drop_percent_threshold: Optional[float] = Field(default=None, gt=0, le=100)
    cooldown_minutes: Optional[int] = Field(default=None, ge=0)
    is_active: Optional[bool] = None


@router.get("/alert-logs")
def list_alert_logs(
    limit: int = 50,
    product_id: Optional[uuid.UUID] = None,
    db: Session = Depends(get_db),
):
    from app.models import AlertLog, Product

    q = (
        db.query(AlertLog, Product)
        .outerjoin(Product, AlertLog.product_id == Product.id)
        .order_by(AlertLog.triggered_at.desc())
    )
    if product_id:
        q = q.filter(AlertLog.product_id == product_id)

    rows = q.limit(limit).all()
    return [
        {
            "id": log.id,
            "rule_id": log.rule_id,
            "product_id": str(log.product_id),
            "product_name": prod.name if prod else None,
            "triggered_price": str(log.triggered_price),
            "reason": log.reason,
            "channel": log.channel,
            "status": log.status,
            "error_message": log.error_message,
            "triggered_at": log.triggered_at.isoformat() if log.triggered_at else None,
        }
        for log, prod in rows
    ]


@router.get("/watch-rules")
def list_watch_rules(
    product_id: Optional[uuid.UUID] = None,
    db: Session = Depends(get_db),
):
    from app.models import WatchRule

    q = db.query(WatchRule).order_by(WatchRule.id.desc())
    if product_id:
        q = q.filter(WatchRule.product_id == product_id)
    rules = q.all()
    return [
        {
            "id": r.id,
            "user_id": r.user_id,
            "product_id": str(r.product_id),
            "target_price": str(r.target_price) if r.target_price is not None else None,
            "drop_percent_threshold": (
                str(r.drop_percent_threshold) if r.drop_percent_threshold is not None else None
            ),
            "cooldown_minutes": r.cooldown_minutes,
            "is_active": r.is_active,
        }
        for r in rules
    ]


@router.patch("/watch-rules/{rule_id}")
def update_watch_rule(
    rule_id: int,
    payload: WatchRuleUpdate,
    db: Session = Depends(get_db),
):
    from decimal import Decimal
    from app.models import WatchRule

    rule = db.get(WatchRule, rule_id)
    if not rule:
        raise HTTPException(status_code=404, detail="Không tìm thấy watch rule")

    if payload.target_price is not None:
        rule.target_price = Decimal(str(payload.target_price))
    if payload.drop_percent_threshold is not None:
        rule.drop_percent_threshold = Decimal(str(payload.drop_percent_threshold))
    if payload.cooldown_minutes is not None:
        rule.cooldown_minutes = payload.cooldown_minutes
    if payload.is_active is not None:
        rule.is_active = payload.is_active

    db.commit()
    db.refresh(rule)
    return {
        "id": rule.id,
        "product_id": str(rule.product_id),
        "target_price": str(rule.target_price) if rule.target_price is not None else None,
        "drop_percent_threshold": (
            str(rule.drop_percent_threshold) if rule.drop_percent_threshold is not None else None
        ),
        "cooldown_minutes": rule.cooldown_minutes,
        "is_active": rule.is_active,
    }


@router.delete("/watch-rules/{rule_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_watch_rule(rule_id: int, db: Session = Depends(get_db)):
    from app.models import WatchRule

    rule = db.get(WatchRule, rule_id)
    if not rule:
        raise HTTPException(status_code=404, detail="Không tìm thấy watch rule")
    db.delete(rule)
    db.commit()
    return None
