"""Local administrative CLI.

Commands:
  python -m app.cli bootstrap-admin
  python -m app.cli reset-bootstrap-password
  python -m app.cli retention-cleanup
  python -m app.cli apply-tombstones
  python -m app.cli process-outbox
  python -m app.cli reindex-vectors
"""

from __future__ import annotations

import argparse
import json
import sys

from app.core.config import get_settings
from app.db.session import get_session_factory
from app.services.bootstrap_service import (
    bootstrap_admin,
    is_bootstrap_completed,
    reset_bootstrap_admin_password,
)


def _print_credential(title: str, username: str, password: str, expires_at) -> None:
    # Print once to the installation terminal. Never log these values.
    lines = [
        "",
        f"=== {title} ===",
        f"Username: {username}",
        f"One-time password: {password}",
        f"Password expires at (UTC): {expires_at.isoformat() if expires_at else 'n/a'}",
        "This password is shown once. Change it and enable TOTP MFA at first login.",
        "",
    ]
    sys.stdout.write("\n".join(lines))
    sys.stdout.flush()


def cmd_bootstrap_admin(args: argparse.Namespace) -> int:
    settings = get_settings()
    session = get_session_factory()()
    try:
        user, password = bootstrap_admin(
            session,
            username=args.username or settings.bootstrap_admin_username,
            email=args.email or settings.bootstrap_admin_email,
            full_name=args.full_name,
        )
        _print_credential(
            "Initial administrator credential",
            user.username,
            password,
            user.bootstrap_password_expires_at,
        )
        return 0
    finally:
        session.close()


def cmd_reset_bootstrap_password(args: argparse.Namespace) -> int:
    settings = get_settings()
    session = get_session_factory()()
    try:
        user, password = reset_bootstrap_admin_password(
            session, username=args.username or settings.bootstrap_admin_username
        )
        _print_credential(
            "Reset administrator credential",
            user.username,
            password,
            user.bootstrap_password_expires_at,
        )
        return 0
    finally:
        session.close()


def cmd_bootstrap_status(_args: argparse.Namespace) -> int:
    session = get_session_factory()()
    try:
        completed = is_bootstrap_completed(session)
        sys.stdout.write("completed\n" if completed else "pending\n")
        return 0
    finally:
        session.close()


def cmd_retention_cleanup(args: argparse.Namespace) -> int:
    from app.services.retention_service import run_retention_cleanup

    session = get_session_factory()()
    try:
        result = run_retention_cleanup(session, dry_run=args.dry_run)
        sys.stdout.write(json.dumps(result, ensure_ascii=False, indent=2) + "\n")
        return 0
    finally:
        session.close()


def cmd_apply_tombstones(_args: argparse.Namespace) -> int:
    from app.services.deletion_service import apply_tombstones

    session = get_session_factory()()
    try:
        result = apply_tombstones(session)
        sys.stdout.write(json.dumps(result, ensure_ascii=False) + "\n")
        return 0
    finally:
        session.close()


def cmd_process_outbox(_args: argparse.Namespace) -> int:
    from app.services.email_draft_service import process_pending_outbox

    session = get_session_factory()()
    try:
        result = process_pending_outbox(session)
        sys.stdout.write(json.dumps(result, ensure_ascii=False) + "\n")
        return 0
    finally:
        session.close()


def cmd_reindex_vectors(args: argparse.Namespace) -> int:
    from app.services.vector_index_service import index_missing_for_all_accounts

    session = get_session_factory()()
    try:
        result = index_missing_for_all_accounts(
            session, limit_per_account=max(1, int(args.limit))
        )
        session.commit()
        sys.stdout.write(json.dumps(result, ensure_ascii=False) + "\n")
        return 0
    finally:
        session.close()


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="app.cli", description="Enterprise email harness local CLI")
    sub = parser.add_subparsers(dest="command", required=True)

    bootstrap = sub.add_parser("bootstrap-admin", help="Create the unique initial administrator")
    bootstrap.add_argument("--username", default=None)
    bootstrap.add_argument("--email", default=None)
    bootstrap.add_argument("--full-name", default="System Administrator")
    bootstrap.set_defaults(func=cmd_bootstrap_admin)

    reset = sub.add_parser(
        "reset-bootstrap-password",
        help="Locally reset an expired bootstrap administrator credential",
    )
    reset.add_argument("--username", default=None)
    reset.set_defaults(func=cmd_reset_bootstrap_password)

    status = sub.add_parser("bootstrap-status", help="Show whether administrator bootstrap is completed")
    status.set_defaults(func=cmd_bootstrap_status)

    cleanup = sub.add_parser("retention-cleanup", help="Run retention policy cleanup")
    cleanup.add_argument("--dry-run", action="store_true")
    cleanup.set_defaults(func=cmd_retention_cleanup)

    tombstones = sub.add_parser(
        "apply-tombstones", help="Re-apply permanent deletion tombstones after restore"
    )
    tombstones.set_defaults(func=cmd_apply_tombstones)

    outbox = sub.add_parser("process-outbox", help="Process queued outbox items")
    outbox.set_defaults(func=cmd_process_outbox)

    vectors = sub.add_parser(
        "reindex-vectors", help="Backfill missing email vector embeddings"
    )
    vectors.add_argument("--limit", type=int, default=5000)
    vectors.set_defaults(func=cmd_reindex_vectors)
    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    return int(args.func(args))


if __name__ == "__main__":
    raise SystemExit(main())
