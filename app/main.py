from __future__ import annotations

import json
import os
import time
import csv
import logging
from uuid import uuid4
from io import StringIO
from contextlib import asynccontextmanager
from datetime import date
from pathlib import Path

from fastapi import Depends, FastAPI, File, HTTPException, UploadFile
from fastapi.responses import FileResponse, Response
from pydantic import BaseModel

from app.auth import _auth_secret, current_user, issue_token, password_hash, require_roles
from app.ai_drafts import AIServiceUnavailable, generate_knowledge_draft
from app.db import add_knowledge_document, connection, get_user_by_username, initialize, list_knowledge_documents, list_users
from app.decision import recommend
from app.nlp import MODEL_VERSION, analyze
from app.retrieval import search
from app.schemas import AIKnowledgeDraftCreate, AIKnowledgeDraftReview, AnalysisResponse, AssignmentRequest, InspectionRequest, KnowledgeDocumentCreate, KnowledgeGapCreate, LoginRequest, ReinspectionRequest, ReviewRequest, SupplementRequest, WorkActionRequest, WorkOrderCreate

logger = logging.getLogger("fireguard.startup")

@asynccontextmanager
async def lifespan(_: FastAPI):
    try:
        _auth_secret()
    except RuntimeError:
        logger.error("启动失败：Render 的 AUTH_SECRET 未配置，或长度少于 32 位。")
        raise
    last_error: Exception | None = None
    for _attempt in range(15):
        try:
            initialize()
            last_error = None
            break
        except Exception as error:  # database may still be starting
            last_error = error
            time.sleep(1)
    if last_error:
        logger.error("启动失败：无法连接 PostgreSQL。请检查 Render 的 DATABASE_URL 是否使用同地区数据库的 Internal Database URL。")
        raise last_error
    yield


app = FastAPI(title="FireGuard", version="0.1.0", lifespan=lifespan)
WEB_INDEX = Path(__file__).resolve().parent / "web" / "index.html"
UPLOAD_DIR = Path(os.getenv("UPLOAD_DIR", "/app/uploads"))


class ReviewPayload(ReviewRequest):
    decision: str


@app.post("/api/auth/login")
def login(payload: LoginRequest) -> dict:
    user = get_user_by_username(payload.username)
    if not user or user["password_hash"] != password_hash(payload.password):
        raise HTTPException(401, "账号或密码不正确")
    return {"token": issue_token(user), "user": {key: user[key] for key in ("id", "username", "display_name", "role")}}


@app.get("/api/auth/me")
def me(user: dict = Depends(current_user)) -> dict:
    return {key: user[key] for key in ("id", "username", "display_name", "role")}


@app.get("/api/users")
def users(role: str | None = None, _: dict = Depends(require_roles("manager"))) -> list[dict]:
    return list_users(role)


@app.get("/", include_in_schema=False)
def index() -> FileResponse:
    return FileResponse(WEB_INDEX)


@app.get("/health")
def health() -> dict[str, str]:
    with connection() as conn, conn.cursor() as cursor:
        cursor.execute("SELECT 1")
        cursor.fetchone()
    return {"status": "ok", "service": "fireguard-api", "model_version": MODEL_VERSION}


@app.post("/api/inspections/analyze", response_model=AnalysisResponse)
def inspection_analysis(payload: InspectionRequest, _: dict = Depends(require_roles("reporter", "manager"))) -> AnalysisResponse:
    findings = analyze(payload.text)
    return AnalysisResponse(
        model_version=MODEL_VERSION,
        synthetic_data_notice="演示数据与规则仅用于技术验证，所有结论必须人工审核。",
        findings=findings,
        recommendations=[recommend(finding, payload.text, list_knowledge_documents()) for finding in findings],
    )


@app.get("/api/knowledge/search")
def knowledge_search(q: str, limit: int = 3, _: dict = Depends(current_user)) -> dict:
    """Return source snippets for a user query without generating a decision."""
    if len(q.strip()) < 2:
        raise HTTPException(422, "q 至少需要两个字符")
    safe_limit = min(max(limit, 1), 10)
    return {"query": q, "citations": [citation.model_dump() for citation in search(q, safe_limit, list_knowledge_documents())]}


@app.get("/api/knowledge/documents")
def knowledge_documents(user: dict = Depends(current_user)) -> list[dict]:
    """Read-only library view for every authenticated project role."""
    return [
        {"id": item["id"], "title": item["title"], "section": item["section"], "content": item["excerpt"],
         "keywords": item["keywords"], "source_type": item["source_type"], "source_url": item["source_url"]}
        for item in list_knowledge_documents()
    ]


@app.post("/api/knowledge", status_code=201)
def create_knowledge_document(payload: KnowledgeDocumentCreate, _: dict = Depends(require_roles("manager"))) -> dict:
    document = add_knowledge_document(payload.title, payload.section, payload.content, payload.keywords)
    return {"id": document["id"], "title": document["title"], "message": "知识已加入当前演示知识库"}


@app.get("/api/knowledge/ask")
def ask_knowledge(q: str, _: dict = Depends(current_user)) -> dict:
    if len(q.strip()) < 2:
        raise HTTPException(422, "问题至少需要两个字符")
    citations = search(q, 3, list_knowledge_documents())
    if not citations or citations[0].score < 0.08:
        return {"question": q, "answer": "暂时没有找到足够依据。请换成更具体的设施、地点或隐患关键词，并结合现场确认。", "citations": []}
    lead = citations[0]
    return {
        "question": q,
        "answer": f"依据“{lead.title}”中的“{lead.section}”：{lead.excerpt} 请结合现场情况由人员确认后处理。",
        "citations": [citation.model_dump() for citation in citations],
    }


@app.post("/api/knowledge/gaps", status_code=201)
def create_knowledge_gap(payload: KnowledgeGapCreate, user: dict = Depends(require_roles("reporter", "manager"))) -> dict:
    with connection() as conn, conn.cursor() as cursor:
        cursor.execute("INSERT INTO knowledge_gaps (question, reporter_id) VALUES (%s,%s) RETURNING id", (payload.question.strip(), user["id"]))
        row = cursor.fetchone(); conn.commit()
    return {"id": row[0], "message": "已提交给安全管理员补充知识"}


@app.get("/api/knowledge/gaps")
def list_knowledge_gaps(user: dict = Depends(require_roles("manager"))) -> list[dict]:
    with connection() as conn, conn.cursor() as cursor:
        cursor.execute("""SELECT g.id, g.question, g.status, g.created_at, u.display_name
            FROM knowledge_gaps g JOIN users u ON u.id=g.reporter_id WHERE g.status='open' ORDER BY g.id DESC""")
        rows = cursor.fetchall()
    return [{"id": row[0], "question": row[1], "status": row[2], "created_at": row[3], "reporter": row[4]} for row in rows]


@app.get("/api/knowledge/pending-count")
def knowledge_pending_count(_: dict = Depends(require_roles("manager"))) -> dict:
    """Count actionable items once, even when an AI draft also created a gap."""
    with connection() as conn, conn.cursor() as cursor:
        cursor.execute("""SELECT
            (SELECT count(*) FROM ai_knowledge_drafts WHERE status='pending') +
            (SELECT count(*) FROM knowledge_gaps g WHERE g.status='open' AND NOT EXISTS
                (SELECT 1 FROM ai_knowledge_drafts d WHERE d.question=g.question AND d.status='pending'))""")
        count = cursor.fetchone()[0]
    return {"count": count}


@app.post("/api/knowledge/gaps/{gap_id}/resolve")
def resolve_knowledge_gap(gap_id: int, user: dict = Depends(require_roles("manager"))) -> dict:
    with connection() as conn, conn.cursor() as cursor:
        cursor.execute("UPDATE knowledge_gaps SET status='resolved', resolved_by=%s, resolved_at=now() WHERE id=%s AND status='open' RETURNING id", (user["id"], gap_id))
        if not cursor.fetchone(): raise HTTPException(404, "待补充问题不存在或已处理")
        conn.commit()
    return {"id": gap_id, "status": "resolved"}


@app.post("/api/knowledge/ai-drafts", status_code=201)
def create_ai_knowledge_draft(payload: AIKnowledgeDraftCreate, user: dict = Depends(require_roles("reporter", "manager"))) -> dict:
    """Generate a draft only when retrieval cannot provide a confident answer."""
    question = payload.question.strip()
    citations = [item.model_dump() for item in search(question, 3, list_knowledge_documents())]
    if citations and citations[0]["score"] >= 0.18:
        return {"status": "knowledge_exists", "message": "知识库已有相关依据，请先查看现有回答。", "citations": citations}
    try:
        draft = generate_knowledge_draft(question, citations)
    except AIServiceUnavailable as error:
        with connection() as conn, conn.cursor() as cursor:
            cursor.execute("SELECT id FROM knowledge_gaps WHERE question=%s AND status='open' ORDER BY id DESC LIMIT 1", (question,))
            existing_gap = cursor.fetchone()
            if existing_gap:
                gap_id = existing_gap[0]
            else:
                cursor.execute("INSERT INTO knowledge_gaps (question, reporter_id) VALUES (%s,%s) RETURNING id", (question, user["id"]))
                gap_id = cursor.fetchone()[0]
            conn.commit()
        return {"status": "manual_review", "gap_id": gap_id,
                "message": f"{error} 问题已转给安全管理员人工补充。"}
    with connection() as conn, conn.cursor() as cursor:
        cursor.execute(
            "INSERT INTO ai_knowledge_drafts (question, draft, requester_id) VALUES (%s,%s::jsonb,%s) RETURNING id, created_at",
            (question, json.dumps(draft, ensure_ascii=False), user["id"]),
        )
        row = cursor.fetchone()
        cursor.execute("SELECT id FROM knowledge_gaps WHERE question=%s AND status='open' LIMIT 1", (question,))
        if not cursor.fetchone():
            cursor.execute("INSERT INTO knowledge_gaps (question, reporter_id) VALUES (%s,%s)", (question, user["id"]))
        conn.commit()
    return {"id": row[0], "status": "pending", "created_at": row[1], "draft": draft,
            "message": "AI 已生成待审核草稿，安全管理员确认后才会加入知识库。"}


@app.get("/api/knowledge/ai-drafts")
def list_ai_knowledge_drafts(status: str = "pending", _: dict = Depends(require_roles("manager"))) -> list[dict]:
    status_filter = {"pending": ("pending",), "reviewed": ("approved", "rejected"), "all": ("pending", "approved", "rejected")}.get(status)
    if not status_filter:
        raise HTTPException(422, "status 只能是 pending、reviewed 或 all")
    with connection() as conn, conn.cursor() as cursor:
        cursor.execute("""SELECT d.id, d.question, d.draft, d.status, d.created_at, d.review_note, d.reviewed_at,
            u.display_name, reviewer.display_name
            FROM ai_knowledge_drafts d JOIN users u ON u.id=d.requester_id
            LEFT JOIN users reviewer ON reviewer.id=d.reviewer_id
            WHERE d.status = ANY(%s) ORDER BY d.id DESC""", (list(status_filter),))
        rows = cursor.fetchall()
    return [{"id": row[0], "question": row[1], "draft": row[2], "status": row[3], "created_at": row[4],
             "review_note": row[5], "reviewed_at": row[6], "requester": row[7], "reviewer": row[8]} for row in rows]


@app.post("/api/knowledge/ai-drafts/{draft_id}/review")
def review_ai_knowledge_draft(draft_id: int, payload: AIKnowledgeDraftReview,
                              user: dict = Depends(require_roles("manager"))) -> dict:
    if payload.decision not in {"approved", "rejected"}:
        raise HTTPException(400, "审核结论只能是 approved 或 rejected")
    with connection() as conn, conn.cursor() as cursor:
        cursor.execute("SELECT question, draft FROM ai_knowledge_drafts WHERE id=%s AND status='pending' FOR UPDATE", (draft_id,))
        row = cursor.fetchone()
        if not row:
            raise HTTPException(404, "AI 草稿不存在或已审核")
        result: dict = {"id": draft_id, "status": payload.decision}
        if payload.decision == "approved":
            draft = row[1]
            knowledge_id = f"ai-reviewed-{uuid4().hex[:12]}"
            cursor.execute(
                """INSERT INTO knowledge_documents (id, title, source_type, source_url, section, excerpt, keywords)
                   VALUES (%s,%s,'ai-reviewed-draft',NULL,%s,%s,%s::jsonb)""",
                (knowledge_id, draft["title"], draft["section"], draft["content"], json.dumps(draft["keywords"], ensure_ascii=False)),
            )
            result.update({"knowledge_id": knowledge_id, "message": "已审核并加入知识库"})
        cursor.execute("""UPDATE ai_knowledge_drafts SET status=%s, reviewer_id=%s, review_note=%s, reviewed_at=now()
                          WHERE id=%s""", (payload.decision, user["id"], payload.note.strip(), draft_id))
        if payload.decision == "approved":
            cursor.execute("""UPDATE knowledge_gaps SET status='resolved', resolved_by=%s, resolved_at=now()
                              WHERE question=%s AND status='open'""", (user["id"], row[0]))
        conn.commit()
    if payload.decision == "rejected":
        result["message"] = "已驳回 AI 草稿，问题保留为人工处理记录"
    return result


@app.post("/api/knowledge/ai-drafts/{draft_id}/restore")
def restore_ai_knowledge_draft(draft_id: int, user: dict = Depends(require_roles("manager"))) -> dict:
    with connection() as conn, conn.cursor() as cursor:
        cursor.execute("""UPDATE ai_knowledge_drafts SET status='pending', reviewer_id=NULL, review_note=NULL, reviewed_at=NULL
                          WHERE id=%s AND status='rejected' RETURNING id""", (draft_id,))
        if not cursor.fetchone():
            raise HTTPException(404, "只能恢复已驳回的 AI 草稿")
        conn.commit()
    return {"id": draft_id, "status": "pending", "message": "草稿已恢复为待审核"}


@app.delete("/api/knowledge/ai-drafts/{draft_id}")
def delete_rejected_ai_knowledge_draft(draft_id: int, _: dict = Depends(require_roles("manager"))) -> dict:
    with connection() as conn, conn.cursor() as cursor:
        cursor.execute("DELETE FROM ai_knowledge_drafts WHERE id=%s AND status='rejected' RETURNING id", (draft_id,))
        if not cursor.fetchone():
            raise HTTPException(404, "只能删除已驳回的 AI 草稿")
        conn.commit()
    return {"id": draft_id, "message": "已删除驳回草稿"}


@app.post("/api/work-orders", status_code=201)
def create_work_order(payload: WorkOrderCreate, user: dict = Depends(require_roles("reporter", "manager"))) -> dict:
    server_findings = analyze(payload.inspection_text)
    finding = next((item for item in server_findings if item.hazard_type == payload.finding.hazard_type), server_findings[0])
    recommendation = recommend(finding, payload.inspection_text, list_knowledge_documents())
    with connection() as conn, conn.cursor() as cursor:
        cursor.execute(
            """INSERT INTO work_orders (inspection_text, finding, recommendation, reporter_id)
               VALUES (%s, %s::jsonb, %s::jsonb, %s) RETURNING id, status, created_at""",
            (payload.inspection_text, json.dumps(finding.model_dump()), json.dumps(recommendation.model_dump()), user["id"]),
        )
        work_order = cursor.fetchone()
        cursor.execute(
            "INSERT INTO audit_logs (work_order_id, action, actor, detail) VALUES (%s, %s, %s, %s::jsonb)",
            (work_order[0], "created", user["display_name"], json.dumps({"source": "analysis-draft"})),
        )
        conn.commit()
    return {"id": work_order[0], "status": work_order[1], "created_at": work_order[2]}


def _can_view_task(work_order_id: int, user: dict) -> bool:
    if user["role"] in {"manager", "leader"}:
        return True
    with connection() as conn, conn.cursor() as cursor:
        cursor.execute("SELECT reporter_id, rectifier_id, inspector_id FROM work_orders WHERE id=%s", (work_order_id,))
        row = cursor.fetchone()
    return bool(row and user["id"] in row)


@app.post("/api/work-orders/{work_order_id}/attachments", status_code=201)
async def upload_attachment(work_order_id: int, file: UploadFile = File(...), user: dict = Depends(require_roles("reporter", "rectifier"))) -> dict:
    if not _can_view_task(work_order_id, user):
        raise HTTPException(403, "当前账号不能给该任务上传图片")
    if user["role"] == "reporter":
        with connection() as conn, conn.cursor() as cursor:
            cursor.execute("SELECT reporter_id FROM work_orders WHERE id=%s", (work_order_id,))
            if cursor.fetchone()[0] != user["id"]:
                raise HTTPException(403, "只能上传自己上报任务的图片")
    content = await file.read()
    if len(content) > 5 * 1024 * 1024:
        raise HTTPException(422, "单张图片不能超过 5MB")
    signatures = ((b"\xff\xd8\xff", ".jpg", "image/jpeg"), (b"\x89PNG\r\n\x1a\n", ".png", "image/png"))
    detected = next(((suffix, media_type) for signature, suffix, media_type in signatures if content.startswith(signature)), None)
    if not detected and content.startswith(b"RIFF") and content[8:12] == b"WEBP":
        detected = (".webp", "image/webp")
    if not detected:
        raise HTTPException(422, "仅支持实际格式为 JPEG、PNG 或 WebP 的图片")
    suffix, verified_media_type = detected
    stored_name = f"{uuid4().hex}{suffix}"
    UPLOAD_DIR.mkdir(parents=True, exist_ok=True)
    (UPLOAD_DIR / stored_name).write_bytes(content)
    with connection() as conn, conn.cursor() as cursor:
        cursor.execute("INSERT INTO task_attachments (work_order_id, original_name, stored_name, media_type, uploaded_by) VALUES (%s,%s,%s,%s,%s) RETURNING id, created_at", (work_order_id, file.filename or "现场图片", stored_name, verified_media_type, user["id"]))
        row = cursor.fetchone()
        cursor.execute("INSERT INTO audit_logs (work_order_id, action, actor, detail) VALUES (%s,%s,%s,%s::jsonb)", (work_order_id, "photo_uploaded", user["display_name"], json.dumps({"file": file.filename or "现场图片"}, ensure_ascii=False)))
        conn.commit()
    return {"id": row[0], "name": file.filename or "现场图片", "created_at": row[1]}


@app.get("/api/work-orders/{work_order_id}/attachments")
def list_attachments(work_order_id: int, user: dict = Depends(current_user)) -> list[dict]:
    if not _can_view_task(work_order_id, user): raise HTTPException(403, "当前账号不能查看该任务图片")
    with connection() as conn, conn.cursor() as cursor:
        cursor.execute("""SELECT a.id, a.original_name, a.media_type, a.created_at, u.display_name, u.role
            FROM task_attachments a JOIN users u ON u.id=a.uploaded_by
            WHERE a.work_order_id=%s ORDER BY a.id""", (work_order_id,))
        rows = cursor.fetchall()
    return [{"id": row[0], "name": row[1], "media_type": row[2], "created_at": row[3], "uploaded_by": row[4], "uploader_role": row[5]} for row in rows]


@app.get("/api/work-orders/{work_order_id}/attachments/{attachment_id}")
def get_attachment(work_order_id: int, attachment_id: int, user: dict = Depends(current_user)) -> FileResponse:
    if not _can_view_task(work_order_id, user): raise HTTPException(403, "当前账号不能查看该任务图片")
    with connection() as conn, conn.cursor() as cursor:
        cursor.execute("SELECT original_name, stored_name, media_type FROM task_attachments WHERE id=%s AND work_order_id=%s", (attachment_id, work_order_id))
        row = cursor.fetchone()
    if not row or not (UPLOAD_DIR / row[1]).is_file(): raise HTTPException(404, "图片不存在")
    return FileResponse(UPLOAD_DIR / row[1], media_type=row[2], filename=row[0])


@app.get("/api/work-orders")
def list_work_orders(keyword: str | None = None, task_date: date | None = None, status: str | None = None, user: dict = Depends(current_user)) -> list[dict]:
    clauses: list[str] = []
    values: list[object] = []
    if keyword and keyword.strip():
        pattern = f"%{keyword.strip()}%"
        clauses.append("(inspection_text ILIKE %s OR finding::text ILIKE %s OR recommendation::text ILIKE %s)")
        values.extend([pattern, pattern, pattern])
    if task_date:
        clauses.append("created_at::date = %s")
        values.append(task_date)
    if status:
        allowed_statuses = {"draft", "needs_info", "approved", "in_progress", "rectified", "closed", "rejected"}
        if status not in allowed_statuses:
            raise HTTPException(422, "status 不合法")
        clauses.append("status = %s")
        values.append(status)
    if user["role"] == "reporter":
        clauses.append("reporter_id = %s"); values.append(user["id"])
    elif user["role"] == "rectifier":
        clauses.append("rectifier_id = %s"); values.append(user["id"])
    elif user["role"] == "inspector":
        clauses.append("inspector_id = %s"); values.append(user["id"])
    where_clause = f" WHERE {' AND '.join(clauses)}" if clauses else ""
    with connection() as conn, conn.cursor() as cursor:
        cursor.execute(
            "SELECT id, inspection_text, finding, recommendation, status, reviewer, review_note, rectifier, completion_note, completed_at, inspector, reinspection_note, reinspected_at, created_at FROM work_orders"
            + where_clause + " ORDER BY created_at DESC, id DESC",
            values,
        )
        rows = cursor.fetchall()
    return [
        {"id": row[0], "inspection_text": row[1], "finding": row[2], "recommendation": row[3], "status": row[4], "reviewer": row[5], "review_note": row[6], "rectifier": row[7], "completion_note": row[8], "completed_at": row[9], "inspector": row[10], "reinspection_note": row[11], "reinspected_at": row[12], "created_at": row[13]}
        for row in rows
    ]


@app.get("/api/work-orders/export.csv")
def export_work_orders(keyword: str | None = None, task_date: date | None = None, status: str | None = None, user: dict = Depends(current_user)) -> Response:
    """Export the same filtered task ledger the user is viewing, without any model inference."""
    rows = list_work_orders(keyword=keyword, task_date=task_date, status=status, user=user)
    output = StringIO()
    writer = csv.writer(output)
    writer.writerow(["任务编号", "状态", "建立时间", "原始现场描述", "地点", "隐患类型", "现场发现", "建议处理", "审核人员", "整改人员", "整改完成时间", "复查人员", "复查时间"])
    for row in rows:
        finding = row["finding"]
        recommendation = row["recommendation"]
        writer.writerow([
            row["id"], row["status"], row["created_at"].isoformat(), row["inspection_text"], finding.get("location", ""), finding.get("hazard_type", ""),
            finding.get("hazard_description", ""), recommendation.get("suggested_action", ""), row["reviewer"] or "",
            row["rectifier"] or "", row["completed_at"].isoformat() if row["completed_at"] else "", row["inspector"] or "",
            row["reinspected_at"].isoformat() if row["reinspected_at"] else "",
        ])
    return Response(
        content="\ufeff" + output.getvalue(), media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": "attachment; filename=fireguard-work-orders.csv"},
    )


@app.post("/api/work-orders/{work_order_id}/review")
def review_work_order(work_order_id: int, payload: ReviewPayload, user: dict = Depends(require_roles("manager"))) -> dict:
    if payload.decision not in {"approved", "needs_info", "rejected"}:
        raise HTTPException(400, "decision 必须是 approved、needs_info 或 rejected")
    with connection() as conn, conn.cursor() as cursor:
        cursor.execute("SELECT id, status FROM work_orders WHERE id = %s", (work_order_id,))
        existing = cursor.fetchone()
        if not existing:
            raise HTTPException(404, "工单不存在")
        if existing[1] != "draft":
            raise HTTPException(409, "仅草稿工单允许审核")
        cursor.execute(
            "UPDATE work_orders SET status=%s, reviewer=%s, review_note=%s, updated_at=now() WHERE id=%s",
            (payload.decision, user["display_name"], payload.note, work_order_id),
        )
        cursor.execute(
            "INSERT INTO audit_logs (work_order_id, action, actor, detail) VALUES (%s, %s, %s, %s::jsonb)",
            (work_order_id, payload.decision, user["display_name"], json.dumps({"note": payload.note})),
        )
        conn.commit()
    return {"id": work_order_id, "status": payload.decision, "reviewer": user["display_name"]}


@app.post("/api/work-orders/{work_order_id}/supplement")
def supplement_work_order(work_order_id: int, payload: SupplementRequest, user: dict = Depends(require_roles("reporter"))) -> dict:
    with connection() as conn, conn.cursor() as cursor:
        cursor.execute("SELECT inspection_text, reporter_id, status FROM work_orders WHERE id=%s", (work_order_id,))
        row = cursor.fetchone()
        if not row: raise HTTPException(404, "工单不存在")
        if row[1] != user["id"]: raise HTTPException(403, "只能补充自己上报的任务")
        if row[2] != "needs_info": raise HTTPException(409, "当前任务不需要补充")
        combined_text = f"{row[0]}\n补充：{payload.text.strip()}"
        finding = analyze(combined_text)[0]
        recommendation = recommend(finding, combined_text, list_knowledge_documents())
        cursor.execute("UPDATE work_orders SET inspection_text=%s, finding=%s::jsonb, recommendation=%s::jsonb, status='draft', updated_at=now() WHERE id=%s", (combined_text, json.dumps(finding.model_dump()), json.dumps(recommendation.model_dump()), work_order_id))
        cursor.execute("INSERT INTO audit_logs (work_order_id, action, actor, detail) VALUES (%s,%s,%s,%s::jsonb)", (work_order_id, "supplemented", user["display_name"], json.dumps({"text": payload.text}, ensure_ascii=False)))
        conn.commit()
    return {"id": work_order_id, "status": "draft", "message": "补充已提交，等待再次审核"}


@app.post("/api/work-orders/{work_order_id}/assign")
def assign_work_order(work_order_id: int, payload: AssignmentRequest, user: dict = Depends(require_roles("manager"))) -> dict:
    rectifier, inspector = get_user_by_username(payload.rectifier_username), get_user_by_username(payload.inspector_username)
    if not rectifier or rectifier["role"] != "rectifier" or not inspector or inspector["role"] != "inspector":
        raise HTTPException(422, "请选择正确的整改负责人和复查人员")
    with connection() as conn, conn.cursor() as cursor:
        cursor.execute("SELECT status FROM work_orders WHERE id=%s", (work_order_id,)); row = cursor.fetchone()
        if not row: raise HTTPException(404, "工单不存在")
        if row[0] != "approved": raise HTTPException(409, "仅已批准任务可以指派")
        cursor.execute("UPDATE work_orders SET rectifier_id=%s, inspector_id=%s, rectifier=%s, inspector=%s, updated_at=now() WHERE id=%s", (rectifier["id"], inspector["id"], rectifier["display_name"], inspector["display_name"], work_order_id))
        cursor.execute("INSERT INTO audit_logs (work_order_id, action, actor, detail) VALUES (%s,%s,%s,%s::jsonb)", (work_order_id, "assigned", user["display_name"], json.dumps({"rectifier": rectifier["display_name"], "inspector": inspector["display_name"]}, ensure_ascii=False)))
        conn.commit()
    return {"id": work_order_id, "rectifier": rectifier["display_name"], "inspector": inspector["display_name"]}


def transition_work_order(work_order_id: int, expected_statuses: set[str], next_status: str, actor: str, action: str, note: str, updates: str = "") -> dict:
    with connection() as conn, conn.cursor() as cursor:
        cursor.execute("SELECT id, status FROM work_orders WHERE id = %s", (work_order_id,))
        existing = cursor.fetchone()
        if not existing:
            raise HTTPException(404, "工单不存在")
        if existing[1] not in expected_statuses:
            raise HTTPException(409, "当前状态不能执行此操作")
        cursor.execute(f"UPDATE work_orders SET status = %s, updated_at = now(){updates} WHERE id = %s", (next_status, *(() if not updates else (actor, note)), work_order_id))
        cursor.execute(
            "INSERT INTO audit_logs (work_order_id, action, actor, detail) VALUES (%s, %s, %s, %s::jsonb)",
            (work_order_id, action, actor, json.dumps({"note": note})),
        )
        conn.commit()
    return {"id": work_order_id, "status": next_status}


@app.post("/api/work-orders/{work_order_id}/start")
def start_work_order(work_order_id: int, payload: WorkActionRequest, user: dict = Depends(require_roles("rectifier"))) -> dict:
    _assert_assignee(work_order_id, "rectifier_id", user["id"])
    return transition_work_order(work_order_id, {"approved"}, "in_progress", user["display_name"], "rectification_started", payload.note)


@app.post("/api/work-orders/{work_order_id}/complete")
def complete_work_order(work_order_id: int, payload: WorkActionRequest, user: dict = Depends(require_roles("rectifier"))) -> dict:
    _assert_assignee(work_order_id, "rectifier_id", user["id"])
    return transition_work_order(
        work_order_id, {"in_progress"}, "rectified", user["display_name"], "rectification_completed", payload.note,
        ", rectifier = %s, completion_note = %s, completed_at = now()",
    )


@app.post("/api/work-orders/{work_order_id}/reinspect")
def reinspect_work_order(work_order_id: int, payload: ReinspectionRequest, user: dict = Depends(require_roles("inspector"))) -> dict:
    _assert_assignee(work_order_id, "inspector_id", user["id"])
    next_status = "closed" if payload.passed else "in_progress"
    action = "reinspection_passed" if payload.passed else "reinspection_failed"
    return transition_work_order(
        work_order_id, {"rectified"}, next_status, user["display_name"], action, payload.note,
        ", inspector = %s, reinspection_note = %s, reinspected_at = now()",
    )


def _assert_assignee(work_order_id: int, column: str, user_id: int) -> None:
    with connection() as conn, conn.cursor() as cursor:
        cursor.execute(f"SELECT {column} FROM work_orders WHERE id=%s", (work_order_id,)); row = cursor.fetchone()
    if not row: raise HTTPException(404, "工单不存在")
    if row[0] != user_id: raise HTTPException(403, "该任务未指派给当前账号")


@app.get("/api/work-orders/{work_order_id}/audit-logs")
def work_order_audit_logs(work_order_id: int, user: dict = Depends(current_user)) -> list[dict]:
    if not _can_view_task(work_order_id, user):
        raise HTTPException(403, "当前账号不能查看该任务记录")
    with connection() as conn, conn.cursor() as cursor:
        cursor.execute("SELECT id FROM work_orders WHERE id = %s", (work_order_id,))
        if not cursor.fetchone():
            raise HTTPException(404, "工单不存在")
        cursor.execute(
            "SELECT id, action, actor, detail, created_at FROM audit_logs WHERE work_order_id = %s ORDER BY id ASC",
            (work_order_id,),
        )
        rows = cursor.fetchall()
    return [
        {"id": row[0], "action": row[1], "actor": row[2], "detail": row[3], "created_at": row[4]}
        for row in rows
    ]
