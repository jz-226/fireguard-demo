from app.decision import recommend
from app.nlp import analyze
from app.schemas import RiskLevel


def test_unknown_finding_is_not_auto_approved():
    finding = analyze("现场情况描述不完整")[0]
    recommendation = recommend(finding, "现场情况描述不完整")
    assert recommendation.risk_level == RiskLevel.REVIEW
    assert recommendation.requires_human_review is True


def test_electrical_risk_has_safe_action_boundary():
    finding = analyze("地下车库配电箱发现私拉乱接")[0]
    recommendation = recommend(finding, "地下车库配电箱发现私拉乱接")
    assert recommendation.risk_level == RiskLevel.P1
    assert "不得由系统远程操作设备" in recommendation.suggested_action


def test_broken_extinguisher_recommends_replacement_or_repair():
    finding = analyze("一楼灭火器坏了")[0]
    recommendation = recommend(finding, "一楼灭火器坏了")
    assert finding.hazard_type == "fire_facility_failure"
    assert "更换合格器材或安排维修" in recommendation.suggested_action
