"""Basic automation rules: conditions, dry-run preview, actions and audit runs."""

from __future__ import annotations

from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.exceptions import AppError, NotFoundError
from app.core.time import utc_now
from app.models.email import EmailAccount, EmailMessage, MailboxFolder
from app.models.p2 import AutomationRule, EmailDraft, Notification, RuleRun
from app.models.user import User
from app.services.audit_service import record_audit

ALLOWED_ACTIONS = {"add_label", "move_folder", "create_draft", "notify"}


def serialize_rule(rule: AutomationRule) -> dict[str, Any]:
    return {
        "id": rule.id,
        "name": rule.name,
        "description": rule.description,
        "trigger": rule.trigger,
        "conditions": dict(rule.conditions or {}),
        "actions": list(rule.actions or []),
        "enabled": rule.enabled,
        "status": rule.status,
        "approved_by": rule.approved_by,
        "approved_at": rule.approved_at,
        "created_at": rule.created_at,
        "updated_at": rule.updated_at,
    }


def serialize_run(run: RuleRun) -> dict[str, Any]:
    return {
        "id": run.id,
        "rule_id": run.rule_id,
        "message_id": run.message_id,
        "matched": run.matched,
        "status": run.status,
        "actions": list(run.actions or []),
        "error": run.error,
        "created_at": run.created_at,
    }


def _validate_actions(actions: list[dict[str, Any]]) -> None:
    if not actions:
        raise AppError("rule_actions_required", "At least one rule action is required.", status_code=400)
    for action in actions:
        action_type = str(action.get("type", "")).lower()
        if action_type not in ALLOWED_ACTIONS:
            raise AppError(
                "rule_action_not_allowed",
                f"Action {action_type!r} is not allowed. Allowed actions: {sorted(ALLOWED_ACTIONS)}.",
                status_code=400,
            )


def list_rules(db: Session, user: User) -> list[AutomationRule]:
    return list(
        db.scalars(
            select(AutomationRule)
            .where(AutomationRule.user_id == user.id)
            .order_by(AutomationRule.created_at.desc())
        ).all()
    )


def get_rule_owned(db: Session, user: User, rule_id: str) -> AutomationRule:
    rule = db.get(AutomationRule, rule_id)
    if rule is None or rule.user_id != user.id:
        raise NotFoundError("Rule not found.", code="rule_not_found")
    return rule


def create_rule(db: Session, user: User, payload: Any) -> AutomationRule:
    _validate_actions(list(payload.actions or []))
    rule = AutomationRule(
        user_id=user.id,
        name=payload.name.strip(),
        description=payload.description.strip(),
        trigger=payload.trigger,
        conditions=dict(payload.conditions or {}),
        actions=list(payload.actions or []),
        enabled=False,
        status="active" if user.role == "admin" else "pending",
        approved_by=user.id if user.role == "admin" else None,
        approved_at=utc_now() if user.role == "admin" else None,
    )
    if user.role == "admin":
        rule.enabled = True
    db.add(rule)
    db.flush()
    record_audit(
        db,
        "rule.created",
        actor=user,
        resource_type="automation_rule",
        resource_id=rule.id,
        details={"name": rule.name, "status": rule.status},
    )
    db.commit()
    return rule


def update_rule(db: Session, user: User, rule_id: str, payload: Any) -> AutomationRule:
    rule = get_rule_owned(db, user, rule_id)
    changes = payload.model_dump(exclude_unset=True)
    if "actions" in changes and changes["actions"] is not None:
        _validate_actions(list(changes["actions"]))
        rule.actions = list(changes["actions"])
    if "conditions" in changes and changes["conditions"] is not None:
        rule.conditions = dict(changes["conditions"])
    for field in ("name", "description"):
        if field in changes and changes[field] is not None:
            setattr(rule, field, changes[field])
    rule.status = "active" if user.role == "admin" else "pending"
    if user.role != "admin":
        rule.enabled = False
    record_audit(
        db,
        "rule.updated",
        actor=user,
        resource_type="automation_rule",
        resource_id=rule.id,
    )
    db.commit()
    return rule


def delete_rule(db: Session, user: User, rule_id: str) -> None:
    rule = get_rule_owned(db, user, rule_id)
    db.delete(rule)
    record_audit(
        db,
        "rule.deleted",
        actor=user,
        resource_type="automation_rule",
        resource_id=rule_id,
    )
    db.commit()


def decide_rule(db: Session, admin: User, rule_id: str, *, approve: bool) -> AutomationRule:
    rule = db.get(AutomationRule, rule_id)
    if rule is None:
        raise NotFoundError("Rule not found.", code="rule_not_found")
    rule.status = "active" if approve else "rejected"
    rule.enabled = approve
    rule.approved_by = admin.id if approve else None
    rule.approved_at = utc_now() if approve else None
    record_audit(
        db,
        "admin.rule_decided",
        actor=admin,
        resource_type="automation_rule",
        resource_id=rule.id,
        details={"approve": approve, "status": rule.status},
    )
    db.commit()
    return rule


def _text_values(value: Any) -> list[str]:
    if value is None:
        return []
    if isinstance(value, list):
        return [str(item).strip().lower() for item in value if str(item).strip()]
    return [str(value).strip().lower()] if str(value).strip() else []


def evaluate_conditions(rule: AutomationRule, message: EmailMessage) -> tuple[bool, dict[str, Any]]:
    conditions = dict(rule.conditions or {})
    result: dict[str, Any] = {}
    matched = True
    from_values = _text_values(conditions.get("from_contains"))
    if from_values:
        haystack = f"{message.from_name or ''} {message.from_address or ''}".lower()
        ok = any(value in haystack for value in from_values)
        result["from_contains"] = ok
        matched = matched and ok
    domains = _text_values(conditions.get("from_domain"))
    if domains:
        address = (message.from_address or "").lower()
        domain = address.rsplit("@", 1)[-1] if "@" in address else ""
        ok = any(domain == item.lstrip("@") or domain.endswith("." + item.lstrip("@")) for item in domains)
        result["from_domain"] = ok
        matched = matched and ok
    subject_values = _text_values(conditions.get("subject_contains"))
    if subject_values:
        subject = (message.subject or "").lower()
        ok = any(value in subject for value in subject_values)
        result["subject_contains"] = ok
        matched = matched and ok
    body_values = _text_values(conditions.get("body_contains"))
    if body_values:
        body = f"{message.subject or ''}\n{message.body_text or ''}".lower()
        ok = any(value in body for value in body_values)
        result["body_contains"] = ok
        matched = matched and ok
    if "has_attachments" in conditions and conditions["has_attachments"] is not None:
        required = bool(conditions["has_attachments"])
        ok = bool(message.has_attachments) == required
        result["has_attachments"] = ok
        matched = matched and ok
    categories = _text_values(conditions.get("triage_category"))
    if categories:
        ok = (message.triage_category or "").lower() in categories
        result["triage_category"] = ok
        matched = matched and ok
    min_confidence = conditions.get("min_confidence")
    if min_confidence is not None:
        ok = (message.triage_confidence or 0.0) >= float(min_confidence)
        result["min_confidence"] = ok
        matched = matched and ok
    return matched, result


def _format_template(template: str, message: EmailMessage) -> str:
    replacements = {
        "{subject}": message.subject or "",
        "{sender}": message.from_address or "",
        "{from_name}": message.from_name or "",
        "{snippet}": message.snippet or "",
    }
    text = template or ""
    for key, value in replacements.items():
        text = text.replace(key, value)
    return text


def _apply_actions(
    db: Session,
    user: User,
    rule: AutomationRule,
    message: EmailMessage,
    *,
    dry_run: bool = False,
) -> list[dict[str, Any]]:
    applied: list[dict[str, Any]] = []
    account = db.get(EmailAccount, message.account_id)
    for action in rule.actions or []:
        action_type = str(action.get("type", "")).lower()
        if action_type == "add_label":
            label = str(action.get("label") or "").strip()
            if label:
                applied.append({"type": "add_label", "label": label, "applied": not dry_run})
                if not dry_run:
                    labels = list(message.labels or [])
                    if label not in labels:
                        labels.append(label)
                        message.labels = labels
        elif action_type == "move_folder":
            folder_id = action.get("folder_id")
            role = action.get("role")
            target_id = folder_id
            if not target_id and role and account is not None:
                folder = db.scalar(
                    select(MailboxFolder).where(
                        MailboxFolder.account_id == account.id,
                        MailboxFolder.role == str(role),
                    )
                )
                target_id = folder.id if folder else None
            if target_id:
                applied.append({"type": "move_folder", "folder_id": target_id, "applied": not dry_run})
                if not dry_run:
                    message.folder_id = str(target_id)
        elif action_type == "notify":
            title = _format_template(
                str(action.get("title_template") or f"规则命中：{rule.name}"), message
            )
            body = _format_template(
                str(action.get("body_template") or "{subject}\n{snippet}"), message
            )
            applied.append({"type": "notify", "title": title, "applied": not dry_run})
            if not dry_run:
                db.add(
                    Notification(
                        user_id=user.id,
                        title=title[:500],
                        body=body,
                        resource_type="email_message",
                        resource_id=message.id,
                    )
                )
        elif action_type == "create_draft":
            subject = _format_template(
                str(action.get("subject_template") or "Re: {subject}"), message
            )
            body = _format_template(str(action.get("body_template") or ""), message)
            applied.append(
                {"type": "create_draft", "subject": subject, "applied": not dry_run}
            )
            if not dry_run:
                db.add(
                    EmailDraft(
                        user_id=user.id,
                        account_id=message.account_id,
                        thread_id=message.thread_id,
                        source_message_id=message.id,
                        mode="reply",
                        to_addresses=[message.from_address] if message.from_address else [],
                        cc_addresses=[],
                        bcc_addresses=[],
                        subject=subject,
                        body_text=body,
                        status="draft",
                        generated_by_ai=False,
                    )
                )
    return applied


def preview_rule(db: Session, user: User, rule_id: str, message_id: str) -> dict[str, Any]:
    rule = get_rule_owned(db, user, rule_id)
    message = db.get(EmailMessage, message_id)
    if message is None:
        raise NotFoundError("Message not found.", code="message_not_found")
    account = db.get(EmailAccount, message.account_id)
    if account is None or account.user_id != user.id:
        raise NotFoundError("Message not found.", code="message_not_found")
    matched, conditions_result = evaluate_conditions(rule, message)
    actions = _apply_actions(db, user, rule, message, dry_run=True) if matched else []
    return {
        "rule_id": rule.id,
        "message_id": message.id,
        "matched": matched,
        "conditions_result": conditions_result,
        "actions": actions,
    }


def evaluate_rules_for_message(
    db: Session, user: User, message: EmailMessage, *, trigger: str = "message_received"
) -> list[RuleRun]:
    rules = list(
        db.scalars(
            select(AutomationRule).where(
                AutomationRule.user_id == user.id,
                AutomationRule.status == "active",
                AutomationRule.enabled.is_(True),
            )
        ).all()
    )
    runs: list[RuleRun] = []
    for rule in rules:
        if rule.trigger not in {trigger, "message_received", "manual"}:
            continue
        matched, conditions_result = evaluate_conditions(rule, message)
        if not matched:
            continue
        existing = db.scalar(
            select(RuleRun).where(
                RuleRun.rule_id == rule.id,
                RuleRun.message_id == message.id,
                RuleRun.matched.is_(True),
            )
        )
        if existing is not None:
            continue
        try:
            applied = _apply_actions(db, user, rule, message, dry_run=False)
            run = RuleRun(
                rule_id=rule.id,
                user_id=user.id,
                message_id=message.id,
                matched=True,
                status="applied",
                actions=applied,
            )
            db.add(run)
            runs.append(run)
            record_audit(
                db,
                "rule.triggered",
                actor=user,
                resource_type="automation_rule",
                resource_id=rule.id,
                details={"message_id": message.id, "actions": applied},
            )
        except Exception as exc:  # noqa: BLE001
            run = RuleRun(
                rule_id=rule.id,
                user_id=user.id,
                message_id=message.id,
                matched=True,
                status="failed",
                actions=[],
                error=str(exc)[:1000],
            )
            db.add(run)
            runs.append(run)
    db.flush()
    return runs


def list_rule_runs(db: Session, user: User, rule_id: str, *, limit: int = 50) -> list[RuleRun]:
    rule = get_rule_owned(db, user, rule_id)
    return list(
        db.scalars(
            select(RuleRun)
            .where(RuleRun.rule_id == rule.id, RuleRun.user_id == user.id)
            .order_by(RuleRun.created_at.desc())
            .limit(limit)
        ).all()
    )


def list_notifications(db: Session, user: User, *, limit: int = 50) -> list[Notification]:
    return list(
        db.scalars(
            select(Notification)
            .where(Notification.user_id == user.id)
            .order_by(Notification.created_at.desc())
            .limit(limit)
        ).all()
    )


def mark_notification_read(db: Session, user: User, notification_id: str) -> Notification:
    notification = db.get(Notification, notification_id)
    if notification is None or notification.user_id != user.id:
        raise NotFoundError("Notification not found.", code="notification_not_found")
    notification.read_at = utc_now()
    db.commit()
    return notification
