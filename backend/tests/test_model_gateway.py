from __future__ import annotations

import httpx

from app.core.config import Settings
from app.llm.gateway import OpenAICompatibleProvider, build_model_gateway


def test_model_gateway_routes_tasks_from_settings():
    settings = Settings(
        _env_file=None,
        model_provider_mode="mock",
        default_model="model-default",
        priority_model="model-priority",
        summary_model="model-summary",
        email_qa_model="model-qa",
    )
    gateway = build_model_gateway(settings)
    assert gateway.model_for_task("priority") == "model-priority"
    assert gateway.model_for_task("summary") == "model-summary"
    assert gateway.model_for_task("email_qa") == "model-qa"
    assert gateway.model_for_task("unknown") == "model-default"
    response = gateway.complete("priority", [{"role": "user", "content": "hi"}])
    assert response.model == "model-priority"
    assert response.text


def test_openai_compatible_provider_parses_usage(monkeypatch):
    captured: dict = {}

    class FakeResponse:
        status_code = 200
        text = ""

        def json(self):
            return {
                "model": "deepseek-chat",
                "choices": [{"message": {"content": "hello"}}],
                "usage": {
                    "prompt_tokens": 100,
                    "completion_tokens": 20,
                    "prompt_tokens_details": {"cached_tokens": 5},
                },
            }

    def fake_post(url, *, headers, json, timeout):
        captured.update({"url": url, "headers": headers, "json": json, "timeout": timeout})
        return FakeResponse()

    monkeypatch.setattr(httpx, "post", fake_post)
    provider = OpenAICompatibleProvider(
        base_url="https://api.deepseek.com/v1/", api_key="secret-key", timeout=30
    )
    response = provider.complete(
        [{"role": "user", "content": "Question"}],
        model="deepseek-chat",
        temperature=0.2,
        max_tokens=512,
    )
    assert captured["url"] == "https://api.deepseek.com/v1/chat/completions"
    assert captured["headers"]["Authorization"] == "Bearer secret-key"
    assert captured["json"]["model"] == "deepseek-chat"
    assert response.text == "hello"
    assert response.usage.input_tokens == 100
    assert response.usage.output_tokens == 20
    assert response.usage.cached_tokens == 5
