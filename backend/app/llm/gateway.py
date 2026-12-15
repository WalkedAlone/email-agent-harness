"""Model gateway abstraction.

Business code calls tasks through this gateway instead of hardcoding model
names. Development/tests use a deterministic mock provider; the real
OpenAI-compatible provider (DeepSeek/OpenAI/local gateway) is wired in P1.
"""

from __future__ import annotations

import os
import re
from collections.abc import Sequence
from dataclasses import dataclass, field
from typing import Any, Protocol

import httpx

from app.core.config import Settings, get_settings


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

    def _default_reply(self, messages: Sequence[dict]) -> str:
        joined = "\n".join(str(m.get("content", "")) for m in messages)
        lowered = joined.lower()
        if "category: urgent|normal|ignore" in lowered:
            return (
                "category: normal\n"
                "reason: Mock triage based on the supplied email.\n"
                "confidence: 0.70"
            )
        if "morning email digest" in lowered or "daily digest" in lowered:
            return "Mock daily digest: no urgent actions detected. Routine updates are summarized."
        if "thread summary" in lowered or "summarize the email thread" in lowered:
            return "Mock thread summary: participants discussed the topic; no open blockers."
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
    }
    return ModelGateway(
        default_model=settings.default_model,
        provider=provider,
        task_models=task_models,
    )
