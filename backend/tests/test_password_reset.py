from types import SimpleNamespace
from uuid import uuid4

import pytest
from fastapi import HTTPException

from app.api import auth
from app.schemas.auth import ForgotPasswordRequest


class FakeDatabase:
    def __init__(self, scalar_results):
        self.scalar_results = list(scalar_results)
        self.added = []
        self.executed = []
        self.flushed = False
        self.committed = False
        self.commit_calls = 0
        self.rolled_back = False

    async def scalar(self, statement):
        return self.scalar_results.pop(0)

    async def execute(self, statement):
        self.executed.append(statement)

    def add(self, value):
        self.added.append(value)

    async def flush(self):
        self.flushed = True

    async def commit(self):
        self.committed = True
        self.commit_calls += 1

    async def rollback(self):
        self.rolled_back = True


@pytest.mark.asyncio
async def test_forgot_password_unknown_account_returns_generic_message(monkeypatch):
    called = {"sent": False}

    async def should_not_send(*args, **kwargs):
        called["sent"] = True

    monkeypatch.setattr(auth, "send_password_reset_email", should_not_send)
    monkeypatch.setattr(
        auth,
        "settings",
        SimpleNamespace(password_reset_email_ready=True, frontend_url="https://bharatvoice.example"),
    )
    db = FakeDatabase([None])

    result = await auth.forgot_password(ForgotPasswordRequest(email="unknown@example.com"), db)

    assert result == {"message": auth.GENERIC_RESET_MESSAGE}
    assert not called["sent"]
    assert not db.added


@pytest.mark.asyncio
async def test_forgot_password_delivery_failure_does_not_reveal_existing_account(monkeypatch):
    user = SimpleNamespace(id=uuid4(), email="reader@example.com", full_name="Reader")
    db = FakeDatabase([user, 0])
    sent = {}

    async def fail_delivery(email, full_name, reset_url):
        sent.update({"email": email, "url": reset_url})
        raise HTTPException(status_code=502, detail="mail provider unavailable")

    monkeypatch.setattr(auth, "send_password_reset_email", fail_delivery)
    monkeypatch.setattr(
        auth,
        "settings",
        SimpleNamespace(password_reset_email_ready=True, frontend_url="https://bharatvoice.example"),
    )

    result = await auth.forgot_password(ForgotPasswordRequest(email=user.email), db)

    assert result == {"message": auth.GENERIC_RESET_MESSAGE}
    assert db.committed
    assert not db.rolled_back
    assert db.commit_calls == 2
    assert sent["email"] == user.email
    assert "#token=" in sent["url"]
    token = sent["url"].split("#token=", 1)[1]
    stored = db.added[0]
    assert stored.token_hash != token
    assert len(stored.token_hash) == 64
    assert stored.used_at is not None


@pytest.mark.asyncio
async def test_forgot_password_caps_requests_per_account_per_hour(monkeypatch):
    user = SimpleNamespace(id=uuid4(), email="reader@example.com", full_name="Reader")
    db = FakeDatabase([user, 3])
    called = {"sent": False}

    async def should_not_send(*args, **kwargs):
        called["sent"] = True

    monkeypatch.setattr(auth, "send_password_reset_email", should_not_send)
    monkeypatch.setattr(
        auth,
        "settings",
        SimpleNamespace(password_reset_email_ready=True, frontend_url="https://bharatvoice.example"),
    )

    result = await auth.forgot_password(ForgotPasswordRequest(email=user.email), db)

    assert result == {"message": auth.GENERIC_RESET_MESSAGE}
    assert not called["sent"]
    assert not db.added
    assert not db.committed


@pytest.mark.asyncio
async def test_reset_password_updates_hash_and_invalidates_existing_sessions():
    import hashlib
    from datetime import datetime, timedelta, timezone

    from app.core.security import verify_password
    from app.schemas.auth import ResetPasswordRequest

    user = SimpleNamespace(
        id=uuid4(),
        is_active=True,
        password_hash="old-password-hash",
        password_changed_at=None,
    )
    raw_token = "reset-token-for-a-valid-test-that-is-long-enough"
    token_record = SimpleNamespace(
        id=uuid4(),
        user_id=user.id,
        token_hash=hashlib.sha256(raw_token.encode("utf-8")).hexdigest(),
        expires_at=datetime.now(timezone.utc) + timedelta(minutes=10),
        used_at=None,
    )
    db = FakeDatabase([token_record, user])

    result = await auth.reset_password(
        ResetPasswordRequest(
            token=raw_token,
            password="A-new-strong-password-123",
        ),
        db,
    )

    assert result["message"].startswith("Your password has been updated")
    assert user.password_hash != "old-password-hash"
    assert verify_password("A-new-strong-password-123", user.password_hash)
    assert user.password_changed_at is not None
    assert token_record.used_at is not None
    assert db.committed
    assert db.commit_calls == 1
    assert len(db.executed) == 1  # Other outstanding reset tokens are invalidated.


@pytest.mark.asyncio
async def test_reset_password_rejects_missing_expired_or_used_token():
    from app.schemas.auth import ResetPasswordRequest

    db = FakeDatabase([None])
    with pytest.raises(HTTPException) as error:
        await auth.reset_password(
            ResetPasswordRequest(
                token="expired-or-already-used-token-that-is-long-enough",
                password="A-new-strong-password-123",
            ),
            db,
        )

    assert error.value.status_code == 400
    assert "invalid or has expired" in error.value.detail
    assert not db.committed


@pytest.mark.asyncio
async def test_forgot_password_fails_closed_when_resend_is_not_configured(monkeypatch):
    monkeypatch.setattr(
        auth,
        "settings",
        SimpleNamespace(password_reset_email_ready=False),
    )
    db = FakeDatabase([])

    with pytest.raises(HTTPException) as error:
        await auth.forgot_password(
            ForgotPasswordRequest(email="reader@example.com"),
            db,
        )

    assert error.value.status_code == 503
    assert "not configured" in error.value.detail
    assert not db.added
    assert not db.committed
