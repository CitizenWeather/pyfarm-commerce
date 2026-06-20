"""Pure calculation functions for harvest yield and revenue analytics."""

from __future__ import annotations

from collections import defaultdict
from datetime import datetime, timezone

from pyfarm.commerce.models import HarvestRecord, QualityGrade, ROIReport


def compute_revenue(records: list[HarvestRecord]) -> float:
    """Compute total revenue from a list of harvest records.

    Revenue = sum of (weight_g / 1000) * price_per_kg for each record.
    """
    return sum((r.weight_g / 1000.0) * r.price_per_kg for r in records)


def compute_yield_per_sqft(records: list[HarvestRecord], sqft: float) -> float:
    """Compute total yield (grams) per square foot.

    Args:
        records: Harvest records to sum.
        sqft: Growing area in square feet.

    Returns:
        Grams per square foot.

    Raises:
        ValueError: If sqft is zero or negative.
    """
    if sqft <= 0:
        raise ValueError("sqft must be positive")
    total_g = sum(r.weight_g for r in records)
    return total_g / sqft


def compute_roi(revenue: float, cost: float, grow_id: str = "") -> ROIReport:
    """Compute ROI given revenue and cost.

    Partial report — dates are not set (no date context here).
    """
    net_profit = revenue - cost
    roi_percent = (net_profit / cost * 100.0) if cost != 0 else 0.0
    return ROIReport(
        grow_id=grow_id,
        total_revenue=revenue,
        total_cost=cost,
        net_profit=net_profit,
        roi_percent=roi_percent,
    )


def quality_distribution(records: list[HarvestRecord]) -> dict[str, float]:
    """Compute percentage of total weight by quality grade.

    Returns:
        Mapping of grade name -> percentage of total weight (0–100).
        Empty dict if no records.
    """
    if not records:
        return {}

    total_g = sum(r.weight_g for r in records)
    if total_g == 0:
        return {grade.value: 0.0 for grade in QualityGrade}

    by_grade: dict[str, float] = defaultdict(float)
    for r in records:
        by_grade[r.quality.value] += r.weight_g

    return {grade: (weight / total_g * 100.0) for grade, weight in by_grade.items()}


def _bucket_key(dt: datetime, bucket: str) -> str:
    """Return a string key for grouping a datetime into day or week buckets."""
    if bucket == "week":
        # ISO week: year-Www
        iso = dt.isocalendar()
        return f"{iso.year}-W{iso.week:02d}"
    # Default: day
    return dt.strftime("%Y-%m-%d")


def yield_trend(
    records: list[HarvestRecord], bucket: str = "day"
) -> list[dict]:
    """Group harvest records by day or week and return trend data.

    Args:
        records: Harvest records (any order).
        bucket: Grouping granularity — "day" (default) or "week".

    Returns:
        List of dicts sorted by date ascending, each with keys:
        - date (str): bucket label
        - weight_g (float): total weight in grams
        - revenue (float): total revenue
    """
    if bucket not in ("day", "week"):
        raise ValueError(f"bucket must be 'day' or 'week', got {bucket!r}")

    groups: dict[str, dict] = {}
    for r in records:
        key = _bucket_key(r.harvested_at, bucket)
        if key not in groups:
            groups[key] = {"date": key, "weight_g": 0.0, "revenue": 0.0}
        groups[key]["weight_g"] += r.weight_g
        groups[key]["revenue"] += (r.weight_g / 1000.0) * r.price_per_kg

    return sorted(groups.values(), key=lambda x: x["date"])
