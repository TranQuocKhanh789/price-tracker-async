from datetime import datetime
from decimal import Decimal
import uuid

from pydantic import BaseModel, ConfigDict, Field, HttpUrl, field_validator, model_validator


class ProductCreate(BaseModel):
    source_url: HttpUrl
    title: str = Field(..., min_length=1, max_length=500)
    currency: str = Field(default="VND", min_length=3, max_length=10)
    image_url: HttpUrl | None = None

    @field_validator("title", mode="before")
    @classmethod
    def strip_title(cls, v: object) -> object:
        return v.strip() if isinstance(v, str) else v

    @field_validator("currency", mode="before")
    @classmethod
    def normalize_currency(cls, v: object) -> object:
        return v.strip().upper() if isinstance(v, str) else v


class PriceSnapshotRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    product_id: uuid.UUID
    price_amount: Decimal
    original_price: Decimal | None
    in_stock: bool
    scraped_at: datetime


class PriceSnapshotIngest(BaseModel):
    price_amount: Decimal = Field(..., gt=0)
    original_price: Decimal | None = Field(default=None, gt=0)
    in_stock: bool = True

    @model_validator(mode="after")
    def validate_prices(self) -> "PriceSnapshotIngest":
        if self.original_price is not None and self.original_price < self.price_amount:
            raise ValueError("original_price không nên nhỏ hơn price_amount")
        return self


class ProductRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    source_domain: str
    source_url: str
    title: str
    currency: str
    image_url: str | None
    is_active: bool
    created_at: datetime


class ProductPriceStats(BaseModel):
    product_id: uuid.UUID
    latest_price: Decimal | None = None
    min_price: Decimal | None = None
    max_price: Decimal | None = None
    snapshot_count: int = 0
    last_scraped_at: datetime | None = None


class WatchRuleCreate(BaseModel):
    user_id: uuid.UUID
    product_id: uuid.UUID
    target_price: Decimal | None = Field(default=None, gt=0)
    drop_percent_threshold: Decimal | None = Field(default=None, gt=0, le=100)
    notify_channel: str = Field(default="telegram", max_length=32)
    channel_target: str | None = Field(default=None, max_length=255)
    cooldown_minutes: int = Field(default=360, ge=1, le=10080)

    @field_validator("notify_channel", mode="before")
    @classmethod
    def normalize_channel(cls, v: object) -> object:
        return v.strip().lower() if isinstance(v, str) else v

    @field_validator("channel_target", mode="before")
    @classmethod
    def clean_channel_target(cls, v: object) -> object:
        if isinstance(v, str):
            cleaned = v.strip()
            return cleaned if cleaned else None
        return v

    @model_validator(mode="after")
    def validate_at_least_one_threshold(self) -> "WatchRuleCreate":
        if self.target_price is None and self.drop_percent_threshold is None:
            raise ValueError(
                "Cần nhập ít nhất target_price hoặc drop_percent_threshold"
            )
        return self


class WatchRuleRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    user_id: uuid.UUID
    product_id: uuid.UUID
    target_price: Decimal | None
    drop_percent_threshold: Decimal | None
    notify_channel: str
    channel_target: str | None
    cooldown_minutes: int
    is_enabled: bool
    created_at: datetime