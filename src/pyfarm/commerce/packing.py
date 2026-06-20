"""CSA box packing logic using greedy FIFO bin-packing."""

from __future__ import annotations

from pyfarm.commerce.models import BoxTemplate, HarvestRecord, PackedBox


def pack_boxes(
    template: BoxTemplate,
    records: list[HarvestRecord],
    box_count: int,
) -> list[PackedBox]:
    """Pack harvest records into CSA boxes using a greedy FIFO strategy.

    Records are sorted by harvested_at ascending (oldest first) and allocated
    to boxes in order until each box reaches target_weight_g or harvest runs out.

    Args:
        template: Box template with target_weight_g and crop_types.
        records: Available harvest records (may contain any crop type).
        box_count: Number of boxes to pack.

    Returns:
        List of PackedBox instances, one per requested box. Boxes that cannot
        be fully filled will have shortfall_g > 0.
    """
    # Filter to only eligible crop types and sort FIFO
    eligible = sorted(
        [r for r in records if r.crop_type in template.crop_types],
        key=lambda r: r.harvested_at,
    )

    # We work through the eligible records sequentially using an index
    record_idx = 0
    # Track partial consumption of a record across boxes
    remaining: dict[int, float] = {}  # index -> remaining weight_g

    boxes: list[PackedBox] = []

    for _ in range(box_count):
        box_records: list[HarvestRecord] = []
        box_weight = 0.0
        capacity = template.target_weight_g

        while record_idx < len(eligible) and box_weight < capacity:
            rec = eligible[record_idx]
            avail = remaining.get(record_idx, rec.weight_g)
            need = capacity - box_weight

            if avail <= need:
                # Use the whole (remaining) record
                box_records.append(rec)
                box_weight += avail
                remaining.pop(record_idx, None)
                record_idx += 1
            else:
                # Partially consume this record
                box_records.append(rec)
                box_weight += need
                remaining[record_idx] = avail - need
                break  # box is full

        shortfall = max(0.0, template.target_weight_g - box_weight)
        boxes.append(
            PackedBox(
                template_name=template.name,
                records=box_records,
                actual_weight_g=box_weight,
                shortfall_g=shortfall,
            )
        )

    return boxes
