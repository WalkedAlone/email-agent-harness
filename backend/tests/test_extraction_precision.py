from __future__ import annotations

import json
from datetime import UTC, datetime
from types import SimpleNamespace

from app.models.email import EmailAccount, EmailMessage
from app.services.extraction_service import _heuristic_extraction, extract_message
from app.services.user_service import create_user

# Monday 2026-12-14 08:00 UTC == Monday 2026-12-14 16:00 in UTC+8.
REF = datetime(2026, 12, 14, 8, 0, tzinfo=UTC)


def _message(subject: str, body: str) -> EmailMessage:
    return EmailMessage(subject=subject, body_text=body, sent_at=REF)


def test_heuristic_ignores_untimed_notifications_and_invoices():
    cases = [
        (
            "新设备登录提醒",
            "您的账号于 2026-12-16 14:16:20 在新设备登录。如非本人操作，请修改密码。",
        ),
        (
            "Security alert",
            "New sign-in at 2026-12-16 14:16:20. Please review your account activity.",
        ),
        (
            "网上购票系统-电子发票通知",
            "电子发票已开具。乘车日期：2026年12月20日。票价：123.50元。请查收。",
        ),
        (
            "财务报销政策更新通知",
            "新的差旅报销政策已发布，请在员工手册中查看最新标准。超过 5000 元的报销需要部门负责人审批。",
        ),
        (
            "Critical security alert",
            "If you made this request, check *user@example.com* after 48 hours for a reply.",
        ),
        (
            "Last call: premium plans end Dec 5",
            "After December 5, our offers expire, and you'll have to pay full price.",
        ),
        (
            "会员服务到期提醒",
            "您的会员服务已过期 7 天。您离开会员家庭的第一周，快来开通会员吧。0天后降为V0。",
        ),
    ]
    for subject, body in cases:
        result = _heuristic_extraction(_message(subject, body))
        assert result == {"tasks": [], "events": []}, (subject, result)


def test_heuristic_ignores_past_interview_satisfaction_survey():
    message = EmailMessage(
        subject="来自范式智能的面试满意度调查",
        body_text=(
            "亲爱的用户：感谢您参加了我司 2026年12月1日 星期二 11:00 关于 Skill开发实习生 "
            "的面试，现邀请您对此次面试作出评价。请放心填写。"
        ),
        sent_at=datetime(2026, 12, 3, 8, 0, tzinfo=UTC),
    )
    result = _heuristic_extraction(message)
    assert result == {"tasks": [], "events": []}


def test_heuristic_explicit_deadline_on_separate_line():
    result = _heuristic_extraction(
        _message("Quarterly report", "Please submit the report.\nDeadline: Friday.")
    )
    assert result["events"] == []
    assert len(result["tasks"]) == 1
    assert result["tasks"][0]["due_at"] == "2026-12-18T10:00:00+00:00"


def test_heuristic_meeting_invitation_creates_event_only():
    result = _heuristic_extraction(
        _message(
            "Meeting invitation: Quarterly review",
            "Quarterly review meeting tomorrow at 10:00 in the Oakland office. "
            "Join link: https://meet.example.com/quarterly-review",
        )
    )
    assert result["tasks"] == []
    assert len(result["events"]) == 1
    assert result["events"][0]["start_at"] == "2026-12-15T02:00:00+00:00"


def test_heuristic_interview_rsvp_with_time_creates_event_only():
    result = _heuristic_extraction(
        _message(
            "面试邀请",
            "诚邀您于明天上午10:00参加视频面试，请回复确认是否参加。",
        )
    )
    assert result["tasks"] == []
    assert len(result["events"]) == 1
    assert result["events"][0]["start_at"] == "2026-12-15T02:00:00+00:00"


def test_heuristic_explicit_deadline_creates_task():
    result = _heuristic_extraction(
        _message(
            "紧急：供应商付款审批今天截止",
            "今天下午五点前必须完成供应商付款审批，请核对发票金额并尽快批准。",
        )
    )
    assert result["events"] == []
    assert len(result["tasks"]) == 1
    assert result["tasks"][0]["due_at"] == "2026-12-14T09:00:00+00:00"


def test_heuristic_english_deadline_creates_task():
    result = _heuristic_extraction(
        _message(
            "Parental leave policy question",
            "Please review the updated parental leave policy and confirm your team's "
            "acknowledgement by Friday.",
        )
    )
    assert result["events"] == []
    assert len(result["tasks"]) == 1
    assert result["tasks"][0]["due_at"] == "2026-12-18T10:00:00+00:00"


def test_model_hallucinated_task_is_dropped_when_email_has_no_deadline(
    db_session, monkeypatch
):
    user = create_user(
        db_session,
        email="strict-extract@example.com",
        username="strictextract",
        full_name="Strict Extract",
        password="StrongPass!2026",
        role="employee",
    )
    account = EmailAccount(
        user_id=user.id,
        provider="mock",
        email_address="strict-extract@example.com",
    )
    db_session.add(account)
    db_session.flush()
    message = EmailMessage(
        account_id=account.id,
        provider_message_id="strict-1",
        from_address="alerts@example.com",
        subject="Security alert",
        body_text="New sign-in at 2026-12-16 14:16:20. Please reset your password.",
        sent_at=REF,
    )
    db_session.add(message)
    db_session.commit()

    fake = SimpleNamespace(
        text=json.dumps(
            {
                "tasks": [
                    {
                        "title": "Reset password",
                        "description": "Please reset your password.",
                        "due_at": "2026-12-16T14:16:20Z",
                        "confidence": 0.9,
                    }
                ],
                "events": [
                    {
                        "title": "Security alert meeting",
                        "description": "",
                        "start_at": None,
                        "confidence": 0.8,
                    }
                ],
            }
        )
    )
    monkeypatch.setattr(
        "app.services.extraction_service.run_task", lambda *args, **kwargs: fake
    )

    result = extract_message(db_session, user, message.id)
    assert result["tasks"] == []
    assert result["events"] == []
