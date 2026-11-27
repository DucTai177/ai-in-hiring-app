from __future__ import annotations

import pytest
from sqlalchemy import select

from src.auth.authentication import (
    AuthenticationError,
    authenticate,
    create_session_token,
    hash_password,
    revoke_session_token,
    set_active,
    set_password,
    verify_password,
    verify_session_token,
)
from src.auth.permissions import (
    PermissionDenied,
    ResourceNotFound,
    can_view_pii,
    get_scoped_application,
    has_permission,
    mask_email,
    mask_name,
    mask_phone,
    redact_text_pii,
    role_names,
    scoped_job_ids,
    user_permissions,
)
from src.database.models import Application, User
from src.database.seed import DEMO_ACCOUNTS


def _user(session, username):
    return session.scalar(select(User).where(User.username == username))


def test_password_hashing_and_verification():
    hashed = hash_password("StrongPass123")
    assert hashed != "StrongPass123"
    assert verify_password("StrongPass123", hashed)
    assert not verify_password("wrong", hashed)
    with pytest.raises(AuthenticationError):
        hash_password("short")
    with pytest.raises(AuthenticationError):
        hash_password("x" * 80)


def test_demo_accounts_authenticate(demo_session):
    for account in DEMO_ACCOUNTS:
        user = authenticate(demo_session, account["username"], account["password"])
        assert user is not None, account["username"]
        assert user.username == account["username"]
    assert authenticate(demo_session, "hr", "wrong") is None
    assert authenticate(demo_session, "missing", "anything") is None


def test_inactive_user_cannot_authenticate(demo_session):
    user = _user(demo_session, "hr")
    set_active(demo_session, user, False)
    demo_session.commit()
    assert authenticate(demo_session, "hr", "Hr@12345") is None
    set_active(demo_session, user, True)
    demo_session.commit()


def test_role_permission_matrix(demo_session):
    hr = _user(demo_session, "hr")
    hm = _user(demo_session, "hiring")
    admin = _user(demo_session, "admin")
    auditor = _user(demo_session, "auditor")

    assert role_names(hr) == {"HR_MANAGER"}
    assert has_permission(hr, "review_ai")
    assert has_permission(hr, "import_data")
    assert not has_permission(hr, "manage_users")
    assert not has_permission(hr, "view_audit")
    assert has_permission(hr, "view_pii")

    assert has_permission(hm, "add_notes")
    assert has_permission(hm, "view_cv")
    assert not has_permission(hm, "review_ai")
    assert not has_permission(hm, "update_pipeline")
    assert not has_permission(hm, "import_data")
    assert not has_permission(hm, "view_pii")

    assert len(user_permissions(admin)) == len(user_permissions(hr)) + 2
    assert has_permission(auditor, "view_audit")
    assert not has_permission(auditor, "view_dashboard")
    assert not has_permission(auditor, "view_candidates")
    assert not has_permission(auditor, "view_pii")


def test_hiring_manager_job_scope(demo_session):
    hm = _user(demo_session, "hiring")
    hr = _user(demo_session, "hr")
    scope = scoped_job_ids(demo_session, hm)
    assert scope is not None and len(scope) == 2
    assert scoped_job_ids(demo_session, hr) is None

    ai_app = demo_session.scalar(select(Application).where(Application.job_id == scope[0]))
    backend_app = demo_session.scalar(
        select(Application).join(Application.job).where(Application.job.has(department="Engineering"))
    )
    assert get_scoped_application(demo_session, hm, ai_app.application_id) is not None
    with pytest.raises(PermissionDenied):
        get_scoped_application(demo_session, hm, backend_app.application_id)

    with pytest.raises(ResourceNotFound):
        get_scoped_application(demo_session, hr, 999999)


def test_pii_masking_and_permissions(demo_session):
    hr = _user(demo_session, "hr")
    hm = _user(demo_session, "hiring")
    assert can_view_pii(hr)
    assert not can_view_pii(hm)
    assert mask_email("an.nguyen@example.com") == "a********@example.com"
    assert mask_phone("0901234567") == "*******567"
    assert "***" in mask_name("Nguyễn Văn An")
    redacted = redact_text_pii("Email: tung.phamthanh@example.com | 0900 000 004 | 2016 - 2020")
    assert "tung.phamthanh@example.com" not in redacted
    assert "0900 000 004" not in redacted
    assert "*******004" in redacted
    assert "2016 - 2020" in redacted


def test_session_token_lifecycle_and_invalidation(demo_session):
    hr = _user(demo_session, "hr")
    token = create_session_token(hr)
    restored = verify_session_token(demo_session, token)
    assert restored is not None and restored.user_id == hr.user_id

    # Tampered signature or user_id is rejected.
    parts = token.split(".")
    bad_sig = ".".join([parts[0], parts[1], parts[2], "0" * 64])
    bad_uid = ".".join(["99999", parts[1], parts[2], parts[3]])
    assert verify_session_token(demo_session, bad_sig) is None
    assert verify_session_token(demo_session, bad_uid) is None
    assert verify_session_token(demo_session, "invalid-token") is None

    # Expired token is rejected.
    expired = create_session_token(hr, ttl_seconds=-5)
    assert verify_session_token(demo_session, expired) is None

    # Logout revocation immediately invalidates the token.
    revoke_session_token(token)
    assert verify_session_token(demo_session, token) is None

    # Deactivating or changing password invalidates older tokens.
    fresh = create_session_token(hr)
    set_active(demo_session, hr, False)
    demo_session.commit()
    assert verify_session_token(demo_session, fresh) is None

    set_active(demo_session, hr, True)
    old_hash = hr.password_hash
    set_password(demo_session, hr, "NewPass@123")
    demo_session.commit()
    assert verify_session_token(demo_session, fresh) is None

    # Restore original password hash for downstream tests.
    hr.password_hash = old_hash
    demo_session.commit()
