"""Tool registry with schema validation and safe execution."""

from __future__ import annotations

from typing import Any

from jsonschema import Draft202012Validator
from jsonschema.exceptions import ValidationError

from app.core.types import ToolResult, ToolSpec


class ToolRegistry:
    def __init__(self, specs: list[ToolSpec]) -> None:
        self._specs = list(specs)
        self._tools: dict[str, ToolSpec] = {}
        self._validators: dict[str, Any] = {}
        for spec in self._specs:
            self._tools[spec.name] = spec
            try:
                Draft202012Validator.check_schema(spec.parameters)
                self._validators[spec.name] = Draft202012Validator(spec.parameters)
            except Exception:
                self._validators[spec.name] = None

    def schemas(self) -> list[dict]:
        return [
            {
                "name": spec.name,
                "description": spec.description,
                "parameters": spec.parameters,
            }
            for spec in self._specs
        ]

    def get_spec(self, name: str) -> ToolSpec | None:
        return self._tools.get(name)

    def _reject(self, name: Any, args: Any) -> ToolResult | None:
        if not isinstance(name, str) or name not in self._tools:
            available = ", ".join(self._tools) or "(none)"
            return ToolResult(
                status="unknown_tool",
                content=f"Unknown tool {name!r}. Available tools: {available}.",
            )
        if not isinstance(args, dict):
            return ToolResult(
                status="invalid_args",
                content=(
                    f"Invalid arguments for tool {name!r}: expected a JSON object, "
                    f"got {type(args).__name__}."
                ),
            )
        validator = self._validators.get(name)
        if validator is None:
            return ToolResult(
                status="invalid_args",
                content=(
                    f"Invalid arguments for tool {name!r}: the parameter schema is invalid."
                ),
            )
        try:
            validator.validate(args)
        except ValidationError as exc:
            path = ".".join(str(part) for part in exc.absolute_path)
            location = f" at {path!r}" if path else ""
            return ToolResult(
                status="invalid_args",
                content=f"Invalid arguments for tool {name!r}{location}: {exc.message}",
            )
        except Exception as exc:
            return ToolResult(
                status="invalid_args",
                content=f"Invalid arguments for tool {name!r}: {exc}",
            )
        return None

    def validate(self, name: str, args: dict) -> ToolResult | None:
        try:
            return self._reject(name, args)
        except Exception as exc:
            return ToolResult(
                status="invalid_args",
                content=f"Invalid arguments for tool {name!r}: {exc}",
            )

    def execute(self, name: str, args: dict) -> ToolResult:
        try:
            rejected = self._reject(name, args)
            if rejected is not None:
                return rejected
            spec = self._tools[name]
            try:
                value = spec.fn(**args)
            except Exception as exc:
                detail = str(exc).strip()
                content = (
                    f"Tool {name!r} raised {type(exc).__name__}: {detail}"
                    if detail
                    else f"Tool {name!r} raised {type(exc).__name__}."
                )
                return ToolResult(status="tool_error", content=content)
            try:
                return ToolResult(status="ok", content=str(value))
            except Exception as exc:
                return ToolResult(
                    status="tool_error",
                    content=(
                        f"Tool {name!r} returned a value that could not be "
                        f"converted to text: {exc}"
                    ),
                )
        except Exception as exc:
            return ToolResult(
                status="tool_error",
                content=f"Tool {name!r} failed unexpectedly: {exc}",
            )


def build_registry(tools: list[ToolSpec]) -> ToolRegistry:
    return ToolRegistry(tools)
