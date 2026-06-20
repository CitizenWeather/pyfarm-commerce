# pyfarm-commerce

Harvest logging, yield tracking, and revenue calculations for the pyfarm ecosystem.

## Overview

`pyfarm-commerce` is a Python library (no HTTP service) that handles the business logic
of a small farm operation: recording harvests, analysing yield trends, packing CSA boxes,
and computing revenue and ROI.

It is part of the `pyfarm.*` namespace package family:

- **pyfarm-core** — shared base models and protocols
- **pyfarm-storage** — persistence backends (SQLite, Postgres)
- **pyfarm-crops** — cultivar and crop-type definitions
- **pyfarm-commerce** — this package

## Installation

```bash
pip install pyfarm-commerce
```

For development:

```bash
pip install -e ".[dev]"
```

## Modules

### `pyfarm.commerce.models`

Pydantic v2 models:

| Model | Description |
|---|---|
| `QualityGrade` | Enum: A, B, C, REJECT |
| `HarvestRecord` | Single harvest event with weight, quality, price |
| `BoxTemplate` | CSA box definition (name, target weight, crop types) |
| `PackedBox` | A filled box with records, actual weight, and shortfall |
| `RevenueReport` | Period revenue summary broken down by crop and quality |
| `CostRecord` | An operational cost entry |
| `ROIReport` | ROI calculation for a grow period |

### `pyfarm.commerce.calculator`

Pure functions — no I/O, no side effects:

```python
from pyfarm.commerce import calculator

revenue = calculator.compute_revenue(records)
yield_sqft = calculator.compute_yield_per_sqft(records, sqft=10.0)
roi = calculator.compute_roi(revenue=500.0, cost=200.0, grow_id="grow-1")
dist = calculator.quality_distribution(records)  # {"A": 60.0, "B": 30.0, ...}
trend = calculator.yield_trend(records, bucket="day")
# [{"date": "2024-01-15", "weight_g": 1200.0, "revenue": 12.0}, ...]
```

### `pyfarm.commerce.packing`

Greedy FIFO CSA box packing:

```python
from pyfarm.commerce.models import BoxTemplate
from pyfarm.commerce.packing import pack_boxes

template = BoxTemplate(name="Weekly Box", target_weight_g=1000.0, crop_types=["mushroom"])
boxes = pack_boxes(template, harvest_records, box_count=5)
for box in boxes:
    print(f"packed {box.actual_weight_g}g, shortfall {box.shortfall_g}g")
```

Records are sorted by `harvested_at` ascending (oldest first / FIFO) and are split
across boxes as needed to reach `target_weight_g`.

### `pyfarm.commerce.store`

Async store backed by any `StorageBackend`:

```python
from pyfarm.commerce.store import HarvestStore

store = HarvestStore(storage=my_backend)

# Persist a harvest
saved = await store.record_harvest(record)
print(saved.id)  # auto-assigned integer

# Query
records = await store.get_harvests("grow-1", start=start_dt, end=end_dt)

# Revenue report
report = await store.revenue_report("grow-1", start=start_dt, end=end_dt)
print(report.total_revenue)
```

## Running Tests

```bash
pytest
```

## Architecture Notes

- `HarvestRecord.id` is `Optional[int] = None` and is assigned by `HarvestStore`
  after insert using an in-memory counter.
- `price_per_kg` defaults to `0.0` — farms can leave it blank if not selling commercially.
- All `datetime` fields are expected in UTC.
- src-layout: `src/pyfarm/commerce/` with `src/pyfarm/__init__.py` as a namespace stub.
