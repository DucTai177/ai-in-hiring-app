"""Deterministic, explainable interview question generator based on extracted/missing skills.

Generates targeted interview questions tailored to:
1. Missing skills: verify capability to learn or close knowledge gaps.
2. Matched skills: deep-dive into practical architecture, optimization, and real-world experience.
3. Job-specific situational questions based on the target position.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Sequence


@dataclass(frozen=True)
class InterviewQuestion:
    category: str  # "MISSING_SKILL" | "MATCHED_SKILL" | "SITUATIONAL"
    skill: str
    question: str
    rationale: str
    difficulty: str  # "Cơ bản" | "Nâng cao" | "Thực chiến"


# Curated question bank for common technical skills
SKILL_QUESTION_BANK: dict[str, dict[str, list[dict[str, str]]]] = {
    "Python": {
        "missing": [
            {
                "question": "Vị trí này dùng Python làm ngôn ngữ chính nhưng CV chưa thể hiện rõ. Bạn đã có kinh nghiệm lập trình với Python chưa? Sự khác nhau giữa kiểu dữ liệu mutable (như list, dict) và immutable (như tuple, int) là gì?",
                "rationale": "Đánh giá mức độ hiểu cú pháp và kiến thức nền tảng về Python.",
                "difficulty": "Cơ bản",
            },
            {
                "question": "Bạn có thể giải thích cơ chế GIL (Global Interpreter Lock) trong CPython và cách xử lý khi cần chạy tác vụ tính toán nặng (CPU-bound) không?",
                "rationale": "Đo lường tư duy kiến trúc và khả năng xử lý bài toán hiệu năng cao trong Python.",
                "difficulty": "Nâng cao",
            },
        ],
        "matched": [
            {
                "question": "Trong các dự án Python đã làm, bạn quản lý môi trường (virtualenv, poetry) và tối ưu memory leak hoặc profiling ứng dụng bằng công cụ gì?",
                "rationale": "Kiểm tra kỹ năng làm việc thực tế và chuẩn hóa quy trình phát triển.",
                "difficulty": "Thực chiến",
            },
            {
                "question": "Bạn đã từng xử lý tác vụ bất đồng bộ với asyncio hoặc xử lý hàng đợi với Celery/Redis chưa? Hãy chia sẻ một sự cố thực tế bạn từng giải quyết.",
                "rationale": "Đánh giá kinh nghiệm xây dựng hệ thống quy mô lớn.",
                "difficulty": "Nâng cao",
            },
        ],
    },
    "FastAPI": {
        "missing": [
            {
                "question": "Vị trí yêu cầu FastAPI nhưng CV chưa nêu cụ thể. Bạn hiểu thế nào về cơ chế Dependency Injection (Depends) và Pydantic validation trong FastAPI?",
                "rationale": "Xác nhận khả năng nắm bắt nhanh framework backend cốt lõi của dự án.",
                "difficulty": "Cơ bản",
            },
            {
                "question": "Nếu chuyển đổi từ framework khác (như NestJS/Express) sang FastAPI, bạn sẽ tổ chức kiến trúc router, service, repository và async SQLAlchemy ra sao?",
                "rationale": "Đánh giá tư duy kiến trúc phần mềm khi thích nghi công nghệ mới.",
                "difficulty": "Thực chiến",
            },
        ],
        "matched": [
            {
                "question": "Trong FastAPI, bạn quản lý lifecycle của database session (đặc biệt là async session) và background tasks thế nào để không bị nghẽn connection pool?",
                "rationale": "Kiểm tra độ sâu kiến thức về kết nối CSDL và xử lý song song.",
                "difficulty": "Nâng cao",
            },
        ],
    },
    "Docker": {
        "missing": [
            {
                "question": "Dự án yêu cầu đóng gói ứng dụng bằng Docker. Bạn có nắm được sự khác nhau giữa Docker Image và Docker Container không? Hãy nêu cấu trúc cơ bản của một Dockerfile.",
                "rationale": "Kiểm tra kiến thức cơ bản về container hóa ứng dụng.",
                "difficulty": "Cơ bản",
            },
        ],
        "matched": [
            {
                "question": "Bạn thường áp dụng kỹ thuật nào để tối ưu kích thước Docker image (như multi-stage build, base image alpine/distroless) và bảo mật container chạy user non-root?",
                "rationale": "Đánh giá thực hành DevOps tốt và tối ưu hóa tài nguyên.",
                "difficulty": "Thực chiến",
            },
        ],
    },
    "PostgreSQL": {
        "missing": [
            {
                "question": "Hệ thống dùng PostgreSQL làm kho dữ liệu chính. Bạn đã từng làm việc với cơ sở dữ liệu quan hệ (RDBMS) nào? Bạn hiểu thế nào về ràng buộc toàn vẹn và Transaction (ACID)?",
                "rationale": "Đánh giá kiến thức nền tảng về cơ sở dữ liệu quan hệ.",
                "difficulty": "Cơ bản",
            },
        ],
        "matched": [
            {
                "question": "Khi một câu truy vấn SELECT phức tạp chạy chậm trên production PostgreSQL, các bước phân tích (EXPLAIN ANALYZE) và chiến lược đánh index (B-tree, GIN, Partial index) của bạn là gì?",
                "rationale": "Kiểm tra khả năng tuning hiệu năng cơ sở dữ liệu thực tế.",
                "difficulty": "Nâng cao",
            },
        ],
    },
    "Redis": {
        "missing": [
            {
                "question": "Bạn hiểu gì về vai trò của Redis trong kiến trúc ứng dụng web? Tại sao lại dùng in-memory cache thay vì truy vấn trực tiếp vào CSDL?",
                "rationale": "Kiểm tra hiểu biết về tầng caching.",
                "difficulty": "Cơ bản",
            },
        ],
        "matched": [
            {
                "question": "Bạn đã triển khai Redis cho những bài toán nào (Caching, Pub/Sub, Distributed Lock, Rate Limiting)? Bạn giải quyết bài toán Cache Stampede hoặc Cache Avalanche thế nào?",
                "rationale": "Đánh giá kinh nghiệm giải quyết sự cố cache ở mức độ chuyên sâu.",
                "difficulty": "Nâng cao",
            },
        ],
    },
    "Machine Learning": {
        "missing": [
            {
                "question": "Vị trí tuyển dụng yêu cầu hiểu biết về Machine Learning. Bạn có nắm được sự khác biệt giữa Supervised Learning (học có giám sát) và Unsupervised Learning (học không giám sát) không?",
                "rationale": "Kiểm tra kiến thức căn bản về học máy.",
                "difficulty": "Cơ bản",
            },
        ],
        "matched": [
            {
                "question": "Khi huấn luyện một mô hình ML và gặp hiện tượng Overfitting (mô hình học vẹt), bạn thường sử dụng những phương pháp nào để chuẩn hóa và cải thiện độ chính xác trên tập validation/test?",
                "rationale": "Đánh giá kinh nghiệm thực chiến khi xử lý dữ liệu và tuning model.",
                "difficulty": "Thực chiến",
            },
        ],
    },
    "PyTorch": {
        "missing": [
            {
                "question": "Bạn đã từng tiếp cận với framework Deep Learning nào (PyTorch, TensorFlow, Keras)? Bạn hiểu thế nào về khái niệm Autograd và Computation Graph?",
                "rationale": "Kiểm tra kiến thức cơ sở về mạng nơ-ron và Deep Learning.",
                "difficulty": "Cơ bản",
            },
        ],
        "matched": [
            {
                "question": "Trong PyTorch, bạn quản lý Dataset, DataLoader và phân bổ tensor lên GPU (CUDA) thế nào để tránh tràn bộ nhớ VRAM (CUDA Out of Memory)?",
                "rationale": "Kiểm tra kinh nghiệm huấn luyện mô hình thực tế trên phần cứng chuyên dụng.",
                "difficulty": "Nâng cao",
            },
        ],
    },
    "NLP": {
        "missing": [
            {
                "question": "Vị trí yêu cầu xử lý dữ liệu văn bản (NLP). Bạn có nắm được các bước tiền xử lý cơ bản như tách từ (tokenization), loại bỏ stop words và vector hóa (TF-IDF, Embeddings) không?",
                "rationale": "Đo lường kiến thức xử lý văn bản cơ bản.",
                "difficulty": "Cơ bản",
            },
        ],
        "matched": [
            {
                "question": "Khi xử lý văn bản tiếng Việt có dấu và teencode, bạn giải quyết bài toán phân tách từ ghép (word segmentation) và đồng nghĩa như thế nào?",
                "rationale": "Đánh giá năng lực xử lý ngôn ngữ tự nhiên đặc thù cho tiếng Việt.",
                "difficulty": "Thực chiến",
            },
        ],
    },
    "TypeScript": {
        "missing": [
            {
                "question": "Bạn có kinh nghiệm gì về TypeScript so với JavaScript thuần? Lợi ích của static typing trong các dự án quy mô lớn là gì?",
                "rationale": "Đánh giá hiểu biết về kiểu dữ liệu và chất lượng mã nguồn.",
                "difficulty": "Cơ bản",
            },
        ],
        "matched": [
            {
                "question": "Bạn áp dụng Generics, Union/Intersection types, và Utility Types (như Partial, Pick, Omit) trong TypeScript như thế nào để tái sử dụng code mà vẫn đảm bảo Type-safe?",
                "rationale": "Đo lường độ thành thạo cú pháp TypeScript nâng cao.",
                "difficulty": "Nâng cao",
            },
        ],
    },
    "AWS": {
        "missing": [
            {
                "question": "Hệ thống triển khai trên Cloud. Bạn đã từng làm việc với dịch vụ Cloud nào (AWS, GCP, Azure)? Bạn hiểu gì về các dịch vụ điện toán (EC2/ECS) và lưu trữ (S3)?",
                "rationale": "Kiểm tra khả năng thích ứng hạ tầng đám mây.",
                "difficulty": "Cơ bản",
            },
        ],
        "matched": [
            {
                "question": "Bạn đã cấu hình và vận hành những dịch vụ AWS nào trong thực tế? Bạn kiểm soát chi phí và bảo mật IAM policy theo nguyên tắc Least Privilege thế nào?",
                "rationale": "Đánh giá kinh nghiệm quản trị và bảo mật hạ tầng Cloud.",
                "difficulty": "Thực chiến",
            },
        ],
    },
}

JOB_ROLE_SITUATIONAL_QUESTIONS: dict[str, list[dict[str, str]]] = {
    "AI": [
        {
            "question": "Hãy kể về một mô hình hoặc pipeline AI bạn từng xây dựng gặp khó khăn khi đưa từ môi trường nghiên cứu (Jupyter Notebook) ra môi trường sản xuất (Production). Bạn đã giải quyết vấn đề đó thế nào?",
            "rationale": "Đánh giá tư duy MLOps và khả năng triển khai thực tế.",
            "difficulty": "Thực chiến",
        },
        {
            "question": "Khi mô hình AI dự đoán sai hoặc cho kết quả thiên lệch (bias), bạn thiết lập cơ chế giám sát (monitoring) và thu thập phản hồi thế nào?",
            "rationale": "Đo lường đạo đức AI và kiểm soát rủi ro trong sản phẩm.",
            "difficulty": "Nâng cao",
        },
    ],
    "Backend": [
        {
            "question": "Nếu một API có lượng truy cập đột biến (spikes) tăng gấp 10 lần trong giờ cao điểm, bạn sẽ thiết kế giải pháp chống quá tải (rate limiting, queue, cache) ra sao?",
            "rationale": "Kiểm tra tư duy thiết kế hệ thống chịu tải cao.",
            "difficulty": "Nâng cao",
        },
        {
            "question": "Hãy chia sẻ về một lần hệ thống bị lỗi dữ liệu (Data Inconsistency) hoặc xung đột Transaction khi nhiều người cùng thao tác đồng thời. Cách bạn điều tra và khắc phục?",
            "rationale": "Đánh giá kinh nghiệm debug và tư duy xử lý sự cố.",
            "difficulty": "Thực chiến",
        },
    ],
    "Data": [
        {
            "question": "Khi nguồn dữ liệu đầu vào bị thiếu trường, sai định dạng hoặc trùng lặp bất thường, bạn thiết kế pipeline kiểm định chất lượng (Data Quality Check) tự động như thế nào?",
            "rationale": "Kiểm tra kỹ năng xử lý dữ liệu bẩn và xây dựng data pipeline tin cậy.",
            "difficulty": "Thực chiến",
        },
    ],
}


def generate_interview_questions(
    *,
    job_title: str,
    matched_skills: Sequence[str],
    missing_skills: Sequence[str],
    limit_missing: int = 4,
    limit_matched: int = 4,
) -> list[InterviewQuestion]:
    """Generate structured, explainable interview questions for HR and hiring team."""
    questions: list[InterviewQuestion] = []

    # 1. Questions for Missing Skills (priority: identify learning capability & bridge gap)
    for skill in missing_skills[:limit_missing]:
        bank_entry = SKILL_QUESTION_BANK.get(skill)
        if bank_entry and "missing" in bank_entry:
            for item in bank_entry["missing"]:
                questions.append(
                    InterviewQuestion(
                        category="MISSING_SKILL",
                        skill=skill,
                        question=item["question"],
                        rationale=item["rationale"],
                        difficulty=item["difficulty"],
                    )
                )
        else:
            questions.append(
                InterviewQuestion(
                    category="MISSING_SKILL",
                    skill=skill,
                    question=(
                        f"Vị trí tuyển dụng yêu cầu kỹ năng '{skill}', tuy nhiên CV chưa đề cập chi tiết. "
                        f"Bạn đã từng có kinh nghiệm tiếp cận, làm việc hoặc tự nghiên cứu về '{skill}' chưa? "
                        f"Lộ trình bạn thích nghi với công nghệ này trong 30 ngày đầu sẽ như thế nào?"
                    ),
                    rationale=f"Đánh giá thái độ học hỏi và khả năng bù đắp kỹ năng thiếu ({skill}).",
                    difficulty="Cơ bản",
                )
            )

    # 2. Questions for Matched Skills (verify real depth of experience)
    for skill in matched_skills[:limit_matched]:
        bank_entry = SKILL_QUESTION_BANK.get(skill)
        if bank_entry and "matched" in bank_entry:
            for item in bank_entry["matched"]:
                questions.append(
                    InterviewQuestion(
                        category="MATCHED_SKILL",
                        skill=skill,
                        question=item["question"],
                        rationale=item["rationale"],
                        difficulty=item["difficulty"],
                    )
                )
        else:
            questions.append(
                InterviewQuestion(
                    category="MATCHED_SKILL",
                    skill=skill,
                    question=(
                        f"Trong các dự án trước đây sử dụng '{skill}', bài toán kỹ thuật phức tạp nhất bạn từng giải quyết là gì? "
                        f"Hãy chia sẻ một quyết định kỹ thuật liên quan đến '{skill}' mà bạn thấy tự hào nhất."
                    ),
                    rationale=f"Xác thực mức độ thành thạo thực tế với kỹ năng '{skill}' ghi trên CV.",
                    difficulty="Thực chiến",
                )
            )

    # 3. Situational questions based on Job Title
    title_upper = (job_title or "").upper()
    role_key = "Backend" if "BACKEND" in title_upper else "AI" if "AI" in title_upper or "DATA" in title_upper else "Backend"
    for item in JOB_ROLE_SITUATIONAL_QUESTIONS.get(role_key, []):
        questions.append(
            InterviewQuestion(
                category="SITUATIONAL",
                skill=role_key,
                question=item["question"],
                rationale=item["rationale"],
                difficulty=item["difficulty"],
            )
        )

    return questions


def serialize_questions(questions: Sequence[InterviewQuestion]) -> list[dict[str, str]]:
    """Convert InterviewQuestion dataclasses into JSON-serializable dicts."""
    return [
        {
            "category": q.category,
            "skill": q.skill,
            "question": q.question,
            "rationale": q.rationale,
            "difficulty": q.difficulty,
        }
        for q in questions
    ]


def questions_for_analysis(
    *,
    stored_questions: Sequence[dict] | None,
    job_title: str,
    matched_skills: Sequence[str],
    missing_skills: Sequence[str],
) -> list[InterviewQuestion]:
    """Return persisted LLM/rule questions if present, otherwise generate rule-based ones."""
    if stored_questions:
        restored: list[InterviewQuestion] = []
        for item in stored_questions:
            if not isinstance(item, dict):
                continue
            question_text = str(item.get("question") or "").strip()
            if not question_text:
                continue
            restored.append(
                InterviewQuestion(
                    category=str(item.get("category") or "MATCHED_SKILL"),
                    skill=str(item.get("skill") or "Chuyên môn"),
                    question=question_text,
                    rationale=str(item.get("rationale") or ""),
                    difficulty=str(item.get("difficulty") or "Thực chiến"),
                )
            )
        if restored:
            return restored
    return generate_interview_questions(
        job_title=job_title,
        matched_skills=matched_skills,
        missing_skills=missing_skills,
    )
