"""Secure first-install administrator bootstrap."""

from __future__ import annotations

from datetime import timedelta

from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.exceptions import ConflictError, NotFoundError
from app.core.security import generate_one_time_password, hash_password
from app.core.time import utc_now
from app.models.auth import BootstrapState
from app.models.system import SystemSetting
from app.models.user import User
from app.services.audit_service import record_audit
from app.services.user_service import (
    count_admins,
    create_user,
    find_user_by_username,
    revoke_user_refresh_tokens,
)

BOOTSTRAP_KEY = "bootstrap_completed"


def get_bootstrap_state(db: Session) -> BootstrapState | None:
    return db.get(BootstrapState, 1)


def is_bootstrap_completed(db: Session) -> bool:
    state = get_bootstrap_state(db)
    if state is not None:
        return bool(state.completed)
    setting = db.get(SystemSetting, BOOTSTRAP_KEY)
    if setting is not None and setting.value.lower() == "true":
        return True
    return count_admins(db) > 0


def bootstrap_admin(
    db: Session,
    *,
    username: str | None = None,
    email: str | None = None,
    full_name: str = "System Administrator",
) -> tuple[User, str]:
    """Create the unique first administrator and return a one-time password.

    The plaintext password is returned to the local CLI only; callers must print
    it once to the installation terminal and never write it to logs or files.
    """
    settings = get_settings()
    if is_bootstrap_completed(db) or count_admins(db) > 0:
        raise ConflictError(
            "Administrator bootstrap has already been completed. Existing admin accounts cannot be re-bootstrapped.",
            code="bootstrap_already_completed",
        )

    username = (username or settings.bootstrap_admin_username).strip()
    email = (email or settings.bootstrap_admin_email).strip().lower()
    if find_user_by_username(db, username) is not None:
        raise ConflictError("Username already exists.", code="username_exists")

    password = generate_one_time_password(24)
    expires_at = utc_now() + timedelta(hours=settings.bootstrap_password_ttl_hours)
    user = create_user(
        db,
        email=email,
        username=username,
        full_name=full_name,
        password=password,
        role="admin",
        must_change_password=True,
        bootstrap_credential=True,
        bootstrap_expires_at=expires_at,
    )
    state = get_bootstrap_state(db)
    if state is None:
        state = BootstrapState(id=1, completed=False, admin_user_id=user.id)
        db.add(state)
    else:
        state.completed = False
        state.admin_user_id = user.id
        state.completed_at = None
    setting = db.get(SystemSetting, BOOTSTRAP_KEY)
    if setting is None:
        db.add(SystemSetting(key=BOOTSTRAP_KEY, value="false"))
    else:
        setting.value = "false"
    record_audit(
        db,
        "bootstrap.admin_created",
        resource_type="user",
        resource_id=user.id,
        details={"username": username, "password_expires_at": expires_at.isoformat()},
    )
    db.commit()
    return user, password


def reset_bootstrap_admin_password(
    db: Session,
    *,
    username: str | None = None,
) -> tuple[User, str]:
    """Local-only recovery for an expired bootstrap credential."""
    settings = get_settings()
    target = username or settings.bootstrap_admin_username
    user = find_user_by_username(db, target)
    if user is None or user.role != "admin" or not user.bootstrap_credential:
        raise NotFoundError(
            "No bootstrap administrator waiting for credential reset.",
            code="bootstrap_admin_not_found",
        )
    password = generate_one_time_password(24)
    user.password_hash = hash_password(password)
    user.must_change_password = True
    user.bootstrap_credential = True
    user.bootstrap_password_expires_at = utc_now() + timedelta(
        hours=settings.bootstrap_password_ttl_hours
    )
    user.failed_login_attempts = 0
    user.locked_until = None
    revoke_user_refresh_tokens(db, user.id)
    record_audit(
        db,
        "bootstrap.admin_password_reset",
        actor=user,
        resource_type="user",
        resource_id=user.id,
        details={"expires_at": user.bootstrap_password_expires_at.isoformat()},
    )
    db.commit()
    return user, password


def complete_bootstrap(db: Session, user: User) -> None:
    user.bootstrap_credential = False
    user.bootstrap_password_expires_at = None
    state = get_bootstrap_state(db)
    if state is None:
        state = BootstrapState(id=1, completed=True, admin_user_id=user.id, completed_at=utc_now())
        db.add(state)
    else:
        state.completed = True
        state.admin_user_id = user.id
        state.completed_at = utc_now()
    setting = db.get(SystemSetting, BOOTSTRAP_KEY)
    if setting is None:
        db.add(SystemSetting(key=BOOTSTRAP_KEY, value="true"))
    else:
        setting.value = "true"
    record_audit(
        db,
        "bootstrap.completed",
        actor=user,
        resource_type="user",
        resource_id=user.id,
    )
