"""Tests for pyfarm-commerce: calculator, packing, and store."""

from __future__ import annotations

import json
from datetime import datetime, timezone
from typing import Any
from unittest.mock import AsyncMock, MagicMock

import pytest

from pyfarm.commerce.calculator import (
    compute_revenue,
    compute_roi,
    compute_yield_per_sqft,
    quality_distribution,
    yield_trend,
)
from pyfarm.commerce.models import (
    BoxTemplate,
    HarvestRecord,
    QualityGrade,
)
from pyfarm.commerce.packing import pack_boxes
from pyfarm.commerce.store import HarvestStore


# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------

def make_record(
    grow_id: str = "grow-1",
    crop_type: str = "mushroom",
    cultivar_name: str = "Oyster",
    weight_g: float = 500.0,
    quality: QualityGrade = QualityGrade.A,
    harvested_at: datetime | None = None,
    price_per_kg: float = 10.0,
) -> HarvestRecord:
    if harvested_at is None:
        harvested_at = datetime(2024, 1, 15, 10, 0, tzinfo=timezone.utc)
    return HarvestRecord(
        grow_id=grow_id,
        crop_type=crop_type,
        cultivar_name=cultivar_name,
        weight_g=weight_g,
        quality=quality,
        harvested_at=harvested_at,
        price_per_kg=price_per_kg,
    )


# ---------------------------------------------------------------------------
# compute_revenue
# ---------------------------------------------------------------------------

class TestComputeRevenue:
    def test_correct_total_from_three_records(self):
        records = [
            make_record(weight_g=1000.0, price_per_kg=10.0),   # $10
            make_record(weight_g=500.0, price_per_kg=20.0),    # $10
            make_record(weight_g=2000.0, price_per_kg=5.0),    # $10
        ]
        assert compute_revenue(records) == pytest.approx(30.0)

    def test_zero_price_yields_zero_revenue(self):
        records = [make_record(weight_g=1000.0, price_per_kg=0.0)]
        assert compute_revenue(records) == 0.0

    def test_empty_list(self):
        assert compute_revenue([]) == 0.0

    def test_mixed_prices(self):
        records = [
            make_record(weight_g=500.0, price_per_kg=8.0),   # $4.00
            make_record(weight_g=250.0, price_per_kg=12.0),  # $3.00
        ]
        assert compute_revenue(records) == pytest.approx(7.0)


# ---------------------------------------------------------------------------
# compute_yield_per_sqft
# ---------------------------------------------------------------------------

class TestComputeYieldPerSqft:
    def test_division_correct(self):
        records = [
            make_record(weight_g=1000.0),
            make_record(weight_g=500.0),
        ]
        result = compute_yield_per_sqft(records, sqft=10.0)
        assert result == pytest.approx(150.0)  # 1500g / 10 sqft

    def test_single_record(self):
        records = [make_record(weight_g=200.0)]
        assert compute_yield_per_sqft(records, sqft=4.0) == pytest.approx(50.0)

    def test_raises_on_zero_sqft(self):
        with pytest.raises(ValueError):
            compute_yield_per_sqft([make_record()], sqft=0.0)

    def test_raises_on_negative_sqft(self):
        with pytest.raises(ValueError):
            compute_yield_per_sqft([make_record()], sqft=-5.0)


# ---------------------------------------------------------------------------
# quality_distribution
# ---------------------------------------------------------------------------

class TestQualityDistribution:
    def test_percentages_sum_to_100(self):
        records = [
            make_record(weight_g=600.0, quality=QualityGrade.A),
            make_record(weight_g=300.0, quality=QualityGrade.B),
            make_record(weight_g=100.0, quality=QualityGrade.C),
        ]
        dist = quality_distribution(records)
        assert sum(dist.values()) == pytest.approx(100.0)

    def test_single_grade_is_100_percent(self):
        records = [make_record(weight_g=500.0, quality=QualityGrade.A)]
        dist = quality_distribution(records)
        assert dist == {"A": pytest.approx(100.0)}

    def test_correct_proportions(self):
        records = [
            make_record(weight_g=500.0, quality=QualityGrade.A),
            make_record(weight_g=500.0, quality=QualityGrade.B),
        ]
        dist = quality_distribution(records)
        assert dist["A"] == pytest.approx(50.0)
        assert dist["B"] == pytest.approx(50.0)

    def test_empty_returns_empty_dict(self):
        assert quality_distribution([]) == {}

    def test_reject_grade_included(self):
        records = [
            make_record(weight_g=800.0, quality=QualityGrade.A),
            make_record(weight_g=200.0, quality=QualityGrade.REJECT),
        ]
        dist = quality_distribution(records)
        assert dist["REJECT"] == pytest.approx(20.0)
        assert dist["A"] == pytest.approx(80.0)


# ---------------------------------------------------------------------------
# yield_trend
# ---------------------------------------------------------------------------

class TestYieldTrend:
    def test_groups_by_day(self):
        records = [
            make_record(
                weight_g=400.0,
                price_per_kg=10.0,
                harvested_at=datetime(2024, 1, 10, 8, 0, tzinfo=timezone.utc),
            ),
            make_record(
                weight_g=600.0,
                price_per_kg=10.0,
                harvested_at=datetime(2024, 1, 10, 14, 0, tzinfo=timezone.utc),
            ),
            make_record(
                weight_g=300.0,
                price_per_kg=20.0,
                harvested_at=datetime(2024, 1, 11, 9, 0, tzinfo=timezone.utc),
            ),
        ]
        trend = yield_trend(records, bucket="day")
        assert len(trend) == 2
        assert trend[0]["date"] == "2024-01-10"
        assert trend[0]["weight_g"] == pytest.approx(1000.0)
        assert trend[0]["revenue"] == pytest.approx(10.0)
        assert trend[1]["date"] == "2024-01-11"
        assert trend[1]["weight_g"] == pytest.approx(300.0)
        assert trend[1]["revenue"] == pytest.approx(6.0)

    def test_groups_by_week(self):
        records = [
            make_record(
                weight_g=200.0,
                harvested_at=datetime(2024, 1, 8, tzinfo=timezone.utc),  # week 2
            ),
            make_record(
                weight_g=300.0,
                harvested_at=datetime(2024, 1, 15, tzinfo=timezone.utc),  # week 3
            ),
        ]
        trend = yield_trend(records, bucket="week")
        assert len(trend) == 2

    def test_sorted_ascending(self):
        records = [
            make_record(harvested_at=datetime(2024, 3, 1, tzinfo=timezone.utc)),
            make_record(harvested_at=datetime(2024, 1, 1, tzinfo=timezone.utc)),
            make_record(harvested_at=datetime(2024, 2, 1, tzinfo=timezone.utc)),
        ]
        trend = yield_trend(records)
        dates = [t["date"] for t in trend]
        assert dates == sorted(dates)

    def test_invalid_bucket_raises(self):
        with pytest.raises(ValueError):
            yield_trend([make_record()], bucket="month")

    def test_empty_returns_empty_list(self):
        assert yield_trend([]) == []


# ---------------------------------------------------------------------------
# pack_boxes
# ---------------------------------------------------------------------------

class TestPackBoxes:
    def _make_template(self, target_weight_g: float = 1000.0) -> BoxTemplate:
        return BoxTemplate(
            name="Weekly Veg Box",
            target_weight_g=target_weight_g,
            crop_types=["mushroom"],
        )

    def test_fills_single_box_exactly(self):
        template = self._make_template(target_weight_g=1000.0)
        records = [make_record(weight_g=1000.0)]
        boxes = pack_boxes(template, records, box_count=1)
        assert len(boxes) == 1
        assert boxes[0].actual_weight_g == pytest.approx(1000.0)
        assert boxes[0].shortfall_g == pytest.approx(0.0)

    def test_fills_boxes_in_fifo_order(self):
        template = self._make_template(target_weight_g=500.0)
        early = make_record(
            weight_g=500.0,
            harvested_at=datetime(2024, 1, 1, tzinfo=timezone.utc),
        )
        late = make_record(
            weight_g=500.0,
            harvested_at=datetime(2024, 1, 5, tzinfo=timezone.utc),
        )
        boxes = pack_boxes(template, [late, early], box_count=2)
        assert len(boxes) == 2
        # First box should contain the earliest record
        assert boxes[0].records[0].harvested_at == early.harvested_at
        assert boxes[1].records[0].harvested_at == late.harvested_at

    def test_shortfall_when_not_enough_harvest(self):
        template = self._make_template(target_weight_g=1000.0)
        records = [make_record(weight_g=600.0)]
        boxes = pack_boxes(template, records, box_count=1)
        assert boxes[0].shortfall_g == pytest.approx(400.0)
        assert boxes[0].actual_weight_g == pytest.approx(600.0)

    def test_second_box_has_shortfall_when_harvest_exhausted(self):
        template = self._make_template(target_weight_g=1000.0)
        records = [make_record(weight_g=1500.0)]
        boxes = pack_boxes(template, records, box_count=2)
        assert boxes[0].actual_weight_g == pytest.approx(1000.0)
        assert boxes[0].shortfall_g == pytest.approx(0.0)
        assert boxes[1].actual_weight_g == pytest.approx(500.0)
        assert boxes[1].shortfall_g == pytest.approx(500.0)

    def test_filters_ineligible_crop_types(self):
        template = BoxTemplate(
            name="Mushroom Box",
            target_weight_g=500.0,
            crop_types=["mushroom"],
        )
        records = [
            make_record(crop_type="mushroom", weight_g=300.0),
            make_record(crop_type="microgreen", weight_g=1000.0),  # should be ignored
        ]
        boxes = pack_boxes(template, records, box_count=1)
        assert boxes[0].actual_weight_g == pytest.approx(300.0)
        assert boxes[0].shortfall_g == pytest.approx(200.0)

    def test_empty_records_all_shortfall(self):
        template = self._make_template(target_weight_g=500.0)
        boxes = pack_boxes(template, [], box_count=2)
        assert all(b.shortfall_g == pytest.approx(500.0) for b in boxes)
        assert all(b.actual_weight_g == 0.0 for b in boxes)


# ---------------------------------------------------------------------------
# HarvestStore
# ---------------------------------------------------------------------------

class TestHarvestStore:
    def _make_mock_storage(self, events: list[dict] | None = None) -> MagicMock:
        storage = MagicMock()
        storage.insert_event = AsyncMock(return_value=None)
        storage.get_events = AsyncMock(return_value=events or [])
        return storage

    @pytest.mark.asyncio
    async def test_record_harvest_inserts_event(self):
        storage = self._make_mock_storage()
        store = HarvestStore(storage)
        record = make_record()

        result = await store.record_harvest(record)

        storage.insert_event.assert_called_once()
        call_kwargs = storage.insert_event.call_args
        # Verify event_type is "harvest"
        assert call_kwargs.kwargs.get("event_type") == "harvest" or (
            call_kwargs.args and call_kwargs.args[0] == "harvest"
        )

    @pytest.mark.asyncio
    async def test_record_harvest_assigns_id(self):
        storage = self._make_mock_storage()
        store = HarvestStore(storage)
        record = make_record()

        result = await store.record_harvest(record)
        assert result.id == 1

        result2 = await store.record_harvest(make_record())
        assert result2.id == 2

    @pytest.mark.asyncio
    async def test_record_harvest_event_contains_correct_fields(self):
        storage = self._make_mock_storage()
        store = HarvestStore(storage)
        record = make_record(grow_id="grow-42", cultivar_name="Lion's Mane", weight_g=750.0)

        await store.record_harvest(record)

        call_kwargs = storage.insert_event.call_args.kwargs
        assert call_kwargs["event_type"] == "harvest"
        assert call_kwargs["event_kind"] == "grow-42"
        assert "Lion's Mane" in call_kwargs["message"]
        data = call_kwargs["data"]
        assert data["weight_g"] == 750.0
        assert data["grow_id"] == "grow-42"

    @pytest.mark.asyncio
    async def test_revenue_report_calculates_correct_revenue(self):
        record1 = make_record(weight_g=1000.0, price_per_kg=10.0, grow_id="grow-1")
        record2 = make_record(weight_g=500.0, price_per_kg=20.0, grow_id="grow-1")

        # Simulate what storage returns: list of event dicts with data payload
        events = [
            {"event_type": "harvest", "data": record1.model_dump(mode="json")},
            {"event_type": "harvest", "data": record2.model_dump(mode="json")},
        ]
        storage = self._make_mock_storage(events=events)
        store = HarvestStore(storage)

        start = datetime(2024, 1, 1, tzinfo=timezone.utc)
        end = datetime(2024, 12, 31, tzinfo=timezone.utc)

        report = await store.revenue_report("grow-1", start, end)

        # 1000g * $10/kg + 500g * $20/kg = $10 + $10 = $20
        assert report.total_revenue == pytest.approx(20.0)
        assert report.total_weight_g == pytest.approx(1500.0)
        assert report.records_count == 2

    @pytest.mark.asyncio
    async def test_revenue_report_empty_when_no_events(self):
        storage = self._make_mock_storage(events=[])
        store = HarvestStore(storage)

        start = datetime(2024, 1, 1, tzinfo=timezone.utc)
        end = datetime(2024, 12, 31, tzinfo=timezone.utc)

        report = await store.revenue_report("grow-1", start, end)

        assert report.total_revenue == 0.0
        assert report.records_count == 0

    @pytest.mark.asyncio
    async def test_revenue_report_by_crop_breakdown(self):
        rec_mushroom = make_record(
            crop_type="mushroom", weight_g=1000.0, price_per_kg=10.0
        )
        rec_microgreen = HarvestRecord(
            grow_id="grow-1",
            crop_type="microgreen",
            cultivar_name="Pea Shoots",
            weight_g=500.0,
            quality=QualityGrade.A,
            harvested_at=datetime(2024, 1, 15, tzinfo=timezone.utc),
            price_per_kg=20.0,
        )
        events = [
            {"event_type": "harvest", "data": rec_mushroom.model_dump(mode="json")},
            {"event_type": "harvest", "data": rec_microgreen.model_dump(mode="json")},
        ]
        storage = self._make_mock_storage(events=events)
        store = HarvestStore(storage)

        start = datetime(2024, 1, 1, tzinfo=timezone.utc)
        end = datetime(2024, 12, 31, tzinfo=timezone.utc)

        report = await store.revenue_report("grow-1", start, end)

        assert report.by_crop["mushroom"] == pytest.approx(10.0)
        assert report.by_crop["microgreen"] == pytest.approx(10.0)
