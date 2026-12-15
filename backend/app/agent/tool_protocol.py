"""Text tool-calling protocol (migrated from the assignment harness).

Kept as a provider-agnostic fallback when native tool calling is unavailable.
"""

from __future__ import annotations

import json
import re
from typing import Any

from app.core.types import ParsedResponse, ToolCall


def render_tools(schemas: list[dict]) -> str:
    lines = [
        "You can call one tool at a time. To call a tool, reply with an optional short sentence, then exactly one block of this form:",
        "",
        "<tool_call>",
        '{"name": "TOOL_NAME", "args": {"ARGUMENT_NAME": VALUE}}',
        "</tool_call>",
        "",
        "Rules:",
        '- The block must contain one valid JSON object with a string "name" and an object "args".',
        "- Use only the tool names and parameter names listed below, with the JSON types shown in each schema.",
        "- Include every required parameter and no parameter that is not in the schema.",
        "- Put only one <tool_call> block in a reply. Do not wrap it in markdown code fences.",
        "- If no tool is needed, reply in plain text without a <tool_call> block.",
        "",
        "Tool list:",
    ]
    for number, schema in enumerate(schemas, start=1):
        name = str(schema.get("name", ""))
        description = str(schema.get("description", ""))
        parameters = schema.get("parameters", {})
        properties = parameters.get("properties", {}) if isinstance(parameters, dict) else {}
        required = parameters.get("required", []) if isinstance(parameters, dict) else []
        parameter_names = list(properties) if isinstance(properties, dict) else []
        lines.append(f"{number}. {name}")
        lines.append(f"Description: {description}")
        lines.append("Parameters (JSON Schema):")
        try:
            lines.append(json.dumps(parameters, ensure_ascii=False, indent=2, sort_keys=True))
        except Exception:
            lines.append(str(parameters))
        lines.append(
            "Required parameters: "
            + (", ".join(str(item) for item in required) if required else "(none)")
        )
        lines.append(
            "Parameter names: "
            + (", ".join(str(item) for item in parameter_names) if parameter_names else "(none)")
        )
        lines.append("")
    if not schemas:
        lines.append("(No tools are available.)")
    return "\n".join(lines).strip()


def parse_response(text: str) -> ParsedResponse:
    start_marker = "<tool_call>"
    end_marker = "</tool_call>"

    def failure(prose: str, message: str) -> ParsedResponse:
        return ParsedResponse(text=prose.strip(), tool_call=None, error=message)

    def parse_dsml(reply: str) -> ParsedResponse | None:
        matches = list(re.finditer(r'invoke\s+name\s*=\s*"([^"]+)"', reply, flags=re.IGNORECASE))
        if not matches:
            return None
        if len(matches) > 1:
            return failure(
                reply[: matches[0].start()], "More than one tool call appears in the reply."
            )
        match = matches[0]
        name = match.group(1)
        remainder = reply[match.end() :]
        parameter_re = re.compile(
            r"<[^>]*DSML[^>]*\bparameter\b([^>]*)>(.*?)</[^>]*DSML[^>]*\s*parameter\s*>",
            flags=re.IGNORECASE | re.DOTALL,
        )
        parameter_matches = list(parameter_re.finditer(remainder))
        if parameter_matches:
            dsml_args: dict[str, Any] = {}
            for parameter in parameter_matches:
                attr_text, raw_value = parameter.group(1), parameter.group(2)
                attrs = {
                    key.lower(): value
                    for key, value in re.findall(
                        r'([A-Za-z_][\w-]*)\s*=\s*"([^"]*)"', attr_text
                    )
                }
                arg_name = attrs.get("name")
                if not arg_name:
                    continue
                if attrs.get("string", "").strip().lower() == "true":
                    value: Any = raw_value.strip()
                else:
                    stripped = raw_value.strip()
                    try:
                        value = json.loads(stripped)
                    except Exception:
                        lowered = stripped.lower()
                        if lowered == "true":
                            value = True
                        elif lowered == "false":
                            value = False
                        elif lowered == "null":
                            value = None
                        else:
                            try:
                                value = int(stripped)
                            except Exception:
                                try:
                                    value = float(stripped)
                                except Exception:
                                    value = stripped
                dsml_args[arg_name] = value
            prose = re.sub(r"<[^>]*DSML[^>]*>", "", reply[: match.start()]).strip()
            return ParsedResponse(
                text=prose, tool_call=ToolCall(name=name, args=dsml_args), error=None
            )

        json_start = next((i for i, char in enumerate(remainder) if char in "{["), None)
        if json_start is None:
            stripped_tags = re.sub(r"<[^>]*>", "", remainder).strip()
            has_close = re.search(r"</[^>]*invoke\s*>", remainder, flags=re.IGNORECASE)
            if not stripped_tags and has_close:
                prose = re.sub(r"<[^>]*DSML[^>]*>", "", reply[: match.start()]).strip()
                return ParsedResponse(
                    text=prose, tool_call=ToolCall(name=name, args={}), error=None
                )
            return failure(reply[: match.start()], "The tool call is missing its JSON arguments.")
        try:
            payload, _ = json.JSONDecoder().raw_decode(remainder[json_start:])
        except Exception as exc:
            return failure(reply[: match.start()], f"Could not parse the tool call JSON: {exc}")
        if not isinstance(payload, dict):
            return failure(reply[: match.start()], "The tool call must be a JSON object.")
        if "args" in payload:
            args = payload["args"]
            if not isinstance(args, dict):
                return failure(reply[: match.start()], "The tool call's 'args' must be a JSON object.")
        elif "arguments" in payload:
            args = payload["arguments"]
            if not isinstance(args, dict):
                return failure(
                    reply[: match.start()], "The tool call's 'arguments' must be a JSON object."
                )
        else:
            args = payload
        prose = re.sub(r"<[^>]*DSML[^>]*>", "", reply[: match.start()]).strip()
        return ParsedResponse(text=prose, tool_call=ToolCall(name=name, args=args), error=None)

    reply = text if isinstance(text, str) else str(text)
    start = reply.find(start_marker)
    if start == -1:
        if "DSML" in reply.upper():
            dsml = parse_dsml(reply)
            if dsml is not None:
                return dsml
        return ParsedResponse(text=reply.strip(), tool_call=None, error=None)

    prose = reply[:start]
    if start_marker in prose:
        return failure(prose, "More than one tool call appears in the reply.")

    remainder = reply[start + len(start_marker) :]
    stripped = remainder.lstrip()
    fenced = stripped.startswith("```")
    if fenced:
        first_newline = stripped.find("\n")
        if first_newline == -1:
            return failure(prose, "The tool call JSON is missing after the opening code fence.")
        stripped = stripped[first_newline + 1 :].lstrip()

    try:
        payload, consumed = json.JSONDecoder().raw_decode(stripped)
    except Exception as exc:
        return failure(prose, f"Could not parse the tool call JSON: {exc}")

    if not isinstance(payload, dict):
        return failure(prose, "The tool call must be a JSON object.")

    name = payload.get("name", payload.get("tool"))
    if not isinstance(name, str) or not name.strip():
        return failure(prose, "The tool call is missing a non-empty string 'name'.")

    if "args" in payload:
        args = payload["args"]
    elif "arguments" in payload:
        args = payload["arguments"]
    else:
        args = {key: value for key, value in payload.items() if key not in {"name", "tool"}}
    if args is None:
        args = {}
    if not isinstance(args, dict):
        return failure(prose, "The tool call's 'args' must be a JSON object.")

    trailing = stripped[consumed:].lstrip()
    if fenced and trailing.startswith("```"):
        trailing = trailing[3:].lstrip()
    if trailing.startswith(end_marker):
        trailing = trailing[len(end_marker) :].lstrip()
    elif trailing and not end_marker.startswith(trailing):
        if start_marker in trailing:
            return failure(prose, "More than one tool call appears in the reply.")
    if start_marker in trailing:
        return failure(prose, "More than one tool call appears in the reply.")

    return ParsedResponse(text=prose.strip(), tool_call=ToolCall(name=name, args=args), error=None)


def format_tool_call(text: str, call: ToolCall) -> str:
    payload = {"name": call.name, "args": call.args}
    encoded = json.dumps(payload, ensure_ascii=False, separators=(",", ":"))
    block = f"<tool_call>\n{encoded}\n</tool_call>"
    body = str(text).strip()
    return f"{body}\n\n{block}" if body else block
