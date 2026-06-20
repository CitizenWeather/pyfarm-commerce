"""HarvestStore: persists and queries harvest records via StorageBackend."""

from __future__ import annotations

import json
from datetime import datetime, timezone
from typing import TYPE_CHECKING, Any, Protocol

if TYPE_CHECKING:
    try:
        from pyfarm.storage.backend import StorageBackend
    except ImportError:
        StorageBackend = Any  # type: ignore[assignment,misc]


class _StorageBackend(Protocol):
    """Local mirror of StorageBackend protocol for runtime type-checking."""

    async def insert_event(
        self,
        event_type: str,
        event_kind: str,
        message: str,
        timestamp: datetime,
        data: dict[str, Any] | None = None,
    ) -> None: ...

    async def get_events(
        self,
        grow_id: str,
        start_time: datetime,
        end_time: datetime,
        event_kind: str | None = None,
        limit: int | None = None,
    ) -> list[dict[str, Any]]: ...


from pyfarm.commerce.calculator import compute_revenue, quality_distribution
from pyfarm.commerce.models import HarvestRecord, QualityGrade, RevenueReport


class HarvestStore:
    """Persists harvest records and computes revenue reports.

    Uses StorageBackend.insert_event() to store harvest data as JSON
    in the event data field.  grow_id is passed as event_kind so it can
    be queried back via get_events().
    """

    def __init__(self, storage: _StorageBackend) -> None:
        self._storage = storage
        self._counter: int = 0

    async def record_harvest(self, record: HarvestRecord) -> HarvestRecord:
        """Persist a harvest record and return it with an assigned id.

        The record is stored as an event with:
            event_type = "harvest"
            event_kind = record.grow_id
            message    = f"harvest:{record.cultivar_name}"
            data       = JSON-serialised record fields
        """
        self._counter += 1
        record = record.model_copy(update={"id": self._counter})

        await self._storage.insert_event(
            event_type="harvest",
            event_kind=record.grow_id,
            message=f"harvest:{record.cultivar_name}",
            timestamp=record.harvested_at,
            data=record.model_dump(mode="json"),
        )
        return record

    async def get_harvests(
        self, grow_id: str, start: datetime, end: datetime
    ) -> list[HarvestRecord]:
        """Retrieve harvest records for a grow in a time range.

        Queries events with event_kind=grow_id in [start, end] and
        deserialises the data field back into HarvestRecord objects.
        """
        raw_events = await self._storage.get_events(
            grow_id=grow_id,
            start_time=start,
            end_time=end,
            event_kind=grow_id,
        )
        records = []
        for event in raw_events:
            data = event.get("data", {})
            # Support both dict data payload and a string "data" key
            if isinstance(data, str):
                data = json.loads(data)
            # Filter to harvest events only (guard against other event kinds)
            if event.get("event_type") == "harvest":
                records.append(HarvestRecord.model_validate(data))
        return records

    async def revenue_report(
        self, grow_id: str, start: datetime, end: datetime
    ) -> RevenueReport:
        """Build a RevenueReport for a grow over a period."""
        records = await self.get_harvests(grow_id, start, end)

        total_weight_g = sum(r.weight_g for r in records)
        total_revenue = compute_revenue(records)

        # by_crop: revenue per crop_type
        by_crop: dict[str, float] = {}
        for r in records:
            key = r.crop_type
            by_crop[key] = by_crop.get(key, 0.0) + (r.weight_g / 1000.0) * r.price_per_kg

        # by_quality: revenue per quality grade
        by_quality: dict[str, float] = {}
        for r in records:
            key = r.quality.value
            by_quality[key] = by_quality.get(key, 0.0) + (r.weight_g / 1000.0) * r.price_per_kg

        return RevenueReport(
            period_start=start,
            period_end=end,
            total_weight_g=total_weight_g,
            total_revenue=total_revenue,
            records_count=len(records),
            by_crop=by_crop,
            by_quality=by_quality,
        )
