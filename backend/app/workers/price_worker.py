from datetime import datetime, timedelta, timezone
from decimal import Decimal
import uuid

from sqlalchemy import desc, select
from sqlalchemy.orm import Session

from app.models.tracker import AlertLog, PriceSnapshot, Product, WatchRule
from app.services.notifier import send_notification


def _is_in_cooldown(db: Session, rule: WatchRule, now: datetime) -> bool:
    last_sent_at = db.scalar(
        select(AlertLog.sent_at)
        .where(
            AlertLog.watch_rule_id == rule.id,
            AlertLog.status == "sent",
        )
        .order_by(desc(AlertLog.sent_at), desc(AlertLog.id))
        .limit(1)
    )
    if last_sent_at is None:
        return False
    return (now - last_sent_at) < timedelta(minutes=rule.cooldown_minutes)


def _should_trigger_alert(
    rule: WatchRule,
    current_price: Decimal,
    previous_price: Decimal | None,
) -> tuple[bool, str]:
    reasons: list[str] = []

    if rule.target_price is not None and current_price <= rule.target_price:
        reasons.append(
            f"Giá hiện tại ({current_price}) <= giá mục tiêu ({rule.target_price})"
        )

    if (
        rule.drop_percent_threshold is not None
        and previous_price is not None
        and previous_price > 0
        and current_price < previous_price
    ):
        drop_pct = ((previous_price - current_price) / previous_price) * Decimal("100")
        if drop_pct >= rule.drop_percent_threshold:
            reasons.append(
                f"Giá giảm {drop_pct:.2f}% ({previous_price} -> {current_price}), vượt ngưỡng {rule.drop_percent_threshold}%"
            )

    if reasons:
        return True, "; ".join(reasons)
    return False, ""


def process_price_snapshot(
    db: Session,
    product_id: uuid.UUID,
    price_amount: Decimal,
    original_price: Decimal | None = None,
    in_stock: bool = True,
) -> dict:
    product = db.get(Product, product_id)
    if not product:
        raise ValueError(f"Không tìm thấy sản phẩm {product_id}")

    previous_snapshot = db.scalar(
        select(PriceSnapshot)
        .where(PriceSnapshot.product_id == product_id)
        .order_by(desc(PriceSnapshot.scraped_at), desc(PriceSnapshot.id))
        .limit(1)
    )
    previous_price = previous_snapshot.price_amount if previous_snapshot else None

    now = datetime.now(timezone.utc)
    snapshot = PriceSnapshot(
        product_id=product.id,
        price_amount=price_amount,
        original_price=original_price,
        in_stock=in_stock,
        scraped_at=now,
    )
    db.add(snapshot)
    db.flush()

    rules = list(
        db.scalars(
            select(WatchRule).where(
                WatchRule.product_id == product.id,
                WatchRule.is_enabled.is_(True),
            )
        ).all()
    )

    triggered_alerts = 0
    skipped_cooldown = 0

    for rule in rules:
        matched, reason = _should_trigger_alert(
            rule=rule,
            current_price=price_amount,
            previous_price=previous_price,
        )
        if not matched:
            continue

        if _is_in_cooldown(db, rule, now):
            skipped_cooldown += 1
            continue

        message = (
            f"[Price Tracker] {product.title}\n"
            f"Giá mới: {price_amount} {product.currency}\n"
            f"Lý do: {reason}\n"
            f"Link: {product.source_url}"
        )
        ok, err = send_notification(
            channel=rule.notify_channel,
            message=message,
            channel_target=rule.channel_target,
        )
        log = AlertLog(
            watch_rule_id=rule.id,
            triggered_price=price_amount,
            channel=rule.notify_channel,
            status="sent" if ok else "failed",
            error_message=err,
            sent_at=now,
        )
        db.add(log)
        if ok:
            triggered_alerts += 1

    db.commit()
    db.refresh(snapshot)

    return {
        "snapshot_id": snapshot.id,
        "product_id": str(product.id),
        "price_amount": str(snapshot.price_amount),
        "previous_price": str(previous_price) if previous_price is not None else None,
        "triggered_alerts": triggered_alerts,
        "skipped_cooldown": skipped_cooldown,
    }