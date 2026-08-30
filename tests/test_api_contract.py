from app.main import inspection_analysis, knowledge_search
from app.schemas import InspectionRequest


def test_analysis_response_is_always_reviewable():
    response = inspection_analysis(InspectionRequest(text="配电箱旁发现私拉乱接插线板"))
    assert response.findings
    assert all(item.requires_human_review for item in response.recommendations)


def test_knowledge_search_returns_source_shape():
    response = knowledge_search("消火栓遮挡")
    assert response["citations"]
    assert {"document_id", "excerpt", "score"} <= set(response["citations"][0])
