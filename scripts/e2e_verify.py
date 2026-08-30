"""HTTP-level acceptance check for a running FireGuard API."""
from __future__ import annotations

import json
import os
from datetime import date
from uuid import uuid4
from urllib.error import HTTPError
from urllib.parse import urlencode
from urllib.request import Request, urlopen

from app.db import connection

BASE_URL = os.getenv("API_BASE_URL", "http://127.0.0.1:8000").rstrip("/")
TOKEN = ""


def request(method: str, path: str, payload: dict | None = None) -> tuple[int, object]:
    body = json.dumps(payload, ensure_ascii=False).encode("utf-8") if payload else None
    headers = {"Content-Type": "application/json; charset=utf-8"} if body else {}
    if TOKEN:
        headers["Authorization"] = f"Bearer {TOKEN}"
    req = Request(f"{BASE_URL}{path}", data=body, headers=headers, method=method)
    try:
        with urlopen(req, timeout=10) as response:
            return response.status, json.loads(response.read().decode("utf-8"))
    except HTTPError as error:
        return error.code, json.loads(error.read().decode("utf-8"))


def login(username: str) -> None:
    global TOKEN
    status, response = request("POST", "/api/auth/login", {"username": username, "password": "demo123"})
    assert status == 200
    TOKEN = response["token"]


def main() -> None:
    text = "地下车库配电箱附近发现私拉乱接插线板。"
    ai_question = f"验收专用知识缺口-{uuid4().hex}"
    login("reporter")
    status, health = request("GET", "/health")
    assert status == 200 and health["status"] == "ok"
    status, analysis = request("POST", "/api/inspections/analyze", {"text": text})
    assert status == 200 and analysis["findings"] and analysis["recommendations"]
    status, work_order = request("POST", "/api/work-orders", {
        "inspection_text": text, "finding": analysis["findings"][0], "recommendation": analysis["recommendations"][0],
    })
    assert status == 201 and work_order["status"] == "draft"
    status, supplement_order = request("POST", "/api/work-orders", {
        "inspection_text": "一楼有个消防问题", "finding": analysis["findings"][0], "recommendation": analysis["recommendations"][0],
    })
    assert status == 201
    assert supplement_order["id"] != work_order["id"]  # 未闭环任务不阻塞同一巡检员继续建单
    status, blocked_review = request("POST", f"/api/work-orders/{work_order['id']}/review", {"reviewer": "巡检员", "decision": "approved", "note": "不应允许"})
    assert status == 403
    login("manager")
    status, invalid_review = request("POST", f"/api/work-orders/{work_order['id']}/review", {
        "reviewer": "验收审核员", "decision": "auto-approved", "note": "应被拒绝",
    })
    assert status == 400 and "approved" in invalid_review["detail"]
    status, approved = request("POST", f"/api/work-orders/{work_order['id']}/review", {
        "reviewer": "验收审核员", "decision": "approved", "note": "接口验收通过",
    })
    assert status == 200 and approved["status"] == "approved"
    status, need_info = request("POST", f"/api/work-orders/{supplement_order['id']}/review", {"decision": "needs_info", "note": "请补充位置和器材状态"})
    assert status == 200 and need_info["status"] == "needs_info"
    status, assigned = request("POST", f"/api/work-orders/{work_order['id']}/assign", {"rectifier_username": "rectifier", "inspector_username": "inspector"})
    assert status == 200 and assigned["rectifier"] == "整改负责人（演示）"
    login("leader")
    status, blocked_create = request("POST", "/api/work-orders", {"inspection_text": text, "finding": analysis["findings"][0], "recommendation": analysis["recommendations"][0]})
    assert status == 403
    status, logs = request("GET", f"/api/work-orders/{work_order['id']}/audit-logs")
    assert status == 200 and [item["action"] for item in logs] == ["created", "approved", "assigned"]
    login("rectifier")
    status, blocked_reinspect = request("POST", f"/api/work-orders/{work_order['id']}/reinspect", {"actor": "整改负责人", "note": "不应允许", "passed": True})
    assert status == 403
    status, started = request("POST", f"/api/work-orders/{work_order['id']}/start", {
        "actor": "整改负责人", "note": "已安排现场处理",
    })
    assert status == 200 and started["status"] == "in_progress"
    status, completed = request("POST", f"/api/work-orders/{work_order['id']}/complete", {
        "actor": "整改负责人", "note": "已拆除私拉插线板并完成现场整理",
    })
    assert status == 200 and completed["status"] == "rectified"
    login("reporter")
    status, supplemented = request("POST", f"/api/work-orders/{supplement_order['id']}/supplement", {"text": "一楼东侧灭火器压力不足，需要更换"})
    assert status == 200 and supplemented["status"] == "draft"
    login("inspector")
    status, closed = request("POST", f"/api/work-orders/{work_order['id']}/reinspect", {
        "actor": "复查人员", "note": "复查合格", "passed": True,
    })
    assert status == 200 and closed["status"] == "closed"
    status, inspector_library = request("GET", "/api/knowledge/documents")
    assert status == 200 and inspector_library
    status, final_logs = request("GET", f"/api/work-orders/{work_order['id']}/audit-logs")
    assert status == 200 and [item["action"] for item in final_logs] == ["created", "approved", "assigned", "rectification_started", "rectification_completed", "reinspection_passed"]
    login("leader")
    status, leader_library = request("GET", "/api/knowledge/documents")
    assert status == 200 and leader_library
    status, keyword_orders = request("GET", "/api/work-orders?" + urlencode({"keyword": "配电箱"}))
    assert status == 200 and work_order["id"] in {item["id"] for item in keyword_orders}
    status, dated_orders = request("GET", "/api/work-orders?" + urlencode({"task_date": date.today().isoformat()}))
    assert status == 200 and work_order["id"] in {item["id"] for item in dated_orders}
    status, closed_orders = request("GET", "/api/work-orders?" + urlencode({"status": "closed"}))
    assert status == 200 and work_order["id"] in {item["id"] for item in closed_orders}
    export_request = Request(f"{BASE_URL}/api/work-orders/export.csv?" + urlencode({"status": "closed"}), headers={"Authorization": f"Bearer {TOKEN}"})
    with urlopen(export_request, timeout=10) as response:
        export_text = response.read().decode("utf-8-sig")
        assert response.status == 200 and "任务编号" in export_text and "配电箱" in export_text
    status, knowledge = request("GET", "/api/knowledge/search?" + urlencode({"q": "配电箱私拉乱接"}))
    assert status == 200 and knowledge["citations"]

    login("reporter")
    status, reporter_library = request("GET", "/api/knowledge/documents")
    assert status == 200 and reporter_library
    status, blocked_knowledge_write = request("POST", "/api/knowledge", {
        "title": "不应允许巡检员新增", "section": "验收", "content": "这条内容不应被巡检员写入知识库。", "keywords": ["验收"],
    })
    assert status == 403
    status, ai_fallback = request("POST", "/api/knowledge/ai-drafts", {"question": ai_question})
    assert status == 201 and ai_fallback["status"] in {"pending", "manual_review", "knowledge_exists"}
    login("manager")
    status, pending_drafts = request("GET", "/api/knowledge/ai-drafts")
    assert status == 200 and isinstance(pending_drafts, list)
    status, pending_count = request("GET", "/api/knowledge/pending-count")
    assert status == 200 and pending_count["count"] >= 1
    status, manager_draft_request = request("POST", "/api/knowledge/ai-drafts", {"question": ai_question})
    assert status == 201 and manager_draft_request["status"] in {"pending", "manual_review", "knowledge_exists"}
    status, gaps = request("GET", "/api/knowledge/gaps")
    assert status == 200 and sum(item["question"] == ai_question for item in gaps) == 1
    with connection() as conn, conn.cursor() as cursor:
        cursor.execute("""INSERT INTO ai_knowledge_drafts (question, draft, requester_id, status, reviewer_id, review_note, reviewed_at)
            VALUES (%s,%s::jsonb,1,'rejected',2,'内容不适用于本单位',now()) RETURNING id""", (
            "验收用 AI 驳回草稿", json.dumps({"title": "验收草稿", "section": "验收", "keywords": ["验收"], "content": "仅用于接口验收的草稿内容。", "confidence": 0.2, "limitations": "演示"}, ensure_ascii=False),
        ))
        rejected_draft_id = cursor.fetchone()[0]
        conn.commit()
    status, reviewed_drafts = request("GET", "/api/knowledge/ai-drafts?status=reviewed")
    assert status == 200 and rejected_draft_id in {item["id"] for item in reviewed_drafts}
    status, restored = request("POST", f"/api/knowledge/ai-drafts/{rejected_draft_id}/restore", {})
    assert status == 200 and restored["status"] == "pending"
    status, rejected_again = request("POST", f"/api/knowledge/ai-drafts/{rejected_draft_id}/review", {"decision": "rejected", "note": "验收结束"})
    assert status == 200 and rejected_again["status"] == "rejected"
    status, deleted_draft = request("DELETE", f"/api/knowledge/ai-drafts/{rejected_draft_id}")
    assert status == 200 and deleted_draft["id"] == rejected_draft_id

    status, created_knowledge = request("POST", "/api/knowledge", {
        "title": "库房转角灭火器巡检卡", "section": "器材巡检",
        "content": "库房转角的灭火器应保持可见、可取用；巡检时记录封签和压力状态，并由人员现场确认。",
        "keywords": ["库房转角", "灭火器巡检", "封签"],
    })
    assert status == 201 and created_knowledge["id"].startswith("custom-")
    status, answer = request("GET", "/api/knowledge/ask?" + urlencode({"q": "库房转角灭火器怎么巡检？"}))
    assert status == 200 and "库房转角的灭火器" in answer["answer"] and answer["citations"]
    with connection() as conn, conn.cursor() as cursor:
        cursor.execute("DELETE FROM audit_logs WHERE work_order_id IN (%s, %s)", (work_order["id"], supplement_order["id"]))
        cursor.execute("DELETE FROM work_orders WHERE id IN (%s, %s)", (work_order["id"], supplement_order["id"]))
        cursor.execute("DELETE FROM knowledge_documents WHERE id = %s", (created_knowledge["id"],))
        cursor.execute("DELETE FROM ai_knowledge_drafts WHERE question = %s", (ai_question,))
        cursor.execute("DELETE FROM ai_knowledge_drafts WHERE question = %s", ("验收用 AI 驳回草稿",))
        cursor.execute("DELETE FROM knowledge_gaps WHERE question = %s", (ai_question,))
        conn.commit()
    print(json.dumps({"e2e": "passed", "audit_actions": [item["action"] for item in final_logs], "parallel_inspections": "passed", "task_filters": "passed", "rectification_loop": "passed", "supplement_loop": "passed", "ledger_export": "passed", "role_permissions": "passed", "test_artifacts_cleaned": True}, ensure_ascii=False))


if __name__ == "__main__":
    main()
