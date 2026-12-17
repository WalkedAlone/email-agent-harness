"""Model gateway abstraction.

Business code calls tasks through this gateway instead of hardcoding model
names. Development/tests use a deterministic mock provider; the real
OpenAI-compatible provider (DeepSeek/OpenAI/local gateway) is wired in P1.
"""

from __future__ import annotations

import json
import os
import re
from collections.abc import Sequence
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from typing import Any, Protocol

import httpx

from app.core.config import Settings, get_settings
from app.core.time_extract import extract_datetime, extract_datetime_range


@dataclass
class ModelUsage:
    input_tokens: int = 0
    output_tokens: int = 0
    cached_tokens: int = 0
    cost_usd: float = 0.0


@dataclass
class ModelResponse:
    text: str
    model: str
    usage: ModelUsage = field(default_factory=ModelUsage)


class LLMProvider(Protocol):
    def complete(
        self,
        messages: Sequence[dict],
        *,
        model: str,
        temperature: float = 0.0,
        max_tokens: int = 4096,
    ) -> ModelResponse: ...


class MockProvider:
    """Deterministic local provider used until real model credentials arrive."""

    def __init__(self, reply: str | None = None) -> None:
        self.reply = reply
        self.calls: list[dict[str, Any]] = []

    @staticmethod
    def _extract_blocks(text: str) -> list[dict[str, str]]:
        chunks = re.split(r"\n\s*\n(?=\[\d+\]\s*message_id:)", text)
        blocks: list[dict[str, str]] = []
        for chunk in chunks:
            message_id = re.search(r"message_id:\s*([A-Za-z0-9_-]+)", chunk, flags=re.IGNORECASE)
            if not message_id:
                continue
            subject = re.search(r"(?im)^Subject:\s*(.*)$", chunk)
            sender = re.search(r"(?im)^From:\s*(.*)$", chunk)
            sent_at = re.search(r"(?im)^(?:Date|Time):\s*(.*)$", chunk)
            body = re.search(r"(?is)\n(?:Excerpt|Body):\s*(.*)$", chunk)
            blocks.append(
                {
                    "message_id": message_id.group(1),
                    "subject": subject.group(1).strip() if subject else "",
                    "sender": sender.group(1).strip() if sender else "",
                    "date": sent_at.group(1).strip() if sent_at else "",
                    "body": " ".join(body.group(1).split()) if body else "",
                }
            )
        return blocks

    def _qa_reply(self, joined: str) -> str | None:
        blocks = self._extract_blocks(joined)
        if not blocks:
            return None
        question_match = re.search(r"(?im)^Question:\s*(.+)$", joined)
        question = question_match.group(1).strip() if question_match else ""
        chinese = bool(re.search(r"[\u4e00-\u9fff]", question))
        lines = (
            ["根据检索到的邮件，整理出以下相关信息："]
            if chinese
            else ["Based on the retrieved emails, here is what I found:"]
        )
        for index, block in enumerate(blocks[:3], start=1):
            body = block["body"][:220].rstrip()
            if len(block["body"]) > 220:
                body += "..."
            subject = block["subject"] or ("（无主题）" if chinese else "(no subject)")
            date = block["date"][:10]
            sender = block["sender"]
            if chinese:
                lines.append(f"{index}. 《{subject}》（{date}，{sender}）：{body} [{block['message_id']}]")
            else:
                lines.append(f'{index}. "{subject}" ({date}, {sender}): {body} [{block["message_id"]}]')
        if chinese:
            lines.append("以上内容仅根据检索到的邮件整理，请以原邮件为准。")
            lines.append("（当前为本地演示模式；配置真实模型后可获得更完整的归纳式回答。）")
        else:
            lines.append("This summary is based only on the retrieved emails.")
            lines.append(
                "(Local demo mode; configure a real model provider for a synthesized answer.)"
            )
        return "\n".join(lines)

    def _default_reply(self, messages: Sequence[dict]) -> str:
        joined = "\n".join(str(m.get("content", "")) for m in messages)
        lowered = joined.lower()
        if "extracted_tasks" in lowered or ("json" in lowered and "tasks" in lowered and "events" in lowered):
            subject_match = re.search(r"(?im)^Subject:\s*(.*)$", joined)
            subject = subject_match.group(1).strip() if subject_match else "Follow up"
            chinese = bool(re.search(r"[\u4e00-\u9fff]", joined))
            body_part = joined.split("Body:\n", 1)[1] if "Body:\n" in joined else joined
            reference: datetime | None = None
            date_match = re.search(r"(?im)^Date:\s*(\S+)", joined)
            if date_match:
                try:
                    reference = datetime.fromisoformat(date_match.group(1).replace("Z", "+00:00"))
                except ValueError:
                    reference = None
            offset = get_settings().local_timezone_offset_minutes
            due_at = extract_datetime(body_part, reference, default_hour=18, offset_minutes=offset)
            start_at, range_end_at = extract_datetime_range(
                body_part, reference, default_hour=9, offset_minutes=offset
            )
            event_end_at = range_end_at or (
                start_at + timedelta(hours=1) if start_at else None
            )
            task_title = f"处理：{subject}" if chinese else f"Follow up: {subject}"
            tasks = [
                {
                    "title": task_title,
                    "description": "从邮件中提取的待办事项（Mock）。"
                    if chinese
                    else "Action item extracted from the email (Mock).",
                    "assignee": None,
                    "due_at": due_at.isoformat() if due_at else None,
                    "confidence": 0.62,
                }
            ]
            events: list[dict[str, Any]] = []
            if any(word in lowered for word in ["meeting", "meet ", "call", "会议", "面试", "面谈"]):
                event_title = f"会议：{subject}" if chinese else f"Meeting: {subject}"
                events.append(
                    {
                        "title": event_title,
                        "description": "邮件中提及的会议/面谈安排（Mock）。"
                        if chinese
                        else "Meeting or call mentioned in the email (Mock).",
                        "start_at": start_at.isoformat() if start_at else None,
                        "end_at": event_end_at.isoformat() if event_end_at else None,
                        "location": None,
                        "attendees": [],
                        "meeting_url": None,
                        "confidence": 0.58,
                    }
                )
            return json.dumps({"tasks": tasks, "events": events}, ensure_ascii=False)
        if "email draft" in lowered or "reply draft" in lowered or "草稿" in lowered:
            subject_match = re.search(r"(?im)^Subject:\s*(.*)$", joined)
            subject = subject_match.group(1).strip() if subject_match else "your email"
            chinese = bool(re.search(r"[\u4e00-\u9fff]", joined))
            if chinese:
                return (
                    f"您好：\n\n已收到关于「{subject}」的邮件，感谢您的来信。"
                    "我正在核对相关信息，确认后会给您进一步答复。如有补充请随时告知。\n\n谢谢！"
                )
            return (
                f"Hi,\n\nThank you for your email about {subject}. "
                "I am reviewing the details and will follow up with a complete response shortly.\n\nBest regards"
            )
        if "category: urgent|normal|ignore" in lowered:
            return (
                "category: normal\n"
                "reason: Mock triage based on the supplied email.\n"
                "confidence: 0.70"
            )
        if "morning email digest" in lowered or "daily digest" in lowered:
            blocks = self._extract_blocks(joined)
            if blocks:
                lines = ["Mock daily digest:"]
                for block in blocks[:5]:
                    subject = block["subject"] or "(no subject)"
                    lines.append(f"- {subject} — {block['sender']}")
                return "\n".join(lines)
            return "Mock daily digest: no urgent actions detected. Routine updates are summarized."
        if "thread summary" in lowered or "summarize the email thread" in lowered:
            blocks = self._extract_blocks(joined)
            if blocks:
                subjects = "；".join(
                    dict.fromkeys(block["subject"] for block in blocks if block["subject"])
                )
                senders = "、".join(
                    dict.fromkeys(block["sender"] for block in blocks if block["sender"])
                )
                return (
                    f"Mock thread summary: 共 {len(blocks)} 封邮件；主题：{subjects or '无主题'}；"
                    f"参与者：{senders or '未知'}。"
                )
            return "Mock thread summary: participants discussed the topic; no open blockers."
        if "email excerpts:" in lowered or "question:" in lowered:
            qa_reply = self._qa_reply(joined)
            if qa_reply:
                return qa_reply
        if "multi-turn email assistant" in lowered or "long-term memory:" in lowered:
            chinese = bool(re.search(r"[\u4e00-\u9fff]", joined))
            question_match = re.search(r"(?im)^Question:\s*(.+)$", joined)
            question = question_match.group(1).strip() if question_match else ""
            memory_match = re.search(r"(?s)Long-term memory:\s*(.*?)\n\n", joined)
            memory_text = (memory_match.group(1).strip() if memory_match else "")
            if chinese:
                reply = (
                    f"Mock 对话回复：已结合当前会话的短期对话记忆处理“{question[:80]}”。"
                    if question
                    else "Mock 对话回复：已结合当前会话的短期对话记忆。"
                )
                if memory_text and memory_text != "(empty)":
                    reply += " 已参考长期记忆。"
                return reply
            return (
                "Mock chat reply: handled with short-term conversation memory"
                + (" and long-term memory." if memory_text and memory_text != "(empty)" else ".")
            )
        ids = re.findall(r"message_id:\s*([A-Za-z0-9_-]+)", joined, flags=re.IGNORECASE)
        if ids:
            citations = " ".join(f"[{item}]" for item in dict.fromkeys(ids[:3]))
            return f"Mock answer based on the retrieved emails. {citations}".strip()
        return "Mock model response."

    def complete(
        self,
        messages: Sequence[dict],
        *,
        model: str,
        temperature: float = 0.0,
        max_tokens: int = 4096,
    ) -> ModelResponse:
        self.calls.append({"messages": list(messages), "model": model})
        reply = self.reply if self.reply is not None else self._default_reply(messages)
        return ModelResponse(
            text=reply,
            model=model,
            usage=ModelUsage(
                input_tokens=sum(len(str(m.get("content", ""))) // 4 for m in messages),
                output_tokens=max(1, len(reply) // 4),
            ),
        )


class OpenAICompatibleProvider:
    """OpenAI-compatible chat completions provider (DeepSeek/OpenAI/local gateway)."""

    def __init__(self, *, base_url: str, api_key: str, timeout: float = 60.0) -> None:
        self.base_url = base_url.rstrip("/")
        self.api_key = api_key
        self.timeout = timeout

    def complete(
        self,
        messages: Sequence[dict],
        *,
        model: str,
        temperature: float = 0.0,
        max_tokens: int = 4096,
    ) -> ModelResponse:
        headers = {"Authorization": f"Bearer {self.api_key}"}
        try:
            response = httpx.post(
                f"{self.base_url}/chat/completions",
                headers=headers,
                json={
                    "model": model,
                    "messages": list(messages),
                    "temperature": temperature,
                    "max_tokens": max_tokens,
                },
                timeout=self.timeout,
            )
        except httpx.HTTPError as exc:
            raise RuntimeError(f"Model API request failed: {exc}") from exc
        if response.status_code >= 400:
            raise RuntimeError(
                f"Model API returned {response.status_code}: {response.text[:300]}"
            )
        payload = response.json()
        choices = payload.get("choices") or []
        text = ""
        if choices:
            text = str((choices[0].get("message") or {}).get("content") or "")
        usage_data = payload.get("usage") or {}
        cached = 0
        prompt_details = usage_data.get("prompt_tokens_details") or {}
        if isinstance(prompt_details, dict):
            cached = int(prompt_details.get("cached_tokens", 0) or 0)
        usage = ModelUsage(
            input_tokens=int(usage_data.get("prompt_tokens", 0) or 0),
            output_tokens=int(usage_data.get("completion_tokens", 0) or 0),
            cached_tokens=cached,
        )
        return ModelResponse(text=text, model=str(payload.get("model") or model), usage=usage)


class AnthropicCompatibleProvider:
    """Minimal Anthropic Messages API provider for employee BYOK."""

    def __init__(self, *, base_url: str, api_key: str, timeout: float = 60.0) -> None:
        self.base_url = base_url.rstrip("/")
        self.api_key = api_key
        self.timeout = timeout

    def complete(
        self,
        messages: Sequence[dict],
        *,
        model: str,
        temperature: float = 0.0,
        max_tokens: int = 4096,
    ) -> ModelResponse:
        system_parts: list[str] = []
        chat_messages: list[dict[str, str]] = []
        for message in messages:
            role = str(message.get("role", "user"))
            content = str(message.get("content", ""))
            if role == "system":
                system_parts.append(content)
            else:
                chat_messages.append(
                    {"role": "assistant" if role == "assistant" else "user", "content": content}
                )
        payload: dict[str, Any] = {
            "model": model,
            "messages": chat_messages,
            "max_tokens": max_tokens,
            "temperature": temperature,
        }
        if system_parts:
            payload["system"] = "\n".join(system_parts)
        headers = {
            "x-api-key": self.api_key,
            "anthropic-version": "2023-06-01",
        }
        try:
            response = httpx.post(
                f"{self.base_url}/messages",
                headers=headers,
                json=payload,
                timeout=self.timeout,
            )
        except httpx.HTTPError as exc:
            raise RuntimeError(f"Model API request failed: {exc}") from exc
        if response.status_code >= 400:
            raise RuntimeError(
                f"Model API returned {response.status_code}: {response.text[:300]}"
            )
        data = response.json()
        content = data.get("content") or []
        text_parts = [
            str(block.get("text", ""))
            for block in content
            if isinstance(block, dict) and block.get("type") == "text"
        ]
        usage_data = data.get("usage") or {}
        usage = ModelUsage(
            input_tokens=int(usage_data.get("input_tokens", 0) or 0),
            output_tokens=int(usage_data.get("output_tokens", 0) or 0),
        )
        return ModelResponse(
            text="".join(text_parts), model=str(data.get("model") or model), usage=usage
        )


class ModelGateway:
    """Task-level routing facade."""

    def __init__(
        self,
        *,
        default_model: str,
        provider: LLMProvider | None = None,
        task_models: dict[str, str] | None = None,
    ) -> None:
        self.default_model = default_model
        self.provider = provider or MockProvider()
        self.task_models = dict(task_models or {})

    def model_for_task(self, task: str) -> str:
        return self.task_models.get(task, self.default_model)

    def complete(
        self,
        task: str,
        messages: Sequence[dict],
        *,
        model: str | None = None,
        temperature: float = 0.0,
        max_tokens: int = 4096,
    ) -> ModelResponse:
        selected_model = model or self.model_for_task(task)
        return self.provider.complete(
            messages,
            model=selected_model,
            temperature=temperature,
            max_tokens=max_tokens,
        )

    def __call__(self, task: str, messages: Sequence[dict]) -> str:
        return self.complete(task, messages).text


def build_model_gateway(settings: Settings | None = None) -> ModelGateway:
    settings = settings or get_settings()
    mode = (settings.model_provider_mode or "mock").lower()
    if mode in {"deepseek", "openai", "openai_compatible", "real"}:
        api_key = (
            settings.model_api_key
            or os.environ.get("DEEPSEEK_API_KEY")
            or os.environ.get("OPENAI_API_KEY")
        )
        if not api_key:
            raise RuntimeError(
                "Model provider mode is configured as real but no API key is available. "
                "Set HARNESS_MODEL_API_KEY or DEEPSEEK_API_KEY."
            )
        provider: LLMProvider = OpenAICompatibleProvider(
            base_url=settings.model_api_base,
            api_key=api_key,
            timeout=settings.model_timeout_seconds,
        )
    else:
        provider = MockProvider()
    task_models = {
        "priority": settings.priority_model or settings.default_model,
        "summary": settings.summary_model or settings.default_model,
        "email_qa": settings.email_qa_model or settings.default_model,
        "draft": settings.draft_model or settings.default_model,
        "extraction": settings.extraction_model or settings.default_model,
        "chat": settings.chat_model or settings.default_model,
    }
    return ModelGateway(
        default_model=settings.default_model,
        provider=provider,
        task_models=task_models,
    )
