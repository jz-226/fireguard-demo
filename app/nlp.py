"""Deterministic offline NLP baseline.

This baseline is deliberately transparent.  It is a runnable reference for
the API and evaluation pipeline, not a claim of production-grade fire-domain
NLP accuracy.  Phase 2 can replace this module with a fine-tuned BERT model
without changing the API contract.
"""
from __future__ import annotations

import re

from app.schemas import Finding

MODEL_VERSION = "rules-v0.2"

RULES: dict[str, tuple[tuple[str, ...], str]] = {
    "evacuation_obstruction": (("疏散通道", "安全出口", "楼梯间"), "通道或出口可能受阻"),
    "fire_facility_obstruction": (("消火栓", "灭火器", "报警按钮"), "消防设施可能无法及时取用"),
    "electrical_risk": (("私拉乱接", "线路老化", "配电箱", "插线板"), "存在电气火灾风险描述"),
    "flammable_storage": (("易燃", "可燃", "纸箱", "油漆"), "存在可燃物储存风险描述"),
    "hot_work_risk": (("动火", "焊接", "切割", "明火", "作业票"), "存在动火作业风险描述"),
    "charging_risk": (("飞线充电", "电动车", "电池", "充电桩"), "存在充电管理风险描述"),
    "gas_risk": (("燃气", "煤气", "燃气味", "燃气泄漏"), "存在燃气使用风险描述"),
    "control_room_duty": (("消防控制室", "交接班", "值班人员"), "存在消防控制室或值班管理描述"),
    "training_drill_gap": (("消防培训", "疏散演练", "逃生演练", "未培训"), "存在消防培训或演练管理描述"),
}

FIRE_FACILITIES = ("灭火器", "消火栓", "报警按钮")
FACILITY_FAILURE_TERMS = ("坏了", "损坏", "失效", "过期", "无压力", "压力不足", "无法使用", "缺失", "空了")

LOCATION_PATTERN = re.compile(
    r"(?:[一二三四五六七八九十\d]+楼(?:[东西南北]侧)?(?:疏散通道|走廊|仓库|车间|配电间)?|"
    r"地下[一二三四五六七八九十\d]+层(?:[东西南北]侧)?(?:疏散通道|走廊|仓库|车间|配电间)?|"
    r"[东西南北]侧(?:疏散通道|走廊|仓库|车间|配电间)?|仓库|车间|走廊|配电间)"
)


def _location(text: str) -> str | None:
    match = LOCATION_PATTERN.search(text)
    return match.group(0).strip("，。；; ") if match else None


def analyze(text: str) -> list[Finding]:
    """Return one transparent finding per matched hazard family."""
    findings: list[Finding] = []
    location = _location(text)
    failed_facility = next((facility for facility in FIRE_FACILITIES if facility in text), None)
    failure_term = next((term for term in FACILITY_FAILURE_TERMS if term in text), None)
    if failed_facility and failure_term:
        findings.append(
            Finding(
                location=location,
                facility=failed_facility,
                hazard_description="消防器材存在损坏、失效或无法使用的描述",
                hazard_type="fire_facility_failure",
                evidence_span=f"{failed_facility}、{failure_term}",
                confidence=0.85,
            )
        )
    for hazard_type, (keywords, description) in RULES.items():
        if hazard_type == "fire_facility_obstruction" and failed_facility and failure_term:
            continue
        matched = [word for word in keywords if word in text]
        if not matched:
            continue
        facility = matched[0] if hazard_type == "fire_facility_obstruction" else None
        evidence = "、".join(matched)
        findings.append(
            Finding(
                location=location,
                facility=facility,
                hazard_description=description,
                hazard_type=hazard_type,
                evidence_span=evidence,
                confidence=min(0.55 + len(matched) * 0.15, 0.9),
            )
        )
    if not findings:
        findings.append(
            Finding(
                location=location,
                hazard_description="文本未覆盖当前演示标签，无法自动判断",
                hazard_type="unknown",
                evidence_span=text,
                confidence=0.2,
                requires_human_review=True,
            )
        )
    return findings
