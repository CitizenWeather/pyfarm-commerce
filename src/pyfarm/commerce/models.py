"""Pydantic models for pyfarm-commerce harvest logging and revenue tracking."""

from __future__ import annotations

from datetime import datetime
from enum import Enum
from typing import Optional

from pydantic import BaseModel, Field


class QualityGrade(str, Enum):
    """Harvest quality grade."""

    A = "A"
    B = "B"
    C = "C"
    REJECT = "REJECT"


class HarvestRecord(BaseModel):
    """A single harvest event."""

    id: Optional[int] = None
    grow_id: str
    crop_type: str
    cultivar_name: str
    weight_g: float
    quality: QualityGrade
    harvested_at: datetime
    notes: str = ""
    price_per_kg: float = 0.0


class BoxTemplate(BaseModel):
    """CSA box definition template."""

    name: str
    target_weight_g: float
    crop_types: list[str]


class PackedBox(BaseModel):
    """A packed CSA box."""

    template_name: str
    records: list[HarvestRecord]
    actual_weight_g: float
    shortfall_g: float


class RevenueReport(BaseModel):
    """Revenue summary for a period."""

    period_start: datetime
    period_end: datetime
    total_weight_g: float
    total_revenue: float
    records_count: int
    by_crop: dict[str, float]
    by_quality: dict[str, float]


class CostRecord(BaseModel):
    """A recorded operational cost."""

    grow_id: str
    category: str
    amount: float
    recorded_at: datetime
    notes: str = ""


class ROIReport(BaseModel):
    """Return on investment report for a grow."""

    grow_id: str
    period_start: Optional[datetime] = None
    period_end: Optional[datetime] = None
    total_revenue: float
    total_cost: float
    net_profit: float
    roi_percent: float
