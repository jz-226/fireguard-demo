from __future__ import annotations

from enum import StrEnum
from pydantic import BaseModel, Field


class RiskLevel(StrEnum):
    P1 = "P1"
    P2 = "P2"
    P3 = "P3"
    REVIEW = "REVIEW"


class InspectionRequest(BaseModel):
    text: str = Field(min_length=3, max_length=1000)


class Finding(BaseModel):
    location: str | None = None
    facility: str | None = None
    hazard_description: str
    hazard_type: str
    evidence_span: str
    confidence: float = Field(ge=0, le=1)
    requires_human_review: bool = True


class Citation(BaseModel):
    document_id: str
    title: str
    source_type: str
    section: str
    excerpt: str
    score: float
    source_url: str | None = None


class Recommendation(BaseModel):
    risk_level: RiskLevel
    rationale: str
    suggested_action: str
    citations: list[Citation]
    requires_human_review: bool = True


class AnalysisResponse(BaseModel):
    model_version: str
    synthetic_data_notice: str
    findings: list[Finding]
    recommendations: list[Recommendation]


class WorkOrderCreate(BaseModel):
    inspection_text: str = Field(min_length=3, max_length=1000)
    finding: Finding
    recommendation: Recommendation


class KnowledgeDocumentCreate(BaseModel):
    title: str = Field(min_length=2, max_length=80)
    section: str = Field(min_length=2, max_length=80)
    content: str = Field(min_length=10, max_length=1500)
    keywords: list[str] = Field(min_length=1, max_length=12)


class ReviewRequest(BaseModel):
    reviewer: str = Field(default="", max_length=80)
    decision: str
    note: str = Field(default="", max_length=500)


class WorkActionRequest(BaseModel):
    actor: str = Field(default="", max_length=80)
    note: str = Field(default="", max_length=500)


class ReinspectionRequest(WorkActionRequest):
    passed: bool


class LoginRequest(BaseModel):
    username: str = Field(min_length=2, max_length=40)
    password: str = Field(min_length=4, max_length=100)


class AssignmentRequest(BaseModel):
    rectifier_username: str = Field(min_length=2, max_length=40)
    inspector_username: str = Field(min_length=2, max_length=40)


class SupplementRequest(BaseModel):
    text: str = Field(min_length=3, max_length=1000)


class KnowledgeGapCreate(BaseModel):
    question: str = Field(min_length=3, max_length=1000)


class AIKnowledgeDraftCreate(BaseModel):
    question: str = Field(min_length=3, max_length=1000)


class AIKnowledgeDraftReview(BaseModel):
    decision: str
    note: str = Field(default="", max_length=500)
