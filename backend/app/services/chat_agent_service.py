"""Intent-aware tool calling for multi-turn email chat.

The agent exposes read-only mailbox/file/task tools plus an explicit memory
tool. Tool results are internal evidence for answering: they never become
user-selected email/file references automatically.
"""

from __future__ import annotations

import re
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.agent.tool_protocol import render_tools
from app.core.text import clean_snippet, clean_text
from app.models.chat import ChatConversation
from app.models.email import EmailMessage
from app.models.p2 import ExtractedEvent, ExtractedTask
from app.models.user import User
from app.retrieval.hybrid import hybrid_search
from app.services import chat_file_service, email_query_service

MAX_TOOL_ROUNDS = 2
MAX_TOOL_RESULT_MESSAGES = 6

CHAT_TOOL_SCHEMAS: list[dict[str, Any]] = [
    {
        "name": "search_emails",
        "description": (
            "Search the user's own mailboxes with hybrid retrieval (vector + BM25 + "
            "keywords + field weights). Returns matching emails as internal evidence. "
            "It does not add emails to the user's reference list."
        ),
        "parameters": {
            "type": "object",
            "properties": {
                "query": {"type": "string", "description": "Search query or question."},
                "limit": {
                    "type": "integer",
                    "minimum": 1,
                    "maximum": 10,
                    "description": "Maximum number of emails to return.",
                },
            },
            "required": ["query"],
            "additionalProperties": False,
        },
    },
    {
        "name": "get_email",
        "description": (
            "Read one email owned by the user by message id. Returns email content "
            "as internal evidence and does not add it to the reference list."
        ),
        "parameters": {
            "type": "object",
            "properties": {
                "message_id": {"type": "string", "description": "Email message id."},
            },
            "required": ["message_id"],
            "additionalProperties": False,
        },
    },
    {
        "name": "search_chat_files",
        "description": (
            "Search the user's saved local chat file library by filename or extracted "
            "text. Returns matching files as internal evidence, not as references."
        ),
        "parameters": {
            "type": "object",
            "properties": {
                "query": {"type": "string", "description": "File search query."},
                "limit": {
                    "type": "integer",
                    "minimum": 1,
                    "maximum": 10,
                    "description": "Maximum number of files to return.",
                },
            },
            "required": ["query"],
            "additionalProperties": False,
        },
    },
    {
        "name": "list_tasks",
        "description": "List the user's extracted tasks, calendar events, and deadlines.",
        "parameters": {
            "type": "object",
            "properties": {
                "status": {
                    "type": "string",
                    "description": "Optional task/event status filter (e.g. candidate, confirmed, completed).",
                },
                "limit": {
                    "type": "integer",
                    "minimum": 1,
                    "maximum": 20,
                    "description": "Maximum number of items to return.",
                },
            },
            "additionalProperties": False,
        },
    },
    {
        "name": "save_memory",
        "description": "Save a user-requested preference/fact/instruction to long-term memory.",
        "parameters": {
            "type": "object",
            "properties": {
                "content": {"type": "string", "description": "Memory content to store."},
                "kind": {
                    "type": "string",
                    "enum": ["fact", "preference", "instruction"],
                    "description": "Memory type.",
                },
                "scope": {
                    "type": "string",
                    "enum": ["global", "search", "email"],
                    "description": "Memory scope.",
                },
            },
            "required": ["content"],
            "additionalProperties": False,
        },
    },
]

TOOL_DEFINITIONS = render_tools(CHAT_TOOL_SCHEMAS)

_MEMORY_RE = re.compile(
    r"^\s*(?:请)?(?:帮我)?(?:记住|记下|保存到长期记忆|remember(?:\s+this|\s+that)?)\s*[:：,，]?\s*(.+)",
    flags=re.IGNORECASE | re.DOTALL,
)
_TASK_RE = re.compile(
    r"(待办|任务|日程|截止|到期|提醒|deadline|due|task|todo|schedule|calendar|reminder)",
    flags=re.IGNORECASE,
)
_FILE_RE = re.compile(
    r"(本地文件|文件库|文档|附件|我的文件|file|document|attachment)",
    flags=re.IGNORECASE,
)
_EMAIL_SEARCH_RE = re.compile(
    r"(搜索|查找|检索|查一下|找一下|有哪些邮件|哪些邮件|最近.*邮件|邮件里|邮件中|"
    r"search|find|look\s*up|emails?\s+about|which\s+emails?)",
    flags=re.IGNORECASE,
)
_GENERAL_RE = re.compile(
    r"^\s*(你好|您好|hi|hello|hey|谢谢|thanks|thank you|你是谁|who are you|"
    r"写一(?:首|段|封)|翻译|解释一下|讲个笑话)\b",
    flags=re.IGNORECASE,
)

TOOL_LABELS = {
    "search_emails": "邮件检索",
    "get_email": "读取邮件",
    "search_chat_files": "文件检索",
    "list_tasks": "待办与日程",
    "save_memory": "保存长期记忆",
}


def detect_intent(
    content: str, *, conversation_kind: str, has_references: bool
) -> str:
    text = (content or "").strip()
    if _MEMORY_RE.match(text):
        return "save_memory"
    if conversation_kind == "email":
        return "email_thread_qa"
    if has_references:
        return "reference_qa"
    if _TASK_RE.search(text):
        return "task_lookup"
    if _FILE_RE.search(text) and not _EMAIL_SEARCH_RE.search(text):
        return "file_search"
    if _GENERAL_RE.match(text):
        return "general"
    if _EMAIL_SEARCH_RE.search(text) or "?" in text or "？" in text:
        return "email_search"
    if len(text) >= 8:
        return "email_search"
    return "general"


def planned_tools(content: str, intent: str) -> list[tuple[str, dict[str, Any]]]:
    text = (content or "").strip()
    if intent == "save_memory":
        match = _MEMORY_RE.match(text)
        memory_text = (match.group(1) if match else text).strip()
        if not memory_text:
            return []
        kind = "instruction"
        if re.search(r"(偏好|偏好是|prefer|preference)", text, flags=re.IGNORECASE):
            kind = "preference"
        elif not re.search(r"(以后|之后|总是|不要|必须|always|never|must|prefer)", text, flags=re.IGNORECASE):
            kind = "fact"
        return [("save_memory", {"content": memory_text[:4000], "kind": kind, "scope": "global"})]
    if intent == "email_search":
        return [("search_emails", {"query": text, "limit": MAX_TOOL_RESULT_MESSAGES})]
    if intent == "file_search":
        return [("search_chat_files", {"query": text, "limit": 5})]
    if intent == "task_lookup":
        return [("list_tasks", {"limit": 10})]
    return []


def tool_record(
    name: str,
    args: dict[str, Any],
    *,
    status: str,
    summary: str,
    result_count: int = 0,
    message_ids: list[str] | None = None,
    file_ids: list[str] | None = None,
) -> dict[str, Any]:
    return {
        "name": name,
        "label": TOOL_LABELS.get(name, name),
        "arguments": args,
        "status": status,
        "summary": summary,
        "result_count": result_count,
        "message_ids": list(dict.fromkeys(message_ids or [])),
        "file_ids": list(dict.fromkeys(file_ids or [])),
    }


def _error_record(name: str, args: dict[str, Any], message: str) -> tuple[dict[str, Any], str]:
    record = tool_record(name, args, status="error", summary=message)
    return record, f"Tool {name} failed: {message}"


def execute_tool(
    db: Session,
    user: User,
    conversation: ChatConversation,
    name: str,
    args: dict[str, Any],
) -> tuple[dict[str, Any], str]:
    """Execute one chat tool and return (metadata record, model observation)."""
    if name == "search_emails":
        query = str(args.get("query") or "").strip()
        if not query:
            return _error_record(name, args, "query is required")
        limit = max(1, min(int(args.get("limit") or MAX_TOOL_RESULT_MESSAGES), 10))
        scope = conversation.scope or "primary"
        account_ids = list(conversation.account_ids or [])
        try:
            search_result = email_query_service.search_messages(
                db,
                user,
                query=query,
                scope=scope,
                account_ids=account_ids,
                limit=limit,
            )
        except Exception as exc:  # noqa: BLE001
            return _error_record(name, args, str(exc)[:300])
        results = search_result.get("results") or []
        message_ids = [item["message_id"] for item in results]
        lines = [f"Tool search_emails results for query: {query}"]
        for index, item in enumerate(results, start=1):
            message = db.get(EmailMessage, item["message_id"])
            body = ""
            if message is not None:
                body = clean_text(message.body_text or message.snippet or "")[:900]
            lines.append(
                f"[{index}] Message ID: {item['message_id']}\n"
                f"Subject: {item.get('subject') or '(no subject)'}\n"
                f"From: {item.get('from_address') or ''}\n"
                f"Date: {item.get('sent_at') or ''}\n"
                f"Score: {item.get('score', 0):.4f}\n"
                f"Excerpt: {body or item.get('snippet') or ''}"
            )
        if not results:
            lines.append("No matching emails were found.")
        record = tool_record(
            name,
            {"query": query, "limit": limit},
            status="ok",
            summary=f"在邮箱中检索到 {len(results)} 封相关邮件",
            result_count=len(results),
            message_ids=message_ids,
        )
        return record, "\n\n".join(lines)

    if name == "get_email":
        message_id = str(args.get("message_id") or "").strip()
        if not message_id:
            return _error_record(name, args, "message_id is required")
        try:
            message, _account = email_query_service.get_message_owned(
                db, user, message_id
            )
        except Exception as exc:  # noqa: BLE001
            return _error_record(name, args, str(exc)[:300])
        body = clean_text(message.body_text or message.snippet or "")[:3000]
        observation = (
            f"Tool get_email result:\n"
            f"Message ID: {message.id}\n"
            f"Subject: {clean_snippet(message.subject, 500)}\n"
            f"From: {message.from_name} <{message.from_address}>\n"
            f"Date: {message.sent_at.isoformat() if message.sent_at else ''}\n"
            f"Body: {body}"
        )
        record = tool_record(
            name,
            {"message_id": message_id},
            status="ok",
            summary=f"读取邮件：{clean_snippet(message.subject or message.id, 80)}",
            result_count=1,
            message_ids=[message.id],
        )
        return record, observation

    if name == "search_chat_files":
        query = str(args.get("query") or "").strip()
        if not query:
            return _error_record(name, args, "query is required")
        limit = max(1, min(int(args.get("limit") or 5), 10))
        files = chat_file_service.list_chat_files(db, user, limit=100)
        documents = [
            {
                "filename": file.filename,
                "text": clean_text(file.extracted_text or "")[:12000],
            }
            for file in files
        ]
        hits = hybrid_search(documents, query, limit) if documents else []
        matched = [files[hit.doc_id] for hit in hits if 0 <= hit.doc_id < len(files)]
        lines = [f"Tool search_chat_files results for query: {query}"]
        for index, file in enumerate(matched, start=1):
            excerpt = clean_text(file.extracted_text or "")[:700]
            lines.append(
                f"[file {index}] File ID: {file.id}\n"
                f"Filename: {file.filename}\n"
                f"Excerpt: {excerpt or '(no extracted text)'}"
            )
        if not matched:
            lines.append("No matching files were found.")
        record = tool_record(
            name,
            {"query": query, "limit": limit},
            status="ok",
            summary=f"在本地文件库检索到 {len(matched)} 个相关文件",
            result_count=len(matched),
            file_ids=[file.id for file in matched],
        )
        return record, "\n\n".join(lines)

    if name == "list_tasks":
        status_filter = args.get("status")
        limit = max(1, min(int(args.get("limit") or 10), 20))
        task_stmt = select(ExtractedTask).where(
            ExtractedTask.user_id == user.id,
            ExtractedTask.deleted_at.is_(None),
        )
        event_stmt = select(ExtractedEvent).where(
            ExtractedEvent.user_id == user.id,
            ExtractedEvent.deleted_at.is_(None),
        )
        if status_filter:
            task_stmt = task_stmt.where(ExtractedTask.status == str(status_filter))
            event_stmt = event_stmt.where(ExtractedEvent.status == str(status_filter))
        tasks = list(
            db.scalars(task_stmt.order_by(ExtractedTask.due_at.asc()).limit(limit)).all()
        )
        events = list(
            db.scalars(event_stmt.order_by(ExtractedEvent.start_at.asc()).limit(limit)).all()
        )
        lines = ["Tool list_tasks results:"]
        for task in tasks[:limit]:
            lines.append(
                f"- task [{task.id}] {task.title} | status={task.status} | "
                f"due={task.due_at.isoformat() if task.due_at else 'unspecified'}"
            )
        for event in events[:limit]:
            lines.append(
                f"- event [{event.id}] {event.title} | status={event.status} | "
                f"start={event.start_at.isoformat() if event.start_at else 'unspecified'}"
            )
        if len(lines) == 1:
            lines.append("No tasks or events were found.")
        record = tool_record(
            name,
            {"status": status_filter, "limit": limit},
            status="ok",
            summary=f"读取到 {len(tasks)} 个待办、{len(events)} 个日程",
            result_count=len(tasks) + len(events),
        )
        return record, "\n".join(lines)

    if name == "save_memory":
        content = str(args.get("content") or "").strip()
        if not content:
            return _error_record(name, args, "content is required")
        kind = str(args.get("kind") or "fact")
        if kind not in {"fact", "preference", "instruction"}:
            kind = "fact"
        scope = str(args.get("scope") or "global")
        if scope not in {"global", "search", "email"}:
            scope = "global"
        from app.models.chat import ChatMemory

        memory = ChatMemory(
            user_id=user.id,
            content=content[:4000],
            kind=kind,
            enabled=True,
            scope=scope,
            source_conversation_id=conversation.id,
        )
        db.add(memory)
        db.flush()
        record = tool_record(
            name,
            {"content": content[:4000], "kind": kind, "scope": scope},
            status="ok",
            summary=f"已保存到长期记忆：{clean_snippet(content, 80)}",
            result_count=1,
        )
        return record, f"Tool save_memory result: saved memory [{memory.id}]."

    return _error_record(name, args, f"Unknown tool: {name}")


def render_tool_observations(records: list[dict[str, Any]]) -> str:
    if not records:
        return "(none)"
    lines: list[str] = []
    for record in records:
        summary = record.get("summary") or ""
        lines.append(
            f"- {record.get('name')} ({record.get('status')}): {summary}"
        )
    return "\n".join(lines)


def join_tool_observations(observations: list[str]) -> str:
    cleaned = [item.strip() for item in observations if item and item.strip()]
    if not cleaned:
        return ""
    return "Tool observations:\n\n" + "\n\n".join(cleaned)
