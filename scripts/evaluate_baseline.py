from __future__ import annotations

import json
from pathlib import Path

from app.nlp import analyze

path = Path(__file__).resolve().parents[1] / "data" / "annotations" / "demo_inspections.json"
samples = json.loads(path.read_text(encoding="utf-8"))
correct = total = 0
for sample in samples:
    expected = set(sample["labels"])
    predicted = {finding.hazard_type for finding in analyze(sample["text"])}
    correct += len(expected & predicted)
    total += len(expected)
print(json.dumps({"dataset": "synthetic-demo-v0.1", "label_recall": round(correct / total, 3), "samples": len(samples), "warning": "Synthetic fixture result only; not a real-world accuracy claim."}, ensure_ascii=False))

