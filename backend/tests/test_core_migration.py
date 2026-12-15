from __future__ import annotations

from app.agent.hitl import ScriptedUser
from app.agent.runtime import AgentRuntime
from app.agent.tool_protocol import format_tool_call, parse_response, render_tools
from app.agent.tool_registry import build_registry
from app.core.types import AgentConfig, ToolCall, ToolSpec
from app.retrieval.bm25 import build_index, search_index
from app.retrieval.doc_search import build_doc_index, read_doc, search_docs


def test_tool_protocol_roundtrip():
    rendered = render_tools(
        [
            {
                "name": "lookup",
                "description": "Look up a record",
                "parameters": {
                    "type": "object",
                    "properties": {"query": {"type": "string"}},
                    "required": ["query"],
                },
            }
        ]
    )
    assert "lookup" in rendered
    raw = format_tool_call("Checking", ToolCall(name="lookup", args={"query": "hello"}))
    parsed = parse_response(raw)
    assert parsed.error is None
    assert parsed.text == "Checking"
    assert parsed.tool_call == ToolCall(name="lookup", args={"query": "hello"})
    plain = parse_response("Final answer")
    assert plain.text == "Final answer"
    assert plain.tool_call is None


def test_tool_registry_validates_and_executes():
    spec = ToolSpec(
        name="add",
        description="Add two numbers",
        parameters={
            "type": "object",
            "properties": {"a": {"type": "integer"}, "b": {"type": "integer"}},
            "required": ["a", "b"],
        },
        fn=lambda a, b: a + b,
        read_only=True,
    )
    registry = build_registry([spec])
    assert registry.execute("add", {"a": 1, "b": 2}).status == "ok"
    assert registry.execute("add", {"a": 1, "b": 2}).content == "3"
    assert registry.execute("add", {"a": "x"}).status == "invalid_args"
    assert registry.execute("missing", {}).status == "unknown_tool"


def test_bm25_and_doc_search():
    docs = [
        "Quarterly expense policy for travel and hotels.",
        "On-call incident rotation and escalation process.",
    ]
    index = build_index(docs)
    hits = search_index(index, "expense travel", 2)
    assert hits and hits[0][0] == 0

    doc_index = build_doc_index(
        [
            {"doc_id": "expense", "title": "Expense Policy", "text": "Line one.\n\nTravel limit is 500."},
            {"doc_id": "oncall", "title": "On-call", "text": "Escalate after 15 minutes."},
        ]
    )
    results = search_docs(doc_index, "travel limit", 3)
    assert results and results[0]["doc_id"] == "expense"
    window = read_doc(doc_index, "expense", 1)
    assert window["total_lines"] == 3
    assert "Line one." in window["text"]


def test_agent_runtime_executes_tool_and_stops():
    replies = [
        format_tool_call("", ToolCall(name="echo", args={"value": "hi"})),
        "Done: hi",
    ]

    def lm(_messages):
        return replies.pop(0)

    tools = [
        ToolSpec(
            name="echo",
            description="Echo a value",
            parameters={
                "type": "object",
                "properties": {"value": {"type": "string"}},
                "required": ["value"],
            },
            fn=lambda value: value,
            read_only=True,
        )
    ]
    runtime = AgentRuntime(lm, tools, AgentConfig(max_turns=5))
    result = runtime.send("say hi")
    assert result.status == "done"
    assert result.text == "Done: hi"
    assert any(event["type"] == "tool_call" for event in result.transcript)
    assert any(event["type"] == "tool_result" for event in result.transcript)


def test_agent_runtime_confirm_mode_denies_tool():
    replies = [
        format_tool_call("", ToolCall(name="write", args={"value": "x"})),
        "Understood, skipped.",
    ]

    def lm(_messages):
        return replies.pop(0)

    tools = [
        ToolSpec(
            name="write",
            description="Write a value",
            parameters={
                "type": "object",
                "properties": {"value": {"type": "string"}},
                "required": ["value"],
            },
            fn=lambda value: f"wrote {value}",
        )
    ]
    user = ScriptedUser(approvals=[False, False])
    config = AgentConfig(max_turns=5, mode="confirm", user=user)
    runtime = AgentRuntime(lm, tools, config)
    result = runtime.send("write x")
    assert result.status == "done"
    denied = [event for event in result.transcript if event["type"] == "tool_result"]
    assert denied and denied[0]["status"] == "denied"
    assert not any("write" == log[1] and log[3] for log in user.log)
