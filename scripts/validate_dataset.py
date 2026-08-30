"""Validate the versioned synthetic dataset before any training run."""
from __future__ import annotations

import json
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DATA_PATH = ROOT / "data" / "annotations" / "demo_inspections.json"
SPLITS_PATH = ROOT / "data" / "annotations" / "splits.json"
ALLOWED_LABELS = {
    "evacuation_obstruction",
    "fire_facility_obstruction",
    "electrical_risk",
    "flammable_storage",
    "unknown",
}


def main() -> None:
    records = json.loads(DATA_PATH.read_text(encoding="utf-8"))
    split_config = json.loads(SPLITS_PATH.read_text(encoding="utf-8"))
    record_ids = [record["id"] for record in records]
    assert len(record_ids) == len(set(record_ids)), "样例 ID 不可重复"
    assert all(record.get("data_origin") == "synthetic" for record in records), "演示集必须标记 synthetic"
    labels = Counter(label for record in records for label in record["labels"])
    assert set(labels) <= ALLOWED_LABELS, "出现未注册标签"

    split_ids = [sample_id for ids in split_config["splits"].values() for sample_id in ids]
    assert len(split_ids) == len(set(split_ids)), "样例不可同时进入多个数据划分"
    assert set(split_ids) == set(record_ids), "数据划分必须覆盖全部样例且不能引用未知 ID"
    print(json.dumps({
        "dataset_version": split_config["dataset_version"],
        "records": len(records),
        "splits": {name: len(ids) for name, ids in split_config["splits"].items()},
        "label_distribution": labels,
        "validation": "passed",
    }, ensure_ascii=False, default=dict))


if __name__ == "__main__":
    main()
