"""CV analysis: secure upload, local extraction, skill matching and human review."""

from __future__ import annotations

import hashlib
import html
import re

import pandas as pd
import streamlit as st
from sqlalchemy import select

from src import config
from src.audit.audit_logger import safe_log_action
from src.auth.permissions import (
    PermissionDenied,
    can_access_job,
    can_view_pii,
    has_permission,
    mask_email,
    mask_phone,
    redact_text_pii,
)
from src.constants import (
    PERM_ANALYZE_CV,
    PERM_MANAGE_CANDIDATES,
    PERM_REVIEW_AI,
    PERM_VIEW_AI_RESULT,
    PERM_VIEW_CV,
    REVIEW_DECISIONS,
    REVIEW_STATUS_LABELS,
)
from src.cv_analysis.ollama_analyzer import check_ollama_status
from src.cv_analysis.pdf_extractor import (
    UploadValidationError,
    resolve_storage_path,
    validate_pdf_upload,
)
from src.cv_analysis.question_generator import questions_for_analysis
from src.cv_analysis.resume_matcher import score_label
from src.cv_analysis.service import reanalyze_document, review_analysis, upload_and_analyze_cv
from src.cv_analysis.skills_extractor import summarize_sections
from src.database.connection import new_session
from src.database.models import CandidateDocument
from src.database.queries import (
    analyses_for_application,
    application_display,
    create_application,
    documents_for_application,
    list_applications,
    list_candidates,
    list_jobs,
    required_skills,
    reviews_for_analysis,
)
from src.ui.common import format_datetime, page_header, page_setup

DECISION_LABELS = {
    "APPROVED": "Duyệt kết quả",
    "REJECTED": "Từ chối kết quả",
    "REVISION_REQUESTED": "Yêu cầu chỉnh sửa",
}


def _audit_download(document_id: int, application_id: int, user_id: int) -> None:
    session = new_session()
    try:
        safe_log_action(
            session,
            user_id=user_id,
            action="CV_DOWNLOAD",
            resource_type="candidate_document",
            resource_id=document_id,
            metadata={"application_id": application_id},
        )
        session.commit()
    finally:
        session.close()


@st.cache_data(ttl=20, show_spinner=False)
def _cached_ollama_status():
    return check_ollama_status()


def _highlight_escaped(text: str, pattern: re.Pattern | None) -> str:
    if not pattern or not text:
        return html.escape(text)
    parts: list[str] = []
    last = 0
    for match in pattern.finditer(text):
        if match.start() > last:
            parts.append(html.escape(text[last : match.start()]))
        parts.append(
            '<mark style="background:#fef08a;color:#0f172a;padding:1px 4px;'
            'border-radius:4px;font-weight:600;">'
            f"{html.escape(match.group(0))}</mark>"
        )
        last = match.end()
    if last < len(text):
        parts.append(html.escape(text[last:]))
    return "".join(parts)


def _format_cv_document_html(raw_text: str, *, highlight_terms: list[str] | None = None) -> str:
    cleaned_terms = sorted(
        {term.strip() for term in (highlight_terms or []) if term and term.strip()},
        key=len,
        reverse=True,
    )
    pattern = (
        re.compile("|".join(re.escape(term) for term in cleaned_terms), re.IGNORECASE)
        if cleaned_terms
        else None
    )

    blocks: list[str] = []
    saw_first_line = False
    for line in (raw_text or "").splitlines():
        stripped = line.strip()
        if not stripped:
            blocks.append('<div style="height:0.45rem;"></div>')
            continue

        if not saw_first_line:
            saw_first_line = True
            blocks.append(
                '<div style="font-size:1.15rem;font-weight:700;color:#0f2b46;margin-bottom:0.2rem;">'
                f"{_highlight_escaped(stripped, pattern)}</div>"
            )
            continue

        is_upper_heading = (
            3 <= len(stripped) <= 55
            and stripped.isupper()
            and any(ch.isalpha() for ch in stripped)
        )
        is_colon_heading = 3 <= len(stripped) <= 45 and stripped.endswith(":") and len(stripped.split()) <= 6
        if is_upper_heading or is_colon_heading:
            blocks.append(
                '<div style="margin:0.85rem 0 0.35rem 0;padding:0.3rem 0.7rem;'
                "background:#eef5f9;border-left:4px solid #1d7a8c;border-radius:0 6px 6px 0;"
                'font-weight:700;font-size:0.92rem;color:#0f2b46;letter-spacing:0.02em;">'
                f"{_highlight_escaped(stripped, pattern)}</div>"
            )
            continue

        if stripped.startswith(("•", "-", "*", "+")) and len(stripped) > 1:
            body_text = stripped.lstrip("•-*+ ").strip()
            blocks.append(
                '<div style="padding-left:0.9rem;margin:0.22rem 0;color:#1e293b;line-height:1.6;">'
                f"• {_highlight_escaped(body_text, pattern)}</div>"
            )
            continue

        blocks.append(
            '<div style="margin:0.18rem 0;color:#334155;line-height:1.6;">'
            f"{_highlight_escaped(stripped, pattern)}</div>"
        )

    return (
        '<div style="background:#ffffff;border:1px solid #cbd5e1;border-radius:12px;'
        "padding:1.15rem 1.4rem;max-height:440px;overflow-y:auto;"
        'box-shadow:inset 0 1px 3px rgba(15,23,42,0.04);font-size:0.94rem;">'
        f"{''.join(blocks)}</div>"
    )


user, db = page_setup("Phân tích CV", "📄", PERM_VIEW_CV)
page_header(
    "Phân tích CV & kiểm duyệt AI",
    "Trích xuất văn bản PDF cục bộ, dùng Local LLM (Ollama) tóm tắt & sinh câu hỏi hoặc fallback từ điển/regex, để HR duyệt kết quả.",
    "📄",
)

ollama_status = _cached_ollama_status()
if ollama_status.available:
    st.success(
        f"🟢 **Động cơ AI:** Ollama Local LLM đang hoạt động (Model: `{ollama_status.active_model}` tại `{ollama_status.base_url}`) "
        "— Đọc hiểu ngữ cảnh CV, tóm tắt và đặt câu hỏi phỏng vấn cục bộ."
    )
else:
    st.info(
        f"🟡 **Động cơ AI:** Đang chạy chế độ dự phòng `{config.CV_METHOD_VERSION}` ({ollama_status.reason})"
    )
    with st.expander("⚙️ Hướng dẫn bật mô hình AI thật với Ollama (chạy Offline trên máy)", expanded=False):
        st.markdown(
            "1. Cài Ollama cho Windows (`winget install Ollama.Ollama` hoặc tải từ `ollama.com`).\n"
            f"2. Tải mô hình ngôn ngữ về máy:\n```powershell\nollama pull {config.OLLAMA_MODEL}\n```\n"
            "3. Tải lại trang (F5) — hệ thống sẽ tự nhận diện và dùng AI thật ngay lập tức."
        )

try:
    applications = list_applications(db, user, limit=1000)

    with st.sidebar:
        st.markdown("### 📄 Chọn hồ sơ")
        if has_permission(user, PERM_MANAGE_CANDIDATES):
            all_candidates = list_candidates(db, user)
            active_jobs = list_jobs(db, user, active_only=True)
            if all_candidates and active_jobs:
                sorted_candidates = sorted(
                    all_candidates,
                    key=lambda c: (len(c.applications) > 0, -c.candidate_id),
                )
                cand_map = {c.candidate_id: c for c in sorted_candidates}
                job_map = {j.job_id: j for j in active_jobs}
                has_unassigned = any(len(c.applications) == 0 for c in sorted_candidates)
                with st.expander("➕ Gắn vị trí cho ứng viên", expanded=has_unassigned):
                    with st.form("cv_quick_attach_job", clear_on_submit=False):
                        attach_cand_id = st.selectbox(
                            "Ứng viên",
                            options=[c.candidate_id for c in sorted_candidates],
                            format_func=lambda cid: (
                                f"🆕 #{cid} · {cand_map[cid].full_name} (chưa có vị trí)"
                                if len(cand_map[cid].applications) == 0
                                else f"#{cid} · {cand_map[cid].full_name}"
                            ),
                            key="cv_attach_cand",
                        )
                        attach_job_id = st.selectbox(
                            "Vị trí ứng tuyển",
                            options=[j.job_id for j in active_jobs],
                            format_func=lambda jid: f"{job_map[jid].job_title} ({job_map[jid].department or '—'})",
                            key="cv_attach_job",
                        )
                        attach_btn = st.form_submit_button("Tạo hồ sơ & chọn ngay", width="stretch")
                    if attach_btn:
                        try:
                            new_app = create_application(
                                db,
                                user=user,
                                candidate=cand_map[attach_cand_id],
                                job=job_map[attach_job_id],
                                source_name="Trực tiếp",
                            )
                        except (PermissionDenied, ValueError) as exc:
                            st.error(str(exc))
                        else:
                            st.session_state["cv_application"] = new_app.application_id
                            st.success(f"Đã tạo hồ sơ #{new_app.application_id} cho {cand_map[attach_cand_id].full_name}.")
                            st.rerun()

        if not applications:
            st.info("Chưa có hồ sơ ứng tuyển nào.")
            st.stop()

        search = st.text_input("Tìm ứng viên / vị trí", key="cv_search")
        filtered = [
            application
            for application in applications
            if not search
            or search.lower() in application.candidate.full_name.lower()
            or search.lower() in application.job.job_title.lower()
        ]
        if not filtered:
            st.warning("Không tìm thấy hồ sơ phù hợp.")
            st.stop()
        application_id = st.selectbox(
            "Hồ sơ ứng tuyển",
            [application.application_id for application in filtered],
            format_func=lambda app_id: application_display(db, next(a for a in filtered if a.application_id == app_id)),
            key="cv_application",
        )

    application = next(app for app in filtered if app.application_id == application_id)
    can_pii = can_view_pii(user)
    st.subheader(f"👤 {application.candidate.full_name} — {application.job.job_title}")
    contact = (
        f"Email: {application.candidate.email or '—'} · Điện thoại: {application.candidate.phone or '—'}"
        if can_pii
        else f"Email: {mask_email(application.candidate.email)} · Điện thoại: {mask_phone(application.candidate.phone)}"
    )
    st.caption(f"{contact} · Nguồn: {application.source_name or '—'}")
    if not can_pii:
        st.caption("Thông tin nhận dạng đã được che theo quyền.")

    skills = required_skills(db, application.job_id)
    with st.expander("🎯 Kỹ năng yêu cầu của vị trí", expanded=False):
        if not skills:
            st.warning("Vị trí chưa cấu hình kỹ năng yêu cầu → điểm khớp sẽ là N/A (NOT_SCORABLE), không mặc định 100%.")
        else:
            st.dataframe(
                pd.DataFrame(
                    [
                        {
                            "Kỹ năng": skill.skill_name,
                            "Trọng số": float(skill.importance),
                            "Bắt buộc": "Có" if skill.is_required else "Ưu tiên",
                        }
                        for skill in skills
                    ]
                ),
                hide_index=True,
                width="stretch",
            )

    # Upload & analyze -----------------------------------------------------
    if has_permission(user, PERM_ANALYZE_CV):
        with st.expander("📤 Tải CV PDF lên và phân tích", expanded=not bool(analyses_for_application(db, application_id))):
            st.caption("Chỉ nhận PDF có lớp văn bản, tối đa 8 MB. Tệp được lưu với tên ngẫu nhiên trong vùng riêng tư.")
            with st.form("cv_upload_form"):
                uploaded = st.file_uploader("Chọn tệp CV PDF", type=["pdf"], key="cv_upload")
                use_llm = st.checkbox(
                    f"Phân tích chuyên sâu bằng Local LLM (Ollama: {ollama_status.active_model or config.OLLAMA_MODEL})",
                    value=ollama_status.available,
                    disabled=not ollama_status.available,
                    help="Tóm tắt CV tự nhiên và sinh câu hỏi phỏng vấn riêng theo nội dung dự án trên máy cục bộ.",
                )
                submitted = st.form_submit_button("Tải lên & phân tích", type="primary")
            if submitted:
                if uploaded is None:
                    st.warning("Vui lòng chọn tệp PDF.")
                else:
                    try:
                        file_bytes = uploaded.getvalue()
                        validate_pdf_upload(uploaded.name, file_bytes, uploaded.type)
                        file_hash = hashlib.sha256(file_bytes).hexdigest()
                        existing_doc = db.scalar(
                            select(CandidateDocument)
                            .where(
                                CandidateDocument.application_id == application.application_id,
                                CandidateDocument.sha256_hash == file_hash,
                            )
                            .order_by(CandidateDocument.uploaded_at.desc())
                            .limit(1)
                        )
                        if existing_doc and existing_doc.analyses:
                            latest = existing_doc.analyses[-1]
                            already_llm = (latest.method_version or "").startswith("ollama:")
                            if use_llm and ollama_status.available and not already_llm:
                                with st.spinner("Đang phân tích lại CV đã lưu bằng Local LLM Ollama..."):
                                    analysis = reanalyze_document(
                                        db,
                                        user=user,
                                        application=application,
                                        document=existing_doc,
                                        use_llm=True,
                                    )
                            else:
                                analysis = latest
                                st.session_state["cv_analysis_focus"] = analysis.analysis_id
                                st.info(f"Tệp CV này đã được phân tích trước đó (Lần #{analysis.analysis_id}). Đang hiển thị kết quả gần nhất.")
                                st.rerun()
                        else:
                            spinner_msg = (
                                f"Đang lưu tệp và phân tích CV bằng Ollama ({ollama_status.active_model})..."
                                if (use_llm and ollama_status.available)
                                else "Đang lưu tệp, trích xuất văn bản và đối chiếu kỹ năng..."
                            )
                            with st.spinner(spinner_msg):
                                analysis = upload_and_analyze_cv(
                                    db,
                                    user=user,
                                    application=application,
                                    filename=uploaded.name,
                                    data=file_bytes,
                                    mime_type=uploaded.type,
                                    use_llm=use_llm,
                                )
                    except UploadValidationError as exc:
                        st.error(str(exc))
                    except PermissionDenied as exc:
                        st.error(str(exc))
                    except Exception as exc:
                        st.error(f"Không xử lý được CV: {exc}")
                    else:
                        st.session_state["cv_analysis_focus"] = analysis.analysis_id
                        if analysis.processing_status == "NEEDS_OCR":
                            st.warning("PDF không có lớp văn bản. Đã ghi nhận NEEDS_OCR; cần OCR trước khi chấm điểm.")
                        elif analysis.processing_status == "FAILED":
                            st.error(f"Phân tích thất bại: {analysis.processing_error}")
                        else:
                            st.success(f"Đã phân tích CV ({analysis.method_version}) và lưu kết quả chờ HR duyệt.")
                        st.rerun()

    analyses = analyses_for_application(db, application_id)
    documents = documents_for_application(db, application_id)

    if analyses and has_permission(user, PERM_VIEW_AI_RESULT):
        log_key = f"ai_view_cv_{application_id}"
        if log_key not in st.session_state:
            safe_log_action(
                db,
                user_id=user.user_id,
                action="AI_RESULT_VIEWED",
                resource_type="application",
                resource_id=application_id,
                metadata={"analysis_count": len(analyses)},
            )
            db.commit()
            st.session_state[log_key] = True

    valid_ids = [a.analysis_id for a in analyses]
    focus_id = st.session_state.pop("cv_analysis_focus", None)
    if focus_id in valid_ids:
        st.session_state["cv_analysis_select"] = focus_id
        st.session_state["cv_analysis_questions_select"] = focus_id
        st.session_state["review_analysis_select"] = focus_id
    else:
        for widget_key in ("cv_analysis_select", "cv_analysis_questions_select", "review_analysis_select"):
            if st.session_state.get(widget_key) not in valid_ids:
                st.session_state.pop(widget_key, None)

    tab_result, tab_questions, tab_review, tab_docs = st.tabs([
        "🤖 Kết quả phân tích & Tóm tắt",
        "💡 Gợi ý câu hỏi phỏng vấn",
        "✅ Kiểm duyệt của HR",
        "📎 Tài liệu CV",
    ])

    with tab_result:
        if not analyses:
            st.info("Chưa có kết quả phân tích cho hồ sơ này.")
        else:
            ids = [analysis.analysis_id for analysis in analyses]
            selected_analysis_id = st.selectbox(
                "Chọn lần phân tích",
                ids,
                format_func=lambda analysis_id: next(
                    f"#{analysis_id} · {format_datetime(a.created_at)} · {REVIEW_STATUS_LABELS.get(a.review_status, a.review_status)}"
                    for a in analyses
                    if a.analysis_id == analysis_id
                ),
                key="cv_analysis_select",
            )
            analysis = next(a for a in analyses if a.analysis_id == selected_analysis_id)
            score = float(analysis.skill_match_score) if analysis.skill_match_score is not None else None
            left, right = st.columns([1, 2])
            with left:
                st.metric("Điểm khớp kỹ năng", "N/A" if score is None else f"{score:.2f}%")
                if analysis.processing_status == "NOT_SCORABLE":
                    st.info("Vị trí chưa cấu hình kỹ năng → NOT_SCORABLE.")
                else:
                    st.progress(min(max((score or 0) / 100, 0.0), 1.0))
                    st.caption(score_label(score, analysis.processing_status))
                st.markdown(f"**Xử lý:** `{analysis.processing_status}`")
                st.markdown(f"**Kiểm duyệt:** {REVIEW_STATUS_LABELS.get(analysis.review_status, analysis.review_status)}")
                st.caption(f"Phương pháp: {analysis.method_version or '—'} · {format_datetime(analysis.created_at)}")
            with right:
                if analysis.processing_error:
                    st.warning(analysis.processing_error)
                st.markdown("**Kỹ năng tìm thấy trong CV**")
                if analysis.skills_extracted:
                    found_badges = " ".join(
                        f'<span style="display:inline-block;background:#f0fdf4;color:#15803d;'
                        f'border:1px solid #bbf7d0;border-radius:6px;padding:2px 8px;'
                        f'margin:2px 4px 2px 0;font-size:0.84rem;font-weight:600;">'
                        f"{html.escape(skill)}</span>"
                        for skill in analysis.skills_extracted
                    )
                    st.markdown(found_badges, unsafe_allow_html=True)
                else:
                    st.caption("Không có kỹ năng nào khớp từ điển.")
                st.markdown("**Kỹ năng còn thiếu so với vị trí**")
                if analysis.missing_skills:
                    missing_badges = " ".join(
                        f'<span style="display:inline-block;background:#fef2f2;color:#dc2626;'
                        f'border:1px solid #fecaca;border-radius:6px;padding:2px 8px;'
                        f'margin:2px 4px 2px 0;font-size:0.84rem;font-weight:600;">'
                        f"{html.escape(skill)}</span>"
                        for skill in analysis.missing_skills
                    )
                    st.markdown(missing_badges, unsafe_allow_html=True)
                else:
                    st.caption("Không thiếu kỹ năng nào (hoặc vị trí chưa cấu hình).")

            st.divider()

            is_llm = (analysis.method_version or "").startswith("ollama:")
            exp_text = analysis.experience_summary
            proj_text = analysis.projects_summary
            if (not proj_text or proj_text.strip() in ("", "—", "-")) and analysis.extracted_text:
                _, dynamic_proj = summarize_sections(analysis.extracted_text)
                if dynamic_proj:
                    proj_text = dynamic_proj

            col_exp, col_proj = st.columns(2)
            col_exp.markdown(
                "**Tóm tắt kinh nghiệm (Ollama LLM tổng hợp)**"
                if is_llm
                else "**Tóm tắt kinh nghiệm (heuristic cục bộ)**"
            )
            col_exp.write(exp_text or "—")
            col_proj.markdown(
                "**Tóm tắt dự án & thành tựu (Ollama LLM tổng hợp)**"
                if is_llm
                else "**Tóm tắt dự án & thành tựu kỹ thuật**"
            )
            col_proj.write(proj_text or "—")
            st.caption("Tóm tắt chỉ hỗ trợ đọc nhanh; HR cần đối chiếu CV gốc. Điểm không phải xác suất trúng tuyển.")

            if (
                ollama_status.available
                and analysis.document is not None
                and analysis.processing_status not in {"NEEDS_OCR", "FAILED"}
                and has_permission(user, PERM_ANALYZE_CV)
            ):
                btn_label = (
                    f"🔄 Chạy lại phân tích Ollama ({ollama_status.active_model})"
                    if is_llm
                    else f"✨ Phân tích lại lần #{analysis.analysis_id} bằng Ollama ({ollama_status.active_model})"
                )
                if st.button(
                    btn_label,
                    key=f"upgrade_llm_{analysis.analysis_id}",
                ):
                    with st.spinner(f"Đang phân tích bằng Ollama ({ollama_status.active_model})..."):
                        upgraded = reanalyze_document(
                            db,
                            user=user,
                            application=application,
                            document=analysis.document,
                            use_llm=True,
                        )
                    st.session_state["cv_analysis_focus"] = upgraded.analysis_id
                    st.success(f"Đã tạo bản phân tích AI #{upgraded.analysis_id} ({upgraded.method_version}).")
                    st.rerun()

            # Notice for interview questions tab
            ai_questions = questions_for_analysis(
                stored_questions=getattr(analysis, "interview_questions", None),
                job_title=application.job.job_title,
                matched_skills=analysis.skills_extracted or [],
                missing_skills=analysis.missing_skills or [],
            )
            st.info(
                f"💡 Hệ thống đã tự động tạo **{len(ai_questions)} câu hỏi phỏng vấn gợi ý** bám sát CV và JD vị trí. "
                "Xem chi tiết tại tab **'💡 Gợi ý câu hỏi phỏng vấn'**."
            )

            if has_permission(user, PERM_VIEW_AI_RESULT) and analysis.extracted_text:
                show_text = st.toggle("📄 Xem văn bản CV đã trích xuất", key=f"show_text_{analysis.analysis_id}")
                if show_text:
                    viewed_key = f"cv_text_logged_{analysis.analysis_id}"
                    if viewed_key not in st.session_state:
                        safe_log_action(
                            db,
                            user_id=user.user_id,
                            action="CV_TEXT_VIEWED",
                            resource_type="ai_cv_analysis",
                            resource_id=analysis.analysis_id,
                        )
                        db.commit()
                        st.session_state[viewed_key] = True

                    raw_snippet = analysis.extracted_text[:20000]
                    display_text = raw_snippet if can_pii else redact_text_pii(raw_snippet)

                    col_kw, col_hl, col_mode = st.columns([2, 1.3, 1.2])
                    keyword = col_kw.text_input(
                        "🔎 Tìm từ khóa trong CV",
                        placeholder="🔎 Nhập từ khóa cần tìm & tô sáng...",
                        key=f"cv_kw_{analysis.analysis_id}",
                        label_visibility="collapsed",
                    )
                    highlight_skills = col_hl.checkbox(
                        "Tô sáng kỹ năng",
                        value=True,
                        key=f"cv_hl_{analysis.analysis_id}",
                    )
                    raw_mode = col_mode.checkbox(
                        "Văn bản thuần (Copy)",
                        value=False,
                        key=f"cv_raw_{analysis.analysis_id}",
                    )

                    word_count = len(display_text.split())
                    line_count = len([ln for ln in display_text.splitlines() if ln.strip()])
                    pii_note = (
                        "🔓 Hiển thị đầy đủ cho HR/Admin"
                        if can_pii
                        else "🔒 Đã tự động che Email/SĐT theo quyền"
                    )
                    st.caption(
                        f"📏 {len(display_text):,} ký tự · {word_count:,} từ · {line_count} dòng · {pii_note}"
                    )

                    if raw_mode:
                        st.code(display_text, language=None, wrap_lines=True)
                    else:
                        terms: list[str] = []
                        if keyword.strip():
                            terms.append(keyword.strip())
                        if highlight_skills and analysis.skills_extracted:
                            terms.extend(analysis.skills_extracted)
                        st.markdown(
                            _format_cv_document_html(display_text, highlight_terms=terms),
                            unsafe_allow_html=True,
                        )

    with tab_questions:
        if not analyses:
            st.info("Chưa có kết quả phân tích để gợi ý câu hỏi phỏng vấn.")
        else:
            ids = [analysis.analysis_id for analysis in analyses]
            selected_analysis_id = st.selectbox(
                "Chọn lần phân tích",
                ids,
                format_func=lambda analysis_id: next(
                    f"#{analysis_id} · {format_datetime(a.created_at)} · {REVIEW_STATUS_LABELS.get(a.review_status, a.review_status)}"
                    for a in analyses
                    if a.analysis_id == analysis_id
                ),
                key="cv_analysis_questions_select",
            )
            analysis = next(a for a in analyses if a.analysis_id == selected_analysis_id)
            questions = questions_for_analysis(
                stored_questions=getattr(analysis, "interview_questions", None),
                job_title=application.job.job_title,
                matched_skills=analysis.skills_extracted or [],
                missing_skills=analysis.missing_skills or [],
            )

            missing_q = [q for q in questions if q.category == "MISSING_SKILL"]
            matched_q = [q for q in questions if q.category == "MATCHED_SKILL"]
            situational_q = [q for q in questions if q.category == "SITUATIONAL"]

            col_q1, col_q2, col_q3 = st.columns(3)
            col_q1.metric("Tổng câu hỏi", len(questions))
            col_q2.metric("Kiểm tra kỹ năng thiếu", len(missing_q))
            col_q3.metric("Đào sâu thế mạnh", len(matched_q))

            if (analysis.method_version or "").startswith("ollama:") and getattr(analysis, "interview_questions", None):
                st.caption(
                    f"🤖 Bộ câu hỏi được **Local LLM ({analysis.method_version})** sinh riêng theo nội dung dự án trong CV và JD vị trí."
                )
            else:
                st.caption("Bộ câu hỏi được sinh theo kỹ năng khớp/thiếu giữa CV và JD vị trí (chế độ quy tắc cục bộ).")

            # Section 1: Missing skills
            if missing_q:
                st.markdown("#### 🔴 Câu hỏi kiểm tra kỹ năng còn thiếu (Missing Skills)")
                st.caption("Mục tiêu: Đánh giá khả năng tự học, tốc độ thích nghi và tư duy tiếp cận công nghệ mới của ứng viên.")
                for idx, q in enumerate(missing_q, 1):
                    with st.container(border=True):
                        st.markdown(f"**{idx}. Kỹ năng `{q.skill}`** · *Độ khó: {q.difficulty}*")
                        st.write(q.question)
                        st.caption(f"🎯 **Mục đích đánh giá:** {q.rationale}")

            # Section 2: Matched skills
            if matched_q:
                st.markdown("#### 🟢 Câu hỏi chuyên sâu kỹ năng đã có (Matched Skills)")
                st.caption("Mục tiêu: Xác thực kinh nghiệm thực chiến, tư duy tối ưu hóa và giải quyết sự cố thực tế.")
                for idx, q in enumerate(matched_q, 1):
                    with st.container(border=True):
                        st.markdown(f"**{idx}. Kỹ năng `{q.skill}`** · *Độ khó: {q.difficulty}*")
                        st.write(q.question)
                        st.caption(f"🎯 **Mục đích đánh giá:** {q.rationale}")

            # Section 3: Situational
            if situational_q:
                st.markdown(f"#### 🎯 Câu hỏi tình huống nghiệp vụ ({application.job.job_title})")
                for idx, q in enumerate(situational_q, 1):
                    with st.container(border=True):
                        st.markdown(f"**{idx}. Tình huống chuyên môn** · *Độ khó: {q.difficulty}*")
                        st.write(q.question)
                        st.caption(f"🎯 **Mục đích đánh giá:** {q.rationale}")

            # Export questions as text
            all_questions_text = [
                f"=== BỘ CÂU HỎI PHỎNG VẤN GỢI Ý BỞI AI ===",
                f"Ứng viên: {application.candidate.full_name}",
                f"Vị trí: {application.job.job_title}",
                f"Ngày tạo: {format_datetime(analysis.created_at)}",
                "",
            ]
            for idx, q in enumerate(questions, 1):
                all_questions_text.append(f"{idx}. [{q.category} - {q.skill}] ({q.difficulty})")
                all_questions_text.append(f"Câu hỏi: {q.question}")
                all_questions_text.append(f"Mục đích: {q.rationale}\n")

            st.download_button(
                label="📥 Tải bộ câu hỏi phỏng vấn (.txt)",
                data="\n".join(all_questions_text),
                file_name=f"cau_hoi_phong_van_{application.candidate.full_name.lower().replace(' ', '_')}.txt",
                mime="text/plain",
            )

    with tab_review:
        if not has_permission(user, PERM_REVIEW_AI):
            st.info("Chỉ HR Manager/Admin được duyệt kết quả AI. Hiring Manager có thể xem và thêm nhận xét ở Pipeline.")
        elif not analyses:
            st.info("Chưa có kết quả AI để kiểm duyệt.")
        else:
            review_analysis_id = st.selectbox(
                "Chọn kết quả cần kiểm duyệt",
                [analysis.analysis_id for analysis in analyses],
                format_func=lambda analysis_id: next(
                    f"#{analysis_id} · {REVIEW_STATUS_LABELS.get(a.review_status, a.review_status)} · {format_datetime(a.created_at)}"
                    for a in analyses
                    if a.analysis_id == analysis_id
                ),
                key="review_analysis_select",
            )
            analysis = next(a for a in analyses if a.analysis_id == review_analysis_id)
            st.markdown(
                f"Trạng thái hiện tại: **{REVIEW_STATUS_LABELS.get(analysis.review_status, analysis.review_status)}**"
            )
            with st.form("review_form"):
                decision = st.radio(
                    "Quyết định",
                    REVIEW_DECISIONS,
                    format_func=lambda value: DECISION_LABELS.get(value, value),
                    horizontal=True,
                )
                note = st.text_area("Ghi chú kiểm duyệt", max_chars=2000)
                review_submit = st.form_submit_button("Lưu quyết định", type="primary")
            if review_submit:
                try:
                    review_analysis(db, user=user, analysis=analysis, decision=decision, note=note)
                except (PermissionDenied, ValueError) as exc:
                    st.error(str(exc))
                else:
                    st.success("Đã lưu quyết định kiểm duyệt và ghi audit log.")
                    st.rerun()

            reviews = reviews_for_analysis(db, analysis.analysis_id)
            if reviews:
                st.markdown("#### Lịch sử kiểm duyệt")
                st.dataframe(
                    pd.DataFrame(
                        [
                            {
                                "Thời điểm": format_datetime(review.created_at),
                                "Người duyệt": review.reviewer.full_name if review.reviewer else "—",
                                "Quyết định": DECISION_LABELS.get(review.decision, review.decision),
                                "Ghi chú": review.review_note or "",
                            }
                            for review in reviews
                        ]
                    ),
                    hide_index=True,
                    width="stretch",
                )

    with tab_docs:
        if not documents:
            st.info("Chưa có tài liệu CV nào.")
        else:
            for document in documents:
                cols = st.columns([3, 1, 1])
                cols[0].markdown(
                    f"**{document.original_filename}**  \n"
                    f"<span class='muted'>{document.file_size_bytes:,} bytes · {format_datetime(document.uploaded_at)}</span>",
                    unsafe_allow_html=True,
                )
                try:
                    path = resolve_storage_path(document.storage_key)
                    data = path.read_bytes() if path.exists() else None
                except UploadValidationError:
                    data = None
                if data is None:
                    cols[1].warning("Tệp không còn")
                else:
                    cols[1].download_button(
                        "⬇️ Tải CV",
                        data=data,
                        file_name=document.original_filename,
                        mime=document.mime_type,
                        key=f"download_{document.document_id}",
                        on_click=_audit_download,
                        args=(document.document_id, application_id, user.user_id),
                    )
                if has_permission(user, PERM_ANALYZE_CV):
                    if cols[2].button("🔄 Phân tích lại", key=f"reanalyze_{document.document_id}"):
                        try:
                            analysis = reanalyze_document(db, user=user, application=application, document=document)
                        except (PermissionDenied, UploadValidationError) as exc:
                            st.error(str(exc))
                        else:
                            st.session_state["cv_analysis_focus"] = analysis.analysis_id
                            st.success(f"Đã tạo phân tích #{analysis.analysis_id}.")
                            st.rerun()
finally:
    db.close()
