from app.nlp import analyze


def test_extracts_multiple_findings():
    findings = analyze("二楼疏散通道堆放纸箱，消火栓前有遮挡")
    assert {finding.hazard_type for finding in findings} >= {"evacuation_obstruction", "fire_facility_obstruction", "flammable_storage"}


def test_unknown_is_human_review():
    finding = analyze("会议室灯光正常")[0]
    assert finding.hazard_type == "unknown"
    assert finding.requires_human_review is True


def test_broken_extinguisher_is_not_misclassified_as_an_obstruction():
    findings = analyze("一楼灭火器坏了，需要更换")
    assert {finding.hazard_type for finding in findings} == {"fire_facility_failure"}
    assert findings[0].facility == "灭火器"
    assert findings[0].location == "一楼"


def test_hot_work_and_charging_are_supported_enterprise_scenarios():
    assert analyze("车间焊接动火没有看到作业票")[0].hazard_type == "hot_work_risk"
    assert analyze("仓库门口发现飞线充电")[0].hazard_type == "charging_risk"
