"""Local LLM CV analysis client powered by Ollama REST API.

Runs strictly against a local loopback endpoint by default so candidate PII
never leaves the host machine. Any unavailability or malformed model output
returns ``None`` so callers seamlessly fall back to deterministic regex rules.
"""

from __future__ import annotations

import json
import logging
import re
from dataclasses import dataclass
from typing import Any
from urllib.parse import urlparse

import requests

from src import config
from src.cv_analysis.skills_extractor import canonicalize_skill_list, verify_grounded_skills

logger = logging.getLogger(__name__)

_LOCAL_HOSTS = {"localhost", "127.0.0.1", "::1"}
_VALID_CATEGORIES = {"MISSING_SKILL", "MATCHED_SKILL", "SITUATIONAL"}
_VALID_DIFFICULTIES = {"Cơ bản", "Thực chiến", "Nâng cao"}

SYSTEM_PROMPT = """Bạn là chuyên gia AI tuyển dụng nhân sự (HR Tech) hỗ trợ phân tích CV ứng viên bằng tiếng Việt.
Nguyên tắc bắt buộc:
1. Chỉ trích xuất vào skills_extracted những kỹ năng THỰC SỰ XUẤT HIỆN trong "--- NỘI DUNG CV ---". TUYỆT ĐỐI KHÔNG chép kỹ năng từ mục JD hoặc mục "CÒN THIẾU" vào skills_extracted.
2. Không bịa đặt thông tin, không đánh giá hay suy diễn dựa trên giới tính, tuổi tác, quê quán, ngoại hình.
3. Mỗi câu hỏi MATCHED_SKILL phải nhắc cụ thể tên công ty, dự án, module hoặc số liệu có thật trong CV (tránh hỏi chung chung kiểu "Hãy chia sẻ ví dụ cụ thể").
4. Mỗi câu hỏi MISSING_SKILL phải nhắm đúng vào kỹ năng trong danh sách "CÒN THIẾU" để kiểm tra kiến thức nền hoặc khả năng chuyển đổi từ nền tảng ứng viên đang có.
5. Trả lời DUY NHẤT một đối tượng JSON hợp lệ (không thêm chữ ngoài JSON) theo cấu trúc sau:
{
  "skills_extracted": ["chỉ liệt kê kỹ năng có thật trong CV"],
  "experience_summary": "Đoạn tóm tắt 2-4 câu tiếng Việt mạch lạc về số năm kinh nghiệm, vai trò, thế mạnh nổi bật.",
  "projects_summary": "Đoạn tóm tắt 2-4 câu tiếng Việt về các dự án, hệ thống đã xây dựng và số liệu kết quả.",
  "interview_questions": [
    {
      "category": "MISSING_SKILL | MATCHED_SKILL | SITUATIONAL",
      "skill": "Tên kỹ năng hoặc chủ đề",
      "question": "Câu hỏi phỏng vấn tiếng Việt cụ thể, bám sát chi tiết trong CV hoặc khoảng trống JD",
      "rationale": "Mục đích đánh giá ngắn gọn cho người phỏng vấn",
      "difficulty": "Cơ bản | Thực chiến | Nâng cao"
    }
  ]
}"""


@dataclass(frozen=True)
class OllamaStatus:
    available: bool
    base_url: str
    configured_model: str
    active_model: str | None
    installed_models: list[str]
    reason: str


@dataclass(frozen=True)
class OllamaCVResult:
    skills_extracted: list[str]
    experience_summary: str
    projects_summary: str
    interview_questions: list[dict[str, str]]
    model_used: str


def _is_allowed_ollama_url(url: str) -> bool:
    parsed = urlparse((url or "").strip())
    if parsed.scheme not in {"http", "https"} or not parsed.hostname:
        return False
    if config.OLLAMA_ALLOW_REMOTE:
        return True
    return parsed.hostname.lower() in _LOCAL_HOSTS


def _is_chat_model(model_name: str) -> bool:
    lowered = model_name.lower()
    return "embed" not in lowered and "nomic-embed" not in lowered


def _resolve_model(installed_models: list[str], configured_model: str) -> str | None:
    chat_models = [name for name in installed_models if _is_chat_model(name)]
    if not chat_models:
        return None
    if configured_model in chat_models:
        return configured_model
    configured_base = configured_model.split(":", 1)[0].lower()
    for candidate in chat_models:
        if candidate.split(":", 1)[0].lower() == configured_base:
            return candidate
    return chat_models[0]


def check_ollama_status(timeout: float = 1.5) -> OllamaStatus:
    """Check whether local Ollama is reachable and has a chat model ready."""
    base_url = config.OLLAMA_BASE_URL
    configured = config.OLLAMA_MODEL

    if not config.OLLAMA_ENABLED:
        return OllamaStatus(
            available=False,
            base_url=base_url,
            configured_model=configured,
            active_model=None,
            installed_models=[],
            reason="Đã tắt OLLAMA_ENABLED trong cấu hình.",
        )

    if not _is_allowed_ollama_url(base_url):
        return OllamaStatus(
            available=False,
            base_url=base_url,
            configured_model=configured,
            active_model=None,
            installed_models=[],
            reason="Chặn OLLAMA_BASE_URL không phải localhost để bảo vệ dữ liệu PII.",
        )

    try:
        response = requests.get(f"{base_url}/api/tags", timeout=timeout)
        response.raise_for_status()
        payload = response.json()
    except (requests.RequestException, ValueError):
        return OllamaStatus(
            available=False,
            base_url=base_url,
            configured_model=configured,
            active_model=None,
            installed_models=[],
            reason=f"Chưa kết nối được dịch vụ Ollama tại {base_url}.",
        )

    raw_models = payload.get("models", []) if isinstance(payload, dict) else []
    installed = [
        str(item["name"]).strip()
        for item in raw_models
        if isinstance(item, dict) and item.get("name")
    ]
    active = _resolve_model(installed, configured)
    if not active:
        return OllamaStatus(
            available=False,
            base_url=base_url,
            configured_model=configured,
            active_model=None,
            installed_models=installed,
            reason=f"Ollama đang chạy nhưng chưa tải model (hãy chạy: ollama pull {configured}).",
        )

    return OllamaStatus(
        available=True,
        base_url=base_url,
        configured_model=configured,
        active_model=active,
        installed_models=installed,
        reason="Sẵn sàng.",
    )


def _strip_json_fences(raw_text: str) -> str:
    cleaned = (raw_text or "").strip()
    fence_match = re.match(r"^```(?:json)?\s*(.*?)\s*```$", cleaned, flags=re.DOTALL | re.IGNORECASE)
    if fence_match:
        return fence_match.group(1).strip()
    return cleaned


def _parse_llm_json(raw_text: str) -> dict[str, Any]:
    cleaned = _strip_json_fences(raw_text)
    parsed = json.loads(cleaned)
    if not isinstance(parsed, dict):
        raise ValueError("Phản hồi JSON từ Ollama không phải object.")
    return parsed


def _clean_skills(raw_skills: Any) -> list[str]:
    if not isinstance(raw_skills, list):
        return []
    candidates = [str(item).strip() for item in raw_skills if isinstance(item, (str, int, float)) and str(item).strip()]
    trimmed = [item[:60] for item in candidates if len(item) <= 60]
    return canonicalize_skill_list(trimmed)[:40]


def _normalize_category(value: Any) -> str:
    text = str(value or "").strip().upper()
    if text in _VALID_CATEGORIES:
        return text
    if "MISSING" in text or "THIEU" in text or "THIẾU" in text:
        return "MISSING_SKILL"
    if "SITUATIONAL" in text or "TINH" in text or "TÌNH" in text:
        return "SITUATIONAL"
    return "MATCHED_SKILL"


def _normalize_difficulty(value: Any) -> str:
    text = str(value or "").strip()
    if text in _VALID_DIFFICULTIES:
        return text
    lowered = text.lower()
    if "nâng" in lowered or "nang" in lowered or "hard" in lowered or "adv" in lowered:
        return "Nâng cao"
    if "cơ" in lowered or "co" in lowered or "basic" in lowered or "easy" in lowered:
        return "Cơ bản"
    return "Thực chiến"


def _clean_questions(
    raw_questions: Any,
    *,
    matched_skills: list[str] | None = None,
    missing_skills: list[str] | None = None,
) -> list[dict[str, str]]:
    if not isinstance(raw_questions, list):
        return []
    matched_norm = {s.strip().lower() for s in (matched_skills or []) if s and s.strip()}
    missing_norm = {s.strip().lower() for s in (missing_skills or []) if s and s.strip()}
    has_gap_info = matched_skills is not None or missing_skills is not None

    cleaned: list[dict[str, str]] = []
    for item in raw_questions[:12]:
        if not isinstance(item, dict):
            continue
        question_text = " ".join(str(item.get("question") or "").split())[:600]
        if not question_text:
            continue
        skill = " ".join(str(item.get("skill") or "Chuyên môn").split())[:80] or "Chuyên môn"
        skill_lower = skill.lower()
        category = _normalize_category(item.get("category"))
        if has_gap_info:
            if skill_lower in missing_norm:
                category = "MISSING_SKILL"
            elif category == "MISSING_SKILL":
                if skill_lower in matched_norm:
                    category = "MATCHED_SKILL"
                elif not missing_norm:
                    category = "SITUATIONAL"

        rationale = " ".join(
            str(item.get("rationale") or "Đánh giá năng lực thực tế dựa trên nội dung CV và yêu cầu vị trí.").split()
        )[:400]
        cleaned.append(
            {
                "category": category,
                "skill": skill,
                "question": question_text,
                "rationale": rationale,
                "difficulty": _normalize_difficulty(item.get("difficulty")),
            }
        )
    return cleaned


def analyze_cv_with_ollama(
    *,
    cv_text: str,
    job_title: str,
    job_description: str | None = None,
    required_skills: list[str] | None = None,
    matched_skills: list[str] | None = None,
    missing_skills: list[str] | None = None,
    model: str | None = None,
) -> OllamaCVResult | None:
    """Analyze extracted CV text using local Ollama chat completion in JSON mode."""
    if not (cv_text or "").strip():
        return None
    if not config.OLLAMA_ENABLED or not _is_allowed_ollama_url(config.OLLAMA_BASE_URL):
        return None

    target_model = model
    if not target_model:
        status = check_ollama_status()
        if not status.available or not status.active_model:
            return None
        target_model = status.active_model

    req_list = [skill for skill in (required_skills or []) if skill]
    req_display = ", ".join(req_list) if req_list else "Chưa cấu hình danh sách kỹ năng cụ thể"
    matched_display = ", ".join(matched_skills) if matched_skills else "Chưa có"
    missing_display = ", ".join(missing_skills) if missing_skills else "Không thiếu kỹ năng nào"
    jd_snippet = (job_description or "").strip()[:1200] or "Không có mô tả bổ sung."
    cv_snippet = cv_text.strip()[:12_000]

    user_prompt = (
        f"Vị trí tuyển dụng: {job_title or 'Không xác định'}\n"
        f"Mô tả công việc: {jd_snippet}\n"
        f"[KỸ NĂNG ĐÃ KHỚP TRONG CV]: {matched_display}\n"
        f"[KỸ NĂNG JD YÊU CẦU NHƯNG CV CÒN THIẾU - CẤM ĐƯA VÀO skills_extracted]: {missing_display}\n"
        f"(Tham chiếu tổng JD: {req_display})\n\n"
        f"Hãy tạo 6-8 câu hỏi phỏng vấn gồm đủ các nhóm:\n"
        f"- MISSING_SKILL: hỏi về các kỹ năng trong mục CÒN THIẾU ở trên (nếu có).\n"
        f"- MATCHED_SKILL: hỏi xoáy vào dự án/module/số liệu cụ thể có trong CV.\n"
        f"- SITUATIONAL: tình huống xử lý sự cố cho vị trí {job_title}.\n\n"
        f"--- NỘI DUNG CV ---\n{cv_snippet}\n--- HẾT CV ---"
    )

    payload = {
        "model": target_model,
        "messages": [
            {"role": "system", "content": SYSTEM_PROMPT},
            {"role": "user", "content": user_prompt},
        ],
        "format": "json",
        "stream": False,
        "keep_alive": "45s",
        "options": {
            "temperature": 0.1,
            "num_ctx": 2048,
        },
    }

    try:
        response = requests.post(
            f"{config.OLLAMA_BASE_URL}/api/chat",
            json=payload,
            timeout=config.OLLAMA_TIMEOUT_SECONDS,
        )
        response.raise_for_status()
        body = response.json()
        raw_content = body["message"]["content"]
        parsed = _parse_llm_json(raw_content)
    except (requests.RequestException, ValueError, KeyError, TypeError) as exc:
        logger.warning("Ollama CV analysis failed, falling back to regex: %s", exc)
        return None

    raw_skills = _clean_skills(parsed.get("skills_extracted"))
    skills = verify_grounded_skills(raw_skills, cv_text)
    exp_summary = " ".join(str(parsed.get("experience_summary") or "").split())[:1500]
    proj_summary = " ".join(str(parsed.get("projects_summary") or "").split())[:1500]
    questions = _clean_questions(
        parsed.get("interview_questions"),
        matched_skills=matched_skills,
        missing_skills=missing_skills,
    )

    if not skills and not exp_summary and not proj_summary and not questions:
        return None

    return OllamaCVResult(
        skills_extracted=skills,
        experience_summary=exp_summary,
        projects_summary=proj_summary,
        interview_questions=questions,
        model_used=target_model,
    )
