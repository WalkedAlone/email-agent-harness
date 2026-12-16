from __future__ import annotations

import httpx

from app.core.config import Settings
from app.llm.gateway import MockProvider, OpenAICompatibleProvider, build_model_gateway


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


def test_mock_provider_qa_uses_retrieved_excerpts():
    messages = [
        {"role": "system", "content": "You answer questions using Email excerpts:"},
        {
            "role": "user",
            "content": (
                "Question: 哪些邮件有关实习面试\n\nEmail excerpts:\n\n"
                "[1] message_id: msg-1\n"
                "Subject: 面试邀请\n"
                "From: HR <hr@example.com>\n"
                "Date: 2026-11-24T15:40:00+00:00\n"
                "Excerpt: 您好 请于 11 月 24 日 15:40 参加算法实习生视频面试。"
            ),
        },
    ]
    reply = MockProvider().complete(messages, model="deepseek-chat").text
    assert "面试邀请" in reply
    assert "msg-1" in reply
    assert "Mock answer based on" not in reply
    assert "算法实习生" in reply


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
