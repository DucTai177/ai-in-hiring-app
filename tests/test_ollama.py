from __future__ import annotations

import json
from types import SimpleNamespace

import pytest
import requests
from sqlalchemy import inspect, select, text

from src import config
from src.cv_analysis.ollama_analyzer import analyze_cv_with_ollama, check_ollama_status
from src.cv_analysis.service import upload_and_analyze_cv
from src.database.connection import init_db, make_engine
from src.database.models import Application, Candidate, User
from src.database.sample_data import write_sample_files


def _user(session, username: str) -> User:
    return session.scalar(select(User).where(User.username == username))


def _application_for(session, candidate_name: str) -> Application:
    return session.scalar(
        select(Application)
        .join(Candidate, Candidate.candidate_id == Application.candidate_id)
        .where(Candidate.full_name == candidate_name)
        .limit(1)
    )


def test_ollama_status_online_and_model_resolution(monkeypatch):
    monkeypatch.setattr(config, "OLLAMA_ENABLED", True)
    monkeypatch.setattr(config, "OLLAMA_BASE_URL", "http://localhost:11434")
    monkeypatch.setattr(config, "OLLAMA_MODEL", "qwen2.5:3b")

    def fake_get(url, timeout):
        assert url == "http://localhost:11434/api/tags"
        return SimpleNamespace(
            raise_for_status=lambda: None,
            json=lambda: {
                "models": [
                    {"name": "nomic-embed-text:latest"},
                    {"name": "qwen2.5:3b"},
                ]
            },
        )

    monkeypatch.setattr(requests, "get", fake_get)
    status = check_ollama_status()
    assert status.available is True
    assert status.active_model == "qwen2.5:3b"
    assert "qwen2.5:3b" in status.installed_models


def test_ollama_rejects_remote_url_by_default(monkeypatch):
    monkeypatch.setattr(config, "OLLAMA_ENABLED", True)
    monkeypatch.setattr(config, "OLLAMA_ALLOW_REMOTE", False)
    monkeypatch.setattr(config, "OLLAMA_BASE_URL", "https://external.example.com:11434")

    status = check_ollama_status()
    assert status.available is False
    assert "PII" in status.reason


def test_analyze_cv_with_ollama_parses_json_and_fences(monkeypatch):
    monkeypatch.setattr(config, "OLLAMA_ENABLED", True)
    monkeypatch.setattr(config, "OLLAMA_BASE_URL", "http://127.0.0.1:11434")
    monkeypatch.setattr(config, "OLLAMA_MODEL", "qwen2.5:3b")

    llm_json = {
        "skills_extracted": ["python", "PyTorch", "NestJS", "FastAPI", "Microservices"],
        "experience_summary": "Ứng viên có 3 năm xây dựng hệ thống NLP và mô hình học sâu.",
        "projects_summary": "Xây dựng chatbot hỏi đáp tài liệu nội bộ xử lý 5.000 truy vấn/ngày.",
        "interview_questions": [
            {
                "category": "MATCHED_SKILL",
                "skill": "PyTorch",
                "question": "Trong dự án chatbot nội bộ, bạn tối ưu tốc độ suy luận PyTorch như thế nào?",
                "rationale": "Kiểm tra kinh nghiệm tối ưu mô hình thực tế.",
                "difficulty": "Thực chiến",
            },
            {
                "category": "MISSING_SKILL",
                "skill": "Docker",
                "question": "Bạn đóng gói mô hình AI bằng Docker multi-stage build ra sao?",
                "rationale": "Kiểm tra khả năng triển khai container.",
                "difficulty": "Cơ bản",
            },
        ],
    }

    def fake_post(url, json, timeout):
        assert url == "http://127.0.0.1:11434/api/chat"
        assert json["format"] == "json"
        return SimpleNamespace(
            raise_for_status=lambda: None,
            json=lambda: {"message": {"content": f"```json\n{json_dumps(llm_json)}\n```"}},
        )

    json_dumps = json.dumps
    monkeypatch.setattr(requests, "post", fake_post)

    result = analyze_cv_with_ollama(
        cv_text="Kinh nghiệm 3 năm Python, PyTorch, NestJS, xây dựng chatbot.",
        job_title="AI Engineer",
        required_skills=["Python", "PyTorch", "Docker", "FastAPI"],
        matched_skills=["Python", "PyTorch"],
        missing_skills=["Docker", "FastAPI"],
        model="qwen2.5:3b",
    )
    assert result is not None
    assert result.model_used == "qwen2.5:3b"
    assert "Python" in result.skills_extracted
    assert "NestJS" in result.skills_extracted
    assert "FastAPI" not in result.skills_extracted
    assert "chatbot" in result.projects_summary
    assert len(result.interview_questions) == 2
    assert result.interview_questions[0]["category"] == "MATCHED_SKILL"


def test_service_uses_ollama_and_falls_back_cleanly(demo_session, monkeypatch):
    monkeypatch.setattr(config, "OLLAMA_ENABLED", True)
    monkeypatch.setattr(config, "OLLAMA_BASE_URL", "http://localhost:11434")
    monkeypatch.setattr(config, "OLLAMA_MODEL", "qwen2.5:3b")

    hr = _user(demo_session, "hr")
    application = _application_for(demo_session, "Trần Thị Bình")
    paths = write_sample_files()
    data = paths["cv_tran_thi_binh.pdf"].read_bytes()

    monkeypatch.setattr(
        requests,
        "get",
        lambda url, timeout: SimpleNamespace(
            raise_for_status=lambda: None,
            json=lambda: {"models": [{"name": "qwen2.5:3b"}]},
        ),
    )

    llm_payload = {
        "skills_extracted": ["Python", "SQL", "Docker", "FastAPI"],
        "experience_summary": "Tóm tắt AI: ứng viên có kinh nghiệm Python và dữ liệu.",
        "projects_summary": "Tóm tắt dự án AI: xây dựng ETL và API dịch vụ.",
        "interview_questions": [
            {
                "category": "MATCHED_SKILL",
                "skill": "Python",
                "question": "Câu hỏi riêng từ Ollama cho dự án ETL của bạn?",
                "rationale": "Kiểm tra trực tiếp theo CV.",
                "difficulty": "Thực chiến",
            }
        ],
    }
    monkeypatch.setattr(
        requests,
        "post",
        lambda url, json, timeout: SimpleNamespace(
            raise_for_status=lambda: None,
            json=lambda: {"message": {"content": __import__("json").dumps(llm_payload)}},
        ),
    )

    llm_analysis = upload_and_analyze_cv(
        demo_session,
        user=hr,
        application=application,
        filename="binh_ollama.pdf",
        data=data,
        mime_type="application/pdf",
        use_llm=True,
    )
    assert llm_analysis.method_version == "ollama:qwen2.5:3b"
    assert "Python" in llm_analysis.skills_extracted
    assert "Docker" not in llm_analysis.skills_extracted
    assert "Docker" in llm_analysis.missing_skills
    assert float(llm_analysis.skill_match_score) < 100.0
    assert "Tóm tắt AI:" in (llm_analysis.experience_summary or "")
    assert any(q["question"] == "Câu hỏi riêng từ Ollama cho dự án ETL của bạn?" for q in llm_analysis.interview_questions)
    assert any(q["category"] == "MISSING_SKILL" for q in llm_analysis.interview_questions)

    # Now simulate Ollama daemon going offline -> seamless fallback to regex
    def offline(*args, **kwargs):
        raise requests.ConnectionError("Connection refused")

    monkeypatch.setattr(requests, "get", offline)
    monkeypatch.setattr(requests, "post", offline)

    fallback_analysis = upload_and_analyze_cv(
        demo_session,
        user=hr,
        application=application,
        filename="binh_fallback.pdf",
        data=data,
        mime_type="application/pdf",
        use_llm=True,
    )
    assert fallback_analysis.processing_status == "SUCCESS"
    assert fallback_analysis.method_version == config.CV_METHOD_VERSION
    assert len(fallback_analysis.interview_questions) > 0


def test_legacy_sqlite_table_auto_migrates_interview_questions_column(tmp_path):
    db_path = tmp_path / "legacy.db"
    engine = make_engine(f"sqlite:///{db_path}")
    with engine.begin() as conn:
        conn.execute(
            text(
                """
                CREATE TABLE ai_cv_analysis (
                    analysis_id INTEGER PRIMARY KEY AUTOINCREMENT,
                    application_id INTEGER NOT NULL,
                    document_id INTEGER,
                    skills_extracted JSON NOT NULL DEFAULT '[]',
                    missing_skills JSON NOT NULL DEFAULT '[]',
                    experience_summary TEXT,
                    projects_summary TEXT,
                    extracted_text TEXT,
                    skill_match_score NUMERIC(5, 2),
                    processing_status VARCHAR(30) NOT NULL,
                    review_status VARCHAR(30) NOT NULL DEFAULT 'PENDING_REVIEW',
                    processing_error TEXT,
                    method_version VARCHAR(100),
                    created_at DATETIME NOT NULL
                )
                """
            )
        )

    init_db(seed=False, engine=engine)
    cols = {col["name"] for col in inspect(engine).get_columns("ai_cv_analysis")}
    assert "interview_questions" in cols
    engine.dispose()
