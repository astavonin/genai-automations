"""Structured response validation and standardized Markdown rendering."""

from __future__ import annotations

from typing import Any

from .exceptions import WorkflowViolationError
from .prompting import load_schema


def validate_response(mode: str, result: Any) -> dict[str, Any]:
    _validate(result, load_schema(mode), "response")
    if not isinstance(result, dict):
        raise WorkflowViolationError("Response must be an object.")
    return result


def _validate(value: Any, schema: dict[str, Any], location: str) -> None:
    value_type = schema.get("type")
    if value_type == "object":
        if not isinstance(value, dict):
            raise WorkflowViolationError(f"{location} must be an object.")
        properties = schema.get("properties", {})
        for name in schema.get("required", []):
            if name not in value:
                raise WorkflowViolationError(f"{location} is missing required field {name!r}.")
        if schema.get("additionalProperties") is False:
            extras = sorted(set(value) - set(properties))
            if extras:
                raise WorkflowViolationError(
                    f"{location} has unsupported field(s): {', '.join(extras)}."
                )
        for name, item in value.items():
            if name in properties:
                _validate(item, properties[name], f"{location}.{name}")
    elif value_type == "array":
        if not isinstance(value, list):
            raise WorkflowViolationError(f"{location} must be an array.")
        item_schema = schema.get("items")
        if item_schema is not None:
            for index, item in enumerate(value):
                _validate(item, item_schema, f"{location}[{index}]")
    elif value_type == "string":
        if not isinstance(value, str):
            raise WorkflowViolationError(f"{location} must be a string.")
    if "enum" in schema and value not in schema["enum"]:
        raise WorkflowViolationError(
            f"{location} must be one of {schema['enum']!r}; got {value!r}."
        )


def render_implementation_output(result: dict[str, Any]) -> str:
    verification_lines = []
    for item in result["verification_results"]:
        verification_lines.append(f"- `{item['command']}` — {item['status']}: {item['details']}")
    files_changed = [f"- `{path}`" for path in result["files_changed"]] or ["- None reported"]
    reasoning = [f"- {item}" for item in result["reasoning"]] or ["- None"]
    open_issues = [f"- {item}" for item in result["open_issues"]] or ["- None"]
    return "\n".join(
        [
            "# Implementation Output",
            "",
            f"**Final Status:** `{result['final_status']}`",
            "",
            "## Summary",
            result["summary"],
            "",
            "## Files Changed",
            *files_changed,
            "",
            "## Verification Results",
            *(verification_lines or ["- None reported"]),
            "",
            "## Concise Reasoning",
            *reasoning,
            "",
            "## Open Issues",
            *open_issues,
            "",
        ]
    )


def render_review_output(result: dict[str, Any]) -> str:
    findings = []
    for item in result["findings"]:
        findings.extend(
            [
                f"### {item['severity']}: {item['title']}",
                item["evidence"],
                "",
                f"Recommendation: {item['recommendation']}",
                "",
            ]
        )
    coverage = []
    for item in result["requirement_coverage"]:
        coverage.append(f"- `{item['status']}` {item['requirement']}: {item['notes']}")
    gaps = [f"- {item}" for item in result["verification_gaps"]] or ["- None"]
    return "\n".join(
        [
            "# Review Output",
            "",
            f"**Final Status:** `{result['final_status']}`",
            "",
            "## Summary",
            result["summary"],
            "",
            "## Findings By Severity",
            *(findings or ["No findings."]),
            "",
            "## Requirement Coverage",
            *(coverage or ["- No requirement coverage reported."]),
            "",
            "## Verification Gaps",
            *gaps,
            "",
            "## Recommendation",
            result["recommendation"],
            "",
        ]
    )
