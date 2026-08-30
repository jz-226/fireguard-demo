from app.retrieval import search


def test_retrieval_returns_citation_for_fire_hydrant():
    citations = search("消火栓被遮挡")
    assert citations
    assert citations[0].document_id == "demo-facility-001"
