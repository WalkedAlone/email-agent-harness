"""Model gateway abstraction.

Business code calls tasks through this gateway instead of hardcoding model
names. P0 ships with a deterministic mock provider for development/tests; real
DeepSeek/OpenAI-compatible provider wiring lands in P1.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass, field
from typing import Any, Protocol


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

    def __init__(self, reply: str = "Mock model response.") -> None:
        self.reply = reply
        self.calls: list[dict[str, Any]] = []

    def complete(
        self,
        messages: Sequence[dict],
        *,
        model: str,
        temperature: float = 0.0,
        max_tokens: int = 4096,
    ) -> ModelResponse:
        self.calls.append({"messages": list(messages), "model": model})
        return ModelResponse(
            text=self.reply,
            model=model,
            usage=ModelUsage(
                input_tokens=sum(len(str(m.get("content", ""))) // 4 for m in messages),
                output_tokens=max(1, len(self.reply) // 4),
            ),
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
