from __future__ import annotations

from app.retrieval import search
from app.schemas import Finding, Recommendation, RiskLevel

POLICIES: dict[str, tuple[RiskLevel, str, str]] = {
    "evacuation_obstruction": (RiskLevel.P1, "疏散路径受阻需要优先核实", "立即清理通道并由审核人员复核出口可用性。"),
    "fire_facility_obstruction": (RiskLevel.P2, "消防设施取用受影响", "清除遮挡，检查设施可见性和可达性，并记录复核结果。"),
    "fire_facility_failure": (RiskLevel.P2, "消防器材存在损坏或失效描述，需由人员现场确认", "对异常器材作停用标识；由人员现场确认后，更换合格器材或安排维修，并在复查合格后恢复使用。"),
    "electrical_risk": (RiskLevel.P1, "文本包含电气风险描述", "停止非必要用电，通知具备资质的人员现场检查；不得由系统远程操作设备。"),
    "flammable_storage": (RiskLevel.P2, "可燃物储存描述需要现场核实", "核实堆放位置与周边火源，按现场管理要求整理并复查。"),
    "hot_work_risk": (RiskLevel.P1, "动火作业描述需要优先现场核实", "按企业动火管理制度核实作业审批、现场监护和周边条件；信息不全时暂停进入下一步并提交人工确认。"),
    "charging_risk": (RiskLevel.P2, "充电管理描述需要现场核实", "记录充电位置和异常情况，按单位管理制度由人员核实并处理；不得由系统远程切断或操作设备。"),
    "gas_risk": (RiskLevel.P1, "燃气使用异常描述需要优先人工处置", "立即升级具备资质的现场人员核实，按单位应急流程处理；系统不提供远程操作、维修或排险指令。"),
    "control_room_duty": (RiskLevel.P2, "消防控制室和值班管理描述需要人工核实", "核对值班、交接和记录情况，补充事实后由消防安全管理人员审核。"),
    "training_drill_gap": (RiskLevel.P3, "培训或演练管理描述需要纳入改进计划", "记录缺口、责任人和计划时间，由管理人员确认后跟踪完成情况。"),
    "unknown": (RiskLevel.REVIEW, "现有文本不足以可靠分级", "补充现场照片、具体位置和设备状态后，由人工判定。"),
}


def recommend(finding: Finding, original_text: str, document_set: list[dict] | None = None) -> Recommendation:
    risk, rationale, action = POLICIES[finding.hazard_type]
    citations = search(f"{finding.evidence_span} {original_text}", document_set=document_set)
    if not citations:
        risk = RiskLevel.REVIEW
        rationale = f"{rationale}；未检索到足够的演示知识库依据"
        action = "提交人工审核，不生成确定性整改结论。"
    return Recommendation(
        risk_level=risk,
        rationale=rationale,
        suggested_action=action,
        citations=citations,
        requires_human_review=True,
    )
