from __future__ import annotations

from pathlib import Path
import sys

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from app.db import get_db
from app.main import app
from app.models.base import Base
from app.services import llm_service
from app.services.llm_service import LLMResult
from scripts.seed import seed_claims, seed_members, seed_policy_documents, seed_providers


@pytest.fixture()
def test_db(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Session:
    db_path = tmp_path / "claimwise_test.sqlite"
    engine = create_engine(
        f"sqlite:///{db_path}",
        connect_args={"check_same_thread": False},
    )
    TestingSessionLocal = sessionmaker(bind=engine, autoflush=False, autocommit=False, class_=Session)
    Base.metadata.create_all(bind=engine)

    # Patch every module that directly imports SessionLocal so the LangGraph nodes use the test DB.
    import app.langgraph.nodes.claim_intake as claim_intake_module
    import app.langgraph.nodes.eligibility as eligibility_module
    import app.langgraph.nodes.provider_network as provider_network_module
    import app.langgraph.nodes.policy_retrieval as policy_retrieval_module
    import app.langgraph.nodes.rule_check as rule_check_module

    monkeypatch.setattr(claim_intake_module, "SessionLocal", TestingSessionLocal)
    monkeypatch.setattr(eligibility_module, "SessionLocal", TestingSessionLocal)
    monkeypatch.setattr(provider_network_module, "SessionLocal", TestingSessionLocal)
    monkeypatch.setattr(policy_retrieval_module, "SessionLocal", TestingSessionLocal)
    monkeypatch.setattr(rule_check_module, "SessionLocal", TestingSessionLocal)

    # Disable LLMs for all tests.
    monkeypatch.setattr(llm_service.settings, "openai_api_key", "")

    # Keep policy retrieval deterministic inside tests.
    monkeypatch.setattr(
        policy_retrieval_module.PolicyRAGService,
        "query_policy_evidence",
        lambda self, **kwargs: [],
    )
    monkeypatch.setattr(
        policy_retrieval_module.PolicyRAGService,
        "index_exists",
        lambda self: False,
    )

    session = TestingSessionLocal()
    session.add_all(seed_members())
    session.add_all(seed_providers())
    session.add_all(seed_claims())
    session.add_all(seed_policy_documents())
    session.commit()

    try:
        yield session
    finally:
        session.close()
        Base.metadata.drop_all(bind=engine)


@pytest.fixture()
def client(test_db: Session) -> TestClient:
    def override_get_db():
        try:
            yield test_db
        finally:
            pass

    app.dependency_overrides[get_db] = override_get_db
    with TestClient(app) as test_client:
        yield test_client
    app.dependency_overrides.clear()
