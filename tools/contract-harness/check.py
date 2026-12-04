#!/usr/bin/env python3
from __future__ import annotations

import builtins
import copy
import hashlib
import json
import os
import posixpath
import re
import shutil
import stat
import sys
import tempfile
import uuid
from unittest import mock
from pathlib import Path, PurePosixPath
from typing import Any

ROOT = Path(__file__).resolve().parent
EXECUTED: set[str] = set()


def load(name: str) -> Any:
    return json.loads((ROOT / name).read_text(encoding="utf-8"))


def require(condition: bool, message: str) -> None:
    if not condition:
        raise AssertionError(message)


def executed(case: dict[str, Any]) -> None:
    identifier = case["id"]
    require(identifier not in EXECUTED, f"Duplicate case execution: {identifier}")
    EXECUTED.add(identifier)


def canonical_bytes(value: Any) -> bytes:
    return json.dumps(
        value, ensure_ascii=False, sort_keys=True, separators=(",", ":")
    ).encode("utf-8")


def digest(value: Any) -> str:
    return hashlib.sha256(canonical_bytes(value)).hexdigest()


def type_matches(value: Any, expected: str) -> bool:
    if expected == "object":
        return isinstance(value, dict)
    if expected == "array":
        return isinstance(value, list)
    if expected == "string":
        return isinstance(value, str)
    raise AssertionError(f"Unsupported type: {expected}")


def schema_errors(value: Any, schema: dict[str, Any], path: str = "$") -> list[str]:
    expected = schema.get("type")
    if expected and not type_matches(value, expected):
        return [f"{path}: expected {expected}"]
    errors = []
    if "enum" in schema and value not in schema["enum"]:
        errors.append(f"{path}: enum")
    if isinstance(value, dict):
        properties = schema.get("properties", {})
        for name in schema.get("required", []):
            if name not in value:
                errors.append(f"{path}: missing {name}")
        if schema.get("additionalProperties") is False:
            errors.extend(
                f"{path}: unknown {name}" for name in value if name not in properties
            )
        for name, child in value.items():
            if name in properties:
                errors.extend(schema_errors(child, properties[name], f"{path}.{name}"))
    if isinstance(value, list) and "items" in schema:
        for index, child in enumerate(value):
            errors.extend(schema_errors(child, schema["items"], f"{path}[{index}]"))
    return errors


def parse_list(raw: str) -> list[str]:
    if raw == "None":
        return []
    tokens = []
    position = 0
    while position < len(raw):
        match = re.match(r"\s*`([^`]*)`\s*(?:,\s*|$)", raw[position:])
        if not match:
            raise ValueError(
                "expected backtick-quoted value followed by one comma or end"
            )
        token = match.group(1)
        if not token.strip():
            raise ValueError("empty list value")
        tokens.append(token.strip())
        position += match.end()
    if raw.rstrip().endswith(","):
        raise ValueError("trailing list separator")
    return tokens


def validate_schema_subset(schema: dict[str, Any]) -> None:
    allowed = {
        "$schema",
        "type",
        "properties",
        "required",
        "additionalProperties",
        "items",
        "enum",
    }
    require(
        not set(schema) - allowed,
        f"Unsupported schema keywords: {set(schema) - allowed}",
    )
    if "type" in schema:
        require(
            schema["type"] in ("object", "array", "string"), "Unsupported schema type"
        )
    for child in schema.get("properties", {}).values():
        validate_schema_subset(child)
    if "items" in schema:
        validate_schema_subset(schema["items"])


def observed_ledger_error(text: str) -> str | None:
    headings = []
    fence = None
    for index, line in enumerate(text.splitlines()):
        marker = re.match(r"^\s*(`{3,}|~{3,})", line)
        if fence is not None:
            if re.match(rf"^\s*{re.escape(fence[0])}{{{len(fence)},}}\s*$", line):
                fence = None
            continue
        if marker:
            fence = marker.group(1)
            continue
        heading = re.match(r"^(#{1,6})\s+(.+)$", line)
        if heading:
            headings.append((index, len(heading.group(1)), heading.group(2)))
    if fence is not None:
        return "unclosed Markdown fence"
    ledgers = [item for item in headings if item[2] == "Observed-Failure Ledger"]
    if len(ledgers) != 1:
        return "expected exactly one Observed-Failure Ledger section"
    start, level, _ = ledgers[0]
    following = [item[0] for item in headings if item[0] > start and item[1] <= level]
    lines = text.splitlines()
    body = lines[start + 1 : following[0] if following else len(lines)]
    content = [line.strip() for line in body if line.strip()]
    if not content:
        return "empty Observed-Failure Ledger"
    if "No ledger exists for this work." in content:
        if content != ["No ledger exists for this work."]:
            return "no-ledger statement mixed with other content"
        return None
    if not any(re.match(r"^\*\*Status:\*\* (open|covered)$", line) for line in content):
        return "ledger entry lacks a valid Status"
    if not any(line.startswith("**Evidence:** ") for line in content):
        return "ledger entry lacks Evidence"
    return None


def parse_markdown_request(text: str) -> dict[str, Any]:
    if not text.startswith("# Round Review Request — "):
        raise ValueError("wrong heading")
    ledger_error = observed_ledger_error(text)
    if ledger_error:
        raise ValueError(ledger_error)
    mapping = {
        "Repository": "repository",
        "Issue Folder": "issue_folder",
        "Review Kind": "review_kind",
        "Supporting Documents": "supporting_documents",
        "Exclusions": "exclusions",
    }
    result: dict[str, Any] = {}
    started = False
    for line in text.splitlines()[1:]:
        if not line.strip():
            if started:
                break
            continue
        match = re.match(r"^\*\*([^*]+):\*\*\s*(.*)$", line)
        if not match:
            if started:
                break
            raise ValueError("expected leading field block")
        name, raw = match.groups()
        if name not in mapping:
            raise ValueError(f"unknown field: {name}")
        key = mapping[name]
        if key in result:
            raise ValueError(f"duplicate field: {name}")
        started = True
        if key in ("repository", "issue_folder"):
            path_match = re.fullmatch(r"`([^`]+)`", raw)
            if not path_match:
                raise ValueError(f"invalid path: {name}")
            result[key] = path_match.group(1)
        elif key in ("supporting_documents", "exclusions"):
            result[key] = parse_list(raw)
        else:
            result[key] = raw
    return result


def request_context(exclusions: list[str]) -> dict[str, Any]:
    values = (
        "None" if not exclusions else ", ".join(f"`{value}`" for value in exclusions)
    )
    text = (
        "# Round Review Request — fixture\n"
        "**Repository:** `/repo`\n"
        "**Issue Folder:** `/repo/planning/issue`\n"
        "**Review Kind:** design\n"
        "**Supporting Documents:** None\n"
        f"**Exclusions:** {values}\n\n"
        "## Observed-Failure Ledger\n\n"
        "No ledger exists for this work.\n"
    )
    return parse_markdown_request(text)


def normalize_requirement(value: str) -> str:
    return " ".join(value.casefold().split())


def request_exclusions(request: dict[str, Any]) -> tuple[str, ...]:
    return tuple(normalize_requirement(value) for value in request["exclusions"])


def validate_request(request: Any, schema: dict[str, Any]) -> list[str]:
    errors = schema_errors(request, schema)
    if errors:
        return errors
    repository = Path(request["repository"]).resolve()
    issue = Path(request["issue_folder"]).resolve()
    try:
        issue.relative_to(repository)
    except ValueError:
        errors.append("issue escape")
    if request["review_kind"] == "design":
        design = (issue / "design.md").resolve()
        try:
            design.relative_to(issue)
        except ValueError:
            errors.append("design symlink escape")
        else:
            if not design.is_file():
                errors.append("design is not a regular readable file")
            else:
                try:
                    with design.open("rb") as handle:
                        handle.read(1)
                except OSError:
                    errors.append("design cannot be opened for reading")
    normalized = []
    for raw in request["supporting_documents"]:
        path = PurePosixPath(raw)
        if path.is_absolute() or ".." in path.parts:
            errors.append("support path escape")
            continue
        normalized_path = posixpath.normpath(str(path))
        if normalized_path in normalized:
            errors.append("duplicate support path")
            continue
        normalized.append(normalized_path)
        resolved = (repository / normalized_path).resolve()
        try:
            resolved.relative_to(repository)
        except ValueError:
            errors.append("support symlink escape")
            continue
        if not resolved.is_file():
            errors.append("support is not a regular readable file")
            continue
        try:
            with resolved.open("rb") as handle:
                handle.read(1)
        except OSError:
            errors.append("support cannot be opened for reading")
    exclusions = [normalize_requirement(value) for value in request["exclusions"]]
    if len(exclusions) != len(set(exclusions)):
        errors.append("duplicate normalized exclusion")
    return errors


def base_response(kind: str) -> dict[str, Any]:
    finding = {
        "claim": "Example defect",
        "location": "design.md#5",
        "severity": "High",
        "evidence": "Concrete evidence",
        "recommendation": "Correct the rule",
    }
    coverage = [{"requirement": "in-scope", "status": "covered", "evidence": "case"}]
    if kind == "completed":
        return {
            "outcome": "completed_findings",
            "findings": [finding],
            "requirement_coverage": coverage,
            "verification_gaps": [],
            "decline_reason": "",
        }
    if kind == "empty":
        return {
            "outcome": "empty",
            "findings": [],
            "requirement_coverage": coverage,
            "verification_gaps": [],
            "decline_reason": "",
        }
    if kind == "declined":
        return {
            "outcome": "declined",
            "findings": [],
            "requirement_coverage": [],
            "verification_gaps": ["insufficient evidence"],
            "decline_reason": "insufficient evidence",
        }
    raise AssertionError(kind)


def validate_response(
    response: Any,
    schema: dict[str, Any],
    rules: dict[str, Any],
    request: dict[str, Any],
) -> list[str]:
    excluded = request_exclusions(request)
    errors = schema_errors(response, schema)
    if errors:
        return errors
    outcome = response["outcome"]
    findings = response["findings"]
    coverage = response["requirement_coverage"]
    reason = response.get("decline_reason")
    if outcome == "completed_findings" and (not findings or reason != ""):
        errors.append("invalid completed response")
    if outcome == "declined" and (findings or not reason):
        errors.append("invalid declined response")
    if outcome == "empty" and (findings or reason != ""):
        errors.append("invalid empty response")
    if (
        rules["coverage"]["completed_requires_covered_row"]
        and outcome != "declined"
        and not any(
            row["status"] == rules["coverage"]["pass"]
            and normalize_requirement(row["requirement"]) not in excluded
            for row in coverage
        )
    ):
        errors.append("completed response lacks a nonexcluded covered row")
    for row in coverage:
        if outcome == "empty" and row["status"] in rules["coverage"]["block"]:
            errors.append("empty has incomplete coverage")
        if (
            rules["coverage"]["deferred_requires_exclusion"]
            and row["status"] == rules["coverage"]["conditional_pass"]
            and normalize_requirement(row["requirement"]) not in excluded
        ):
            errors.append("unexcluded deferred coverage")
    limit = rules["limits"]["array_entries"]
    for key in ("findings", "requirement_coverage", "verification_gaps"):
        if len(response[key]) > limit:
            errors.append(f"array limit: {key}")
    string_limit = rules["limits"]["string_characters"]

    def strings(value: Any) -> list[str]:
        if isinstance(value, str):
            return [value]
        if isinstance(value, dict):
            return [child for item in value.values() for child in strings(item)]
        if isinstance(value, list):
            return [child for item in value for child in strings(item)]
        return []

    if any(len(value) > string_limit for value in strings(response)):
        errors.append("string limit")
    return errors


def parse_transport(
    raw: bytes | None,
    schema: dict[str, Any],
    rules: dict[str, Any],
    request: dict[str, Any],
) -> dict[str, Any]:
    if raw is None or len(raw) > rules["process"]["capture_bytes"]:
        return {"outcome": "malformed"}
    if len(raw) > rules["limits"]["response_bytes"]:
        return {"outcome": "malformed"}
    try:
        response = json.loads(raw.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError, RecursionError, MemoryError):
        return {"outcome": "malformed"}
    if validate_response(response, schema, rules, request):
        return {"outcome": "malformed"}
    return {"outcome": "response_ready", "response": response}


def classify_transport(
    case: dict[str, Any], rules: dict[str, Any], schema: dict[str, Any]
) -> str:
    raw = case.get("raw_bytes")
    conditions = {
        "start_error": case.get("start_error", False),
        "deadline": case.get("deadline", False),
        "nonzero_exit": case.get("exit_code", 0) != 0,
        "missing_response": case.get("missing", False),
        "oversize_response": raw is not None
        and len(raw) > rules["limits"]["response_bytes"],
    }
    for rule in rules["transport_precedence"]:
        if rule["condition"] != "invalid_response" and conditions.get(
            rule["condition"], False
        ):
            return rule["outcome"]
    request = request_context(case.get("excluded", []))
    result = parse_transport(raw, schema, rules, request)["outcome"]
    if result == "malformed":
        for rule in rules["transport_precedence"]:
            if rule["condition"] == "invalid_response":
                return rule["outcome"]
    return result


def response_case_result(
    case: dict[str, Any], schema: dict[str, Any], rules: dict[str, Any]
) -> str:
    if case.get("parser_error"):
        original_loads = json.loads

        def fail_parse(_: str) -> Any:
            raise MemoryError("injected parser resource failure")

        json.loads = fail_parse
        try:
            return parse_transport(
                canonical_bytes(base_response("empty")),
                schema,
                rules,
                request_context([]),
            )["outcome"]
        finally:
            json.loads = original_loads
    if "transport" in case:
        transport = dict(case["transport"])
        if "base" in case:
            transport["raw_bytes"] = canonical_bytes(base_response(case["base"]))
        if "raw" in transport:
            transport["raw_bytes"] = transport["raw"].encode("utf-8")
        if transport.pop("oversize", False):
            transport["raw_bytes"] = b" " * (rules["limits"]["response_bytes"] + 1)
        return classify_transport(transport, rules, schema)
    if "raw" in case:
        raw = case["raw"].encode("utf-8")
    elif "raw_hex" in case:
        raw = bytes.fromhex(case["raw_hex"])
    elif "nested_arrays" in case:
        raw = ("[" * case["nested_arrays"] + "]" * case["nested_arrays"]).encode(
            "utf-8"
        )
    else:
        response = base_response(case["base"])
        if "coverage" in case:
            response["requirement_coverage"] = case["coverage"]
        if case.get("multibyte"):
            response["findings"][0]["evidence"] = "😀"
        if case.get("empty_findings"):
            response["findings"] = []
        if case.get("remove_reason"):
            del response["decline_reason"]
        if case.get("unknown_field"):
            response["unknown"] = True
        if case.get("remove_recommendation"):
            del response["findings"][0]["recommendation"]
        if "severity" in case:
            response["findings"][0]["severity"] = case["severity"]
        if "array" in case:
            response[case["array"]] = [
                copy.deepcopy(response[case["array"]][0]) for _ in range(case["count"])
            ]
        if "string_field" in case:
            response["findings"][0][case["string_field"]] = "x" * case["length"]
        raw = canonical_bytes(response)
        if case.get("capture_overflow"):
            raw += b" " * (rules["process"]["capture_bytes"] - len(raw) + 1)
        if "pad_to" in case:
            require(
                len(raw) <= case["pad_to"], f"Invalid padding fixture: {case['id']}"
            )
            raw += b" " * (case["pad_to"] - len(raw))
    if case.get("caller_excluded"):
        sibling = request_context(case["caller_excluded"])
        require(request_exclusions(sibling), "Sibling exclusion fixture missing")
    request = request_context(case.get("excluded", []))
    result = parse_transport(raw, schema, rules, request)["outcome"]
    if result == "malformed":
        for rule in rules["transport_precedence"]:
            if rule["condition"] == "invalid_response":
                return rule["outcome"]
    return result


def response_for_slots(
    severity: str | None, coverage: str, verification_gaps: list[str] | None = None
) -> dict[str, Any]:
    outcome = "completed_findings" if severity else "empty"
    response = base_response("completed" if severity else "empty")
    response["verification_gaps"] = verification_gaps or []
    if severity:
        response["findings"][0]["severity"] = severity
    rows = [{"requirement": "in-scope", "status": "covered", "evidence": "case"}]
    if coverage != "covered":
        rows.append(
            {
                "requirement": "non-goal" if coverage == "deferred" else "in-scope",
                "status": coverage,
                "evidence": "case",
            }
        )
    response["requirement_coverage"] = rows
    return response


def evaluate_slots(
    case: dict[str, Any],
    rules: dict[str, Any],
    response_schema: dict[str, Any],
) -> dict[str, Any]:
    kind = case["kind"]
    request = request_context(case.get("excluded", []))
    snapshot_entries = [manifest_entry("design.md")]
    round_parts = {
        "raw_request": hashlib.sha256(canonical_bytes(request)).hexdigest(),
        "normalized_prompt": hashlib.sha256(b"Read <issue>/design.md").hexdigest(),
        "snapshot_manifest": manifest_digest(snapshot_entries, rules),
        "response_schema_version": hashlib.sha256(
            (ROOT / "response.schema.json").read_bytes()
        ).hexdigest(),
    }
    expected_round = digest(round_parts)
    slots = {}
    for provider in rules["required_providers"]:
        override = case.get("overrides", {}).get(provider, {})
        severity = override.get("severity", case.get("severity"))
        coverage = override.get("coverage", case.get("coverage", "covered"))
        if kind == "missing" and provider == "codex":
            continue
        outcome = "completed_findings" if severity else "empty"
        if provider == "kimi" and kind in (
            "declined",
            "failed",
            "timed_out",
            "malformed",
        ):
            outcome = kind
        actual_round_parts = dict(round_parts)
        mutation = case.get("identity_mutation")
        if provider == "kimi" and mutation in actual_round_parts:
            actual_round_parts[mutation] = "changed"
        actual_round = digest(actual_round_parts)
        invocation = provider_invocation(provider, rules)
        slot_parts = {
            "round_identity": actual_round,
            "provider_flags": digest(invocation["argv"]),
            "cli_version": hashlib.sha256(f"{provider}-version".encode()).hexdigest(),
            "model": hashlib.sha256(f"{provider}-model".encode()).hexdigest(),
            "nonsecret_config": digest({"review": True, "provider": provider}),
            "profile_resources": hashlib.sha256(
                f"{provider}-profile".encode()
            ).hexdigest(),
        }
        expected_slot = dict(slot_parts)
        if (
            provider == "kimi"
            and mutation in slot_parts
            and mutation != "round_identity"
        ):
            slot_parts[mutation] = "changed"
        expected = {**expected_slot, "round_identity": expected_round}
        actual = {**slot_parts, "round_identity": actual_round}
        identity_match = reuse_allowed(
            actual, expected, set(rules["fingerprint"]["slot_inputs"])
        )
        response = (
            response_for_slots(severity, coverage, case.get("verification_gaps"))
            if outcome in rules["completed_outcomes"]
            else None
        )
        slots[provider] = {
            "outcome": outcome,
            "identity_match": identity_match,
            "response": response,
        }
    complete = True
    responses = []
    for provider in rules["required_providers"]:
        slot = slots.get(provider)
        if slot is not None:
            require(
                slot["outcome"]
                in rules["completed_outcomes"] + rules["blocking_outcomes"],
                "Unknown slot outcome",
            )
        if (
            slot is None
            or not slot["identity_match"]
            or slot["outcome"] in rules["blocking_outcomes"]
        ):
            complete = False
            continue
        if validate_response(slot["response"], response_schema, rules, request):
            complete = False
        else:
            responses.append(slot["response"])
    outcomes = {provider: slot["outcome"] for provider, slot in slots.items()}
    unresolved = [
        outcome
        for outcome in outcomes.values()
        if outcome not in rules["completed_outcomes"]
    ]
    identity_match = (
        all(slot["identity_match"] for slot in slots.values()) and len(slots) == 3
    )
    failure_only = bool(unresolved) and all(
        outcome in rules["recovery"]["provider_outcomes"] for outcome in unresolved
    )
    if not complete:
        return {
            "complete": False,
            "verdict": "UNPUBLISHED",
            "identity_match": identity_match,
            "failure_only": failure_only,
            "outcomes": outcomes,
        }
    findings = [finding for response in responses for finding in response["findings"]]
    order = rules["severity_order"]
    effective = max(
        (finding["severity"] for finding in findings), key=order.index, default=None
    )
    conditions = {
        "critical": effective == "Critical",
        "high_or_medium": effective in ("High", "Medium"),
        "otherwise": True,
    }
    verdict = None
    for rule in rules["verdicts"]:
        condition = rule["condition"]
        require(condition in ("critical", "high_or_medium", "otherwise"), condition)
        if conditions[condition]:
            verdict = rule["result"]
            break
    require(verdict is not None, "No verdict rule matched")
    return {
        "complete": True,
        "verdict": verdict,
        "identity_match": True,
        "failure_only": False,
        "outcomes": outcomes,
    }


def guard_matches(rule: dict[str, Any], context: dict[str, Any]) -> bool:
    return all(context.get(key) == value for key, value in rule.get("when", {}).items())


def apply_transition(
    rules: dict[str, Any],
    state: str,
    command: str,
    context: dict[str, Any],
    external: bool = False,
) -> dict[str, Any]:
    if external and command in rules["internal_events"]:
        return {
            "next": state,
            "refused": True,
            "launch": False,
            "next_action": "internal_event",
        }
    if external and command == "review_resume" and context.get("current") is False:
        return {
            "next": state,
            "refused": True,
            "launch": False,
            "next_action": "operate on the current run",
        }
    if (
        external
        and command in ("review", "review_resume")
        and context.get("holder") == "live"
    ):
        return {
            "next": state,
            "refused": True,
            "launch": False,
            "next_action": "active run lease",
        }
    matches = [
        rule
        for rule in rules["transitions"]
        if state in rule.get("states", [rule.get("state")])
        and command == rule["command"]
        and guard_matches(rule, context)
    ]
    require(len(matches) <= 1, f"Overlapping transition: {state} {command}")
    if matches:
        return matches[0]
    result = dict(rules["default_transition"])
    result.update({"next": state, "launch": False})
    for refusal in rules["refusals"]:
        if refusal["state"] == state and refusal["command"] == command:
            result["next_action"] = refusal["next_action"]
    return result


def run_state_step(rules: dict[str, Any], step: dict[str, Any]) -> None:
    result = apply_transition(
        rules,
        step["state"],
        step["command"],
        step["context"],
        external=step["command"] in rules["user_commands"],
    )
    if step.get("refused"):
        require(
            result["refused"] and result["next"] == step["state"], "Expected refusal"
        )
        if "next_action" in step:
            require(step["next_action"] in result["next_action"], "Wrong refusal hint")
        return
    for key in ("next", "launch", "new_run", "consume_recovery"):
        if key in step:
            require(result.get(key) == step[key], f"State mismatch {key}: {step}")


def manifest_digest(entries: list[dict[str, Any]], rules: dict[str, Any]) -> str:
    normalized = []
    paths = []
    for entry in entries:
        require(
            set(entry) == set(rules["fingerprint"]["manifest_entry_fields"]),
            "Manifest shape",
        )
        path = PurePosixPath(posixpath.normpath(entry["path"]))
        require(
            not path.is_absolute() and ".." not in path.parts, "Manifest path escape"
        )
        paths.append(str(path))
        normalized.append({**entry, "path": str(path)})
    require(len(paths) == len(set(paths)), "Duplicate normalized manifest path")
    return digest(sorted(normalized, key=lambda entry: entry["path"].encode("utf-8")))


def manifest_entry(path: str = "design.md") -> dict[str, Any]:
    return {
        "path": path,
        "type": "file",
        "mode": 420,
        "size": 10,
        "sha256": "abc",
        "link_target": None,
        "disposition": "present",
    }


def normalize_prompt(text: str, repository: str, issue: str) -> str:
    def replace_boundary(source: str, path: str, placeholder: str) -> str:
        pattern = rf"(?<![\w./-]){re.escape(path)}(?![\w.-])"
        return re.sub(pattern, placeholder, source)

    return replace_boundary(
        replace_boundary(text, issue, "<issue>"), repository, "<repository>"
    )


def reuse_allowed(
    current: dict[str, Any], previous: dict[str, Any], required: set[str]
) -> bool:
    if not required or set(current) != required or set(previous) != required:
        return False
    known = all(value is not None for value in current.values()) and all(
        value is not None for value in previous.values()
    )
    return known and digest(current) == digest(previous)


def reserved_destination(
    repository: Path, destination: Path, reserved_component: str = "round-reviews"
) -> bool:
    absolute_repository = repository.absolute()
    absolute_destination = destination.absolute()
    try:
        lexical = absolute_destination.relative_to(absolute_repository)
    except ValueError:
        return True
    normalized = PurePosixPath(posixpath.normpath(str(lexical)))
    if ".." in normalized.parts or reserved_component in normalized.parts:
        return True
    try:
        resolved = destination.resolve().relative_to(repository.resolve())
    except ValueError:
        return True
    return reserved_component in resolved.parts


def validate_artifact_identity(identity: dict[str, Any], fields: list[str]) -> None:
    require(set(identity) == set(fields), "Artifact identity fields")
    try:
        parsed_run = uuid.UUID(identity["run"])
    except ValueError as error:
        raise AssertionError("Run must be canonical UUID") from error
    require(str(parsed_run) == identity["run"], "Run must be canonical UUID")
    require(
        re.fullmatch(r"[0-9a-f]{64}", identity["evidence_digest"]) is not None,
        "Evidence identity digest",
    )


def default_artifact_body() -> dict[str, Any]:
    return {
        "## Fingerprints": {"round": "round-digest", "slots": {"kimi": "slot-digest"}},
        "## Outcomes": {"kimi": "empty", "codex": "empty", "claude": "empty"},
        "## Coverage": [{"requirement": "in-scope", "status": "covered"}],
        "## Verification Gaps": [],
        "## Findings": [],
    }


def render_artifact(
    identity: dict[str, Any],
    status: str,
    fields: list[str],
    status_values: list[str],
    required_body: list[str],
    body: dict[str, Any] | None = None,
) -> str:
    validate_artifact_identity(identity, fields)
    require(status in status_values, "Artifact status")
    content = default_artifact_body() if body is None else body
    require(set(content) == set(required_body), "Artifact body sections")
    encoded_identity = canonical_bytes(identity).decode("utf-8")
    sections = [
        "# Round Review",
        f"**Status:** {status}",
        "",
        f"<!-- agent-flow-identity: {encoded_identity} -->",
    ]
    for heading in required_body:
        sections.extend(
            ["", heading, "", canonical_bytes(content[heading]).decode("utf-8")]
        )
    return "\n".join(sections) + "\n"


def parse_artifact(
    payload: str,
    fields: list[str],
    status_values: list[str],
    required_body: list[str],
) -> dict[str, Any]:
    lines = payload.splitlines()
    require(lines and lines[0] == "# Round Review", "Artifact H1")
    require(
        len(lines) > 1 and lines[1].startswith("**Status:** "), "Status first after H1"
    )
    status_prefix = "**Status:** "
    require(lines[1][len(status_prefix) :] in status_values, "Artifact status value")
    match = re.search(r"<!-- agent-flow-identity: (\{.*\}) -->", payload)
    require(match is not None, "Artifact identity missing")
    identity = json.loads(match.group(1))
    validate_artifact_identity(identity, fields)
    for heading in required_body:
        require(heading in lines, f"Missing artifact body: {heading}")
        index = lines.index(heading)
        require(
            index + 2 < len(lines) and lines[index + 2].strip(),
            f"Empty artifact body: {heading}",
        )
    return identity


def open_artifact_parent(identity: dict[str, Any]) -> int:
    flags = os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW
    descriptor = os.open(identity["issue"], flags)
    try:
        for part in ("round-reviews", f"run-{identity['run']}"):
            following = os.open(part, flags, dir_fd=descriptor)
            os.close(descriptor)
            descriptor = following
        return descriptor
    except BaseException:
        os.close(descriptor)
        raise


def create_once(
    destination: Path,
    payload: str,
    identity: dict[str, Any],
    fields: list[str],
    status_values: list[str],
    required_body: list[str],
) -> str:
    try:
        parsed_identity = parse_artifact(payload, fields, status_values, required_body)
    except (AssertionError, ValueError, json.JSONDecodeError):
        return "foreign"
    if parsed_identity != identity:
        return "foreign"
    expected_path = (
        Path(identity["issue"])
        / "round-reviews"
        / f"run-{identity['run']}"
        / "review.md"
    )
    if destination != expected_path:
        return "foreign"
    expected = payload.encode("utf-8")
    temporary_name = f".{destination.name}.{uuid.uuid4().hex}"
    temporary_created = False
    try:
        parent = open_artifact_parent(identity)
    except OSError:
        return "foreign"
    try:
        descriptor = os.open(
            temporary_name,
            os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW,
            0o600,
            dir_fd=parent,
        )
        temporary_created = True
        with os.fdopen(descriptor, "wb") as handle:
            handle.write(expected)
            handle.flush()
            os.fsync(handle.fileno())
        try:
            os.link(
                temporary_name,
                destination.name,
                src_dir_fd=parent,
                dst_dir_fd=parent,
                follow_symlinks=False,
            )
        except FileExistsError:
            try:
                existing = os.open(
                    destination.name, os.O_RDONLY | os.O_NOFOLLOW, dir_fd=parent
                )
            except OSError:
                return "foreign"
            if not stat.S_ISREG(os.fstat(existing).st_mode):
                os.close(existing)
                return "foreign"
            with os.fdopen(existing, "rb") as handle:
                existing_bytes = handle.read()
            if existing_bytes != expected:
                return "foreign"
            try:
                existing_identity = parse_artifact(
                    existing_bytes.decode("utf-8"), fields, status_values, required_body
                )
            except (AssertionError, ValueError, json.JSONDecodeError):
                return "foreign"
            return "adopted" if existing_identity == identity else "foreign"
        os.fsync(parent)
        return "created"
    finally:
        if temporary_created:
            try:
                os.unlink(temporary_name, dir_fd=parent)
            except FileNotFoundError:
                pass
        os.close(parent)


def dispatch(token: str, rules: dict[str, Any]) -> str:
    if (
        token in rules["internal_events"]
        and not rules["cli"]["internal_events_external"]
    ):
        return "refuse"
    if token in rules["cli"]["neutral_verbs"]:
        return "neutral"
    if token in rules["cli"]["legacy_backends"]:
        return "legacy"
    return "refuse"


def select_current_run(
    pointer: dict[str, str] | None, runs: list[dict[str, Any]]
) -> dict[str, Any]:
    if not runs:
        raise ValueError("no runs")
    newest = max(runs, key=lambda run: (run["created_at"], run["run"]))
    if pointer is not None:
        selected = next((run for run in runs if run["run"] == pointer["run"]), None)
        if (
            selected is not None
            and digest(selected["state"]) == pointer["state_digest"]
        ):
            if selected is not newest:
                raise ValueError("current-run pointer is stale")
            return selected["state"]
        raise ValueError("current-run pointer mismatch")
    return newest["state"]


def render_status(case: dict[str, Any], rules: dict[str, Any]) -> dict[str, Any]:
    record = case["record"]
    if record is None:
        return {
            "text": rules["status"]["missing"],
            "emit_final": case.get("explicit", False),
            "artifact_presented": False,
        }
    for field in rules["status"]["required_fields"]:
        require(field in record, f"Status field: {field}")
    if record["phase"] in ("Complete", "Stopped"):
        require(record["next"] == rules["status"]["terminal_next"], "Terminal next")
    phase = record["phase"]
    verdict = record["verdict"]
    next_action = record["next"]
    artifact = record["artifact"]
    blockers = list(record["blockers"])
    problem = case.get("problem")
    incomplete = phase == "Complete" and set(record["providers"]) != set(
        rules["required_providers"]
    )
    if problem or incomplete:
        phase = "Blocked"
        verdict = "UNPUBLISHED"
        next_action = "repair current-run state or start a new review"
        artifact = "not presented: inconsistent state"
        blockers.append(problem or "Complete run lacks required providers")
    elif not case.get("artifact_match", True):
        phase = "Blocked"
        verdict = "UNPUBLISHED"
        next_action = (
            "start a new review"
            if record["phase"] == "Complete"
            else "resume exact publication recovery or start a new review"
        )
        artifact = "not presented: digest mismatch"
        blockers.append("artifact digest mismatch")
    text = (
        f"Issue: {record['issue']} · Run: {record['run']} · Phase: {phase}\n"
        f"Providers: {record['providers']} · Verdict: {verdict}\n"
        f"Next: {next_action} · Blockers: {blockers}\n"
        f"Gaps: {record['verification_gaps']}\nArtifact: {artifact}"
    )
    return {
        "text": text,
        "emit_final": phase not in ("Complete", "Stopped")
        or case.get("explicit", False),
        "artifact_presented": phase == "Complete" and artifact == record["artifact"],
    }


def status_from_files(
    pointer_path: Path, runs_path: Path, rules: dict[str, Any], explicit: bool
) -> dict[str, Any]:
    runs = json.loads(runs_path.read_text(encoding="utf-8"))
    if not runs:
        return render_status({"record": None, "explicit": explicit}, rules)
    pointer = (
        json.loads(pointer_path.read_text(encoding="utf-8"))
        if pointer_path.exists()
        else None
    )
    case: dict[str, Any] = {"record": None, "explicit": explicit}
    try:
        case["record"] = select_current_run(pointer, runs)
    except ValueError as error:
        newest = max(runs, key=lambda run: (run["created_at"], run["run"]))
        case["record"] = newest["state"]
        case["problem"] = str(error)
        case["artifact_match"] = False
        return render_status(case, rules)
    record = case["record"]
    if record["phase"] == "Complete" and set(record["providers"]) == set(
        rules["required_providers"]
    ):
        artifact = Path(record["artifact"])
        if not artifact.is_absolute():
            artifact = runs_path.parent / artifact
        case["artifact_match"] = (
            artifact.is_file()
            and not artifact.is_symlink()
            and hashlib.sha256(artifact.read_bytes()).hexdigest()
            == record["artifact_digest"]
        )
    return render_status(case, rules)


def check_requests(cases: dict[str, Any], rules: dict[str, Any]) -> None:
    schema = load("request.schema.json")
    validate_schema_subset(schema)
    with tempfile.TemporaryDirectory(prefix="request-contract-") as directory:
        repository = Path(directory) / "repo"
        issue = repository / "planning" / "issue"
        issue.mkdir(parents=True)
        for relative in (
            "planning/issue/design.md",
            "planning/issue/a.md",
            "planning/issue/b.md",
            "a/b",
            "actual.md",
        ):
            target = repository / relative
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_text("evidence", encoding="utf-8")
        (repository / "directory").mkdir()
        (repository / "planning" / "dir-issue" / "design.md").mkdir(parents=True)
        os.mkfifo(repository / "special")
        outside = Path(directory) / "outside"
        outside.mkdir()
        (outside / "secret.md").write_text("outside", encoding="utf-8")
        (repository / "external-link").symlink_to(outside, target_is_directory=True)
        (repository / "internal-link").symlink_to(repository / "actual.md")
        valid_text = cases["request"][0]["markdown"].replace("/repo", str(repository))
        valid = parse_markdown_request(valid_text)
        require(not validate_request(valid, schema), "Canonical request rejected")
        for case in cases["request"]:
            if case.get("unsupported_schema"):
                for name in ("request.schema.json", "response.schema.json"):
                    unsupported = load(name)
                    unsupported["maxItems"] = 100
                    try:
                        validate_schema_subset(unsupported)
                    except AssertionError:
                        pass
                    else:
                        raise AssertionError("Unsupported schema keyword accepted")
                executed(case)
                continue
            try:
                if (
                    "markdown" in case
                    or "duplicate_markdown_field" in case
                    or case.get("missing_ledger")
                    or case.get("empty_ledger")
                    or case.get("malformed_ledger")
                ):
                    text = (
                        case["markdown"].replace("/repo", str(repository))
                        if "markdown" in case
                        else valid_text
                    )
                    if "duplicate_markdown_field" in case:
                        text = text.replace(
                            "**Review Kind:** design",
                            "**Review Kind:** design\n**Review Kind:** design",
                        )
                    if case.get("missing_ledger"):
                        text = text.replace(
                            "\n## Observed-Failure Ledger\n\nNo ledger exists for this work.\n",
                            "",
                        )
                    if case.get("empty_ledger"):
                        text = text.replace("No ledger exists for this work.", "")
                    if case.get("malformed_ledger"):
                        text = text.replace(
                            "No ledger exists for this work.",
                            "~~~markdown\n## 2026-12-03 Example\n**Status:** open\n~~~",
                        )
                    request = parse_markdown_request(text)
                else:
                    request = copy.deepcopy(valid)
                    request.update(case.get("mutate", {}))
                    if "remove" in case:
                        del request[case["remove"]]
                if case.get("traversal_inside"):
                    request["issue_folder"] = str(
                        repository
                        / "planning"
                        / "issue"
                        / ".."
                        / ".."
                        / ".."
                        / "outside"
                    )
                if case.get("unquoted"):
                    request = parse_markdown_request(
                        valid_text.replace(
                            "`planning/issue/a.md`, `planning/issue/b.md`",
                            "planning/issue/a.md",
                        )
                    )
                if case.get("mismatched_backtick"):
                    request = parse_markdown_request(
                        valid_text.replace(
                            "`planning/issue/a.md`, `planning/issue/b.md`",
                            "`planning/issue/a.md",
                        )
                    )
                if case.get("unknown_bold_field"):
                    request = parse_markdown_request(
                        valid_text.replace(
                            "**Exclusions:** None",
                            "**Unknown:** value\n**Exclusions:** None",
                        )
                    )
                if case.get("ledger"):
                    request = parse_markdown_request(
                        valid_text.replace(
                            "No ledger exists for this work.",
                            "~~~markdown\n## 2026-12-03 Example\n"
                            "**Status:** open\n**Evidence:** preserved\n~~~",
                        )
                    )
                if case.get("comma_label"):
                    request = parse_markdown_request(
                        valid_text.replace(
                            "**Exclusions:** None", "**Exclusions:** `goal,with,commas`"
                        )
                    )
                if case.get("literal_none"):
                    request = parse_markdown_request(
                        valid_text.replace(
                            "**Exclusions:** None", "**Exclusions:** `None`"
                        )
                    )
                if "separator" in case:
                    original = "`planning/issue/a.md`, `planning/issue/b.md`"
                    replacements = {
                        "missing": "`planning/issue/a.md` `planning/issue/b.md`",
                        "leading": ", `planning/issue/a.md`",
                        "trailing": "`planning/issue/a.md`,",
                        "repeated": "`planning/issue/a.md`,, `planning/issue/b.md`",
                    }
                    request = parse_markdown_request(
                        valid_text.replace(original, replacements[case["separator"]])
                    )
                if case.get("support_symlink"):
                    request["supporting_documents"] = ["external-link/secret.md"]
                if case.get("internal_symlink"):
                    request["supporting_documents"] = ["internal-link"]
                if case.get("support_directory"):
                    request["supporting_documents"] = ["directory"]
                if case.get("support_special"):
                    request["supporting_documents"] = ["special"]
                if case.get("read_failure"):
                    request["supporting_documents"] = ["actual.md"]
                    with mock.patch.object(
                        Path, "open", side_effect=OSError("injected read failure")
                    ):
                        actual = not validate_request(request, schema)
                else:
                    actual = not validate_request(request, schema)
            except (ValueError, TypeError):
                actual = False
            require(actual == case["valid"], f"Request case: {case['id']}")
            executed(case)


def check_responses(cases: dict[str, Any], rules: dict[str, Any]) -> None:
    schema = load("response.schema.json")
    validate_schema_subset(schema)
    for case in cases["response"]:
        actual = response_case_result(case, schema, rules)
        expected = case.get(
            "expected", "response_ready" if case.get("valid") else "malformed"
        )
        require(actual == expected, f"Response case {case['id']}: {actual}")
        executed(case)


def check_slots(cases: dict[str, Any], rules: dict[str, Any]) -> None:
    schema = load("response.schema.json")
    for case in cases["slots"]:
        result = evaluate_slots(case, rules, schema)
        require(
            result["complete"] == case["complete"], f"Slot completion: {case['id']}"
        )
        require(result["verdict"] == case["verdict"], f"Slot verdict: {case['id']}")
        executed(case)


def derive_recovery(
    slots: dict[str, dict[str, Any]], rules: dict[str, Any], recovery_used: bool
) -> dict[str, Any]:
    required = set(rules["fingerprint"]["slot_inputs"])
    complete = []
    unresolved = []
    for provider, slot in slots.items():
        if not reuse_allowed(slot["identity"], slot["expected_identity"], required):
            return {"command": "refuse", "reason": "identity"}
        if slot["outcome"] in rules["completed_outcomes"]:
            complete.append(provider)
        else:
            unresolved.append(provider)
    if any(
        slots[provider]["outcome"] in rules["recovery"]["new_run_outcomes"]
        for provider in unresolved
    ):
        return {"command": "review", "new_run": True}
    if any(
        slots[provider]["outcome"] not in rules["recovery"]["provider_outcomes"]
        for provider in unresolved
    ):
        return {"command": "refuse", "reason": "outcome"}
    if recovery_used >= rules["recovery"]["automatic_resume_per_run"] or not unresolved:
        return {
            "command": "refuse",
            "reason": "recovery_used" if recovery_used else "complete",
        }
    return {
        "command": "review_resume",
        "launch": unresolved,
        "reuse": complete,
        "consume_recovery": True,
    }


def acquire_lease(path: Path) -> bool:
    try:
        descriptor = os.open(path, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
    except FileExistsError:
        return False
    os.close(descriptor)
    return True


def check_state(cases: dict[str, Any], rules: dict[str, Any]) -> None:
    states = set(rules["states"])
    commands = set(rules["user_commands"]) | set(rules["internal_events"])
    for rule in rules["transitions"]:
        require(rule["command"] in commands, "Unknown command")
        require(rule["next"] in states, "Unknown next state")
        require(
            rule.get("launch", False) == (rule["next"] == "Running"),
            "Launch must equal Running entry",
        )
    require(
        commands == {rule["command"] for rule in rules["transitions"]},
        "Unreachable command",
    )
    for rule in rules["transitions"]:
        context = dict(rule.get("when", {}))
        for state in rule.get("states", [rule.get("state")]):
            require(
                apply_transition(rules, state, rule["command"], context) is rule,
                f"Unexecuted rule: {rule['id']}",
            )
    for case in cases["state"]:
        if case.get("slot_driven"):
            for slot_case in cases["slots"]:
                result = evaluate_slots(slot_case, rules, load("response.schema.json"))
                transition = apply_transition(
                    rules,
                    "Running",
                    "slots_finished",
                    {"complete": result["complete"]},
                )
                expected = "Finalizing" if result["complete"] else "Blocked"
                require(
                    transition["next"] == expected, f"Slot state: {slot_case['id']}"
                )
                publication = apply_transition(
                    rules,
                    "Finalizing",
                    "publication_succeeded",
                    {"complete": result["complete"]},
                )
                if result["complete"]:
                    require(
                        publication["next"] == "Complete",
                        "Complete publication refused",
                    )
                else:
                    require(publication["refused"], "Incomplete publication accepted")
        if case.get("external_internal"):
            for event in rules["internal_events"]:
                require(
                    apply_transition(rules, "Idle", event, {}, external=True)[
                        "refused"
                    ],
                    f"External event: {event}",
                )
        if case.get("stop_all"):
            for state in states - {"Idle", "Complete", "Stopped"}:
                result = apply_transition(
                    rules,
                    state,
                    "stop",
                    {"cleanup_success": True, "holder": "live"},
                    external=True,
                )
                require(
                    result["next"] == "Stopped" and result["cleanup"], f"Stop: {state}"
                )
        if case.get("atomic_lease"):
            with tempfile.TemporaryDirectory(prefix="lease-contract-") as directory:
                lease = Path(directory) / "run.lock"
                require(acquire_lease(lease), "First lease refused")
                require(not acquire_lease(lease), "Second concurrent lease acquired")
                lease.unlink()
                require(acquire_lease(lease), "Released lease not reusable")
        if case.get("derived_recovery"):
            required = set(rules["fingerprint"]["slot_inputs"])
            slots = {}
            for provider in rules["required_providers"]:
                identity = {name: f"{provider}:{name}" for name in required}
                outcome = "failed" if provider == "codex" else "completed_findings"
                slots[provider] = {
                    "outcome": outcome,
                    "identity": identity,
                    "expected_identity": dict(identity),
                }
            decision = derive_recovery(slots, rules, recovery_used=False)
            require(decision["launch"] == ["codex"], "Wrong resume launch set")
            require(
                set(decision["reuse"]) == {"kimi", "claude"},
                "Completed siblings not reused",
            )
            first = apply_transition(
                rules,
                "Blocked",
                decision["command"],
                {
                    "blocked_cause": "provider",
                    "recovery_used": False,
                    "identity": "match",
                    "failure_only": True,
                },
                external=True,
            )
            require(
                first["next"] == "Running" and first["consume_recovery"],
                "Resume refused",
            )
            second = derive_recovery(slots, rules, recovery_used=True)
            require(second["command"] == "refuse", "Second resume admitted")
            refused = apply_transition(
                rules,
                "Blocked",
                "review_resume",
                {
                    "blocked_cause": "provider",
                    "recovery_used": True,
                    "identity": "match",
                    "failure_only": True,
                },
                external=True,
            )
            require(refused["refused"], "Second resume transition admitted")
        if "slot_case" in case:
            slot_case = next(
                item for item in cases["slots"] if item["id"] == case["slot_case"]
            )
            slot_result = evaluate_slots(slot_case, rules, load("response.schema.json"))
            for step in case.get("steps", []):
                if step["command"] == "reconcile":
                    step["context"]["slots_complete"] = slot_result["complete"]
                if (
                    "slot_case" in case
                    and case["id"] == "state.identity-mismatch-resume-refused"
                ):
                    step["context"]["identity"] = (
                        "match" if slot_result["identity_match"] else "mismatch"
                    )
                if case["id"] == "state.malformed-resume-refused":
                    step["context"]["failure_only"] = slot_result["failure_only"]
        for step in case.get("steps", []):
            run_state_step(rules, step)
        executed(case)


def check_artifacts(cases: dict[str, Any], rules: dict[str, Any]) -> None:
    contract = rules["artifact"]
    fields = contract["identity_fields"]
    statuses = contract["status_values"]
    required_body = contract["required_body"]
    with tempfile.TemporaryDirectory(prefix="artifact-contract-") as directory:
        root = Path(directory)
        for index, case in enumerate(cases["artifact"]):
            case_root = root / f"case-{index}"
            repository = case_root / "repo"
            issue = repository / "issue"
            issue.mkdir(parents=True)
            identity = {
                "repository": str(repository),
                "issue": str(issue),
                "run": "00000000-0000-4000-8000-000000000001",
                "review_kind": "design",
                "evidence_digest": hashlib.sha256(b"evidence").hexdigest(),
            }
            artifact = render_artifact(
                identity, "COMPLETE", fields, statuses, required_body
            )
            destination = (
                issue / "round-reviews" / f"run-{identity['run']}" / "review.md"
            )
            operation = case["operation"]
            if operation == "create_adopt":
                destination.parent.mkdir(parents=True)
                require(
                    create_once(
                        destination, artifact, identity, fields, statuses, required_body
                    )
                    == "created",
                    case["id"],
                )
                require(
                    create_once(
                        destination, artifact, identity, fields, statuses, required_body
                    )
                    == "adopted",
                    case["id"],
                )
                for status_index, status in enumerate(statuses[1:], 1):
                    other_identity = dict(
                        identity, run=f"00000000-0000-4000-8000-{status_index + 1:012d}"
                    )
                    other = (
                        issue
                        / "round-reviews"
                        / f"run-{other_identity['run']}"
                        / "review.md"
                    )
                    other.parent.mkdir(parents=True)
                    other_artifact = render_artifact(
                        other_identity, status, fields, statuses, required_body
                    )
                    require(
                        create_once(
                            other,
                            other_artifact,
                            other_identity,
                            fields,
                            statuses,
                            required_body,
                        )
                        == "created",
                        status,
                    )
            elif operation == "foreign_field":
                destination.parent.mkdir(parents=True)
                require(
                    create_once(
                        destination, artifact, identity, fields, statuses, required_body
                    )
                    == "created",
                    case["id"],
                )
                foreign = dict(identity)
                if case["field"] == "run":
                    foreign[case["field"]] = "00000000-0000-4000-8000-000000000099"
                elif case["field"] == "evidence_digest":
                    foreign[case["field"]] = hashlib.sha256(b"foreign").hexdigest()
                else:
                    foreign[case["field"]] = "foreign"
                require(
                    create_once(
                        destination, artifact, foreign, fields, statuses, required_body
                    )
                    == "foreign",
                    case["id"],
                )
                require(destination.read_text(encoding="utf-8") == artifact, case["id"])
            elif operation == "missing_field":
                incomplete = {
                    key: value for key, value in identity.items() if key != "run"
                }
                try:
                    render_artifact(
                        incomplete, "COMPLETE", fields, statuses, required_body
                    )
                except AssertionError:
                    pass
                else:
                    raise AssertionError("Missing identity field accepted")
                require(not destination.exists(), case["id"])
            elif operation == "non_uuid":
                try:
                    render_artifact(
                        dict(identity, run="run-1"),
                        "COMPLETE",
                        fields,
                        statuses,
                        required_body,
                    )
                except AssertionError:
                    pass
                else:
                    raise AssertionError("Non-UUID render accepted")
                invalid_identity = dict(identity, run="run-1")
                invalid_artifact = artifact.replace(identity["run"], "run-1")
                require(
                    create_once(
                        destination,
                        invalid_artifact,
                        invalid_identity,
                        fields,
                        statuses,
                        required_body,
                    )
                    == "foreign",
                    case["id"],
                )
            elif operation == "missing_status":
                invalid = artifact.replace(
                    "**Status:** COMPLETE", "**Result:** COMPLETE", 1
                )
                require(
                    create_once(
                        destination, invalid, identity, fields, statuses, required_body
                    )
                    == "foreign",
                    case["id"],
                )
                require(not destination.exists(), case["id"])
            elif operation == "missing_body":
                body = default_artifact_body()
                del body["## Findings"]
                try:
                    render_artifact(
                        identity, "COMPLETE", fields, statuses, required_body, body
                    )
                except AssertionError:
                    pass
                else:
                    raise AssertionError("Missing artifact body accepted")
            elif operation == "wrong_path":
                wrong = issue / "wrong" / "review.md"
                require(
                    create_once(
                        wrong, artifact, identity, fields, statuses, required_body
                    )
                    == "foreign",
                    case["id"],
                )
            elif operation == "foreign_content":
                destination.parent.mkdir(parents=True)
                other_identity = dict(
                    identity,
                    run="00000000-0000-4000-8000-000000000099",
                    evidence_digest=hashlib.sha256(b"other").hexdigest(),
                )
                other = render_artifact(
                    other_identity, "COMPLETE", fields, statuses, required_body
                )
                destination.write_text(other, encoding="utf-8")
                require(
                    create_once(
                        destination, artifact, identity, fields, statuses, required_body
                    )
                    == "foreign",
                    case["id"],
                )
                require(destination.read_text(encoding="utf-8") == other, case["id"])
            elif operation == "symlink":
                destination.parent.mkdir(parents=True)
                actual = case_root / "actual.md"
                actual.write_text(artifact, encoding="utf-8")
                destination.symlink_to(actual)
                require(
                    create_once(
                        destination, artifact, identity, fields, statuses, required_body
                    )
                    == "foreign",
                    case["id"],
                )
                require(actual.read_text(encoding="utf-8") == artifact, case["id"])
            elif operation == "symlink_ancestor":
                external = case_root / "external"
                external.mkdir()
                if case["target"] == "round-reviews":
                    (issue / "round-reviews").symlink_to(
                        external, target_is_directory=True
                    )
                    (external / f"run-{identity['run']}").mkdir()
                else:
                    (issue / "round-reviews").mkdir()
                    (issue / "round-reviews" / f"run-{identity['run']}").symlink_to(
                        external, target_is_directory=True
                    )
                require(
                    create_once(
                        destination, artifact, identity, fields, statuses, required_body
                    )
                    == "foreign",
                    case["id"],
                )
                require(not (external / "review.md").exists(), case["id"])
                require(
                    not (external / f"run-{identity['run']}" / "review.md").exists(),
                    case["id"],
                )
            elif operation == "directory":
                destination.mkdir(parents=True)
                require(
                    create_once(
                        destination, artifact, identity, fields, statuses, required_body
                    )
                    == "foreign",
                    case["id"],
                )
            elif operation == "guard":
                actual = reserved_destination(
                    repository,
                    Path(case["path"].replace("/repo", str(repository))),
                    contract["reserved_component"],
                )
                require(actual == case["reserved"], case["id"])
            elif operation == "reserved_symlink":
                other = repository / "other"
                other.mkdir()
                (issue / "round-reviews").symlink_to(other, target_is_directory=True)
                require(
                    reserved_destination(
                        repository,
                        issue / "round-reviews" / "run-1" / "review.md",
                        contract["reserved_component"],
                    ),
                    case["id"],
                )
            elif operation == "resolved_reserved":
                reserved = issue / "round-reviews"
                reserved.mkdir()
                (issue / "ordinary").symlink_to(reserved, target_is_directory=True)
                require(
                    reserved_destination(
                        repository,
                        issue / "ordinary" / "review.md",
                        contract["reserved_component"],
                    ),
                    case["id"],
                )
            elif operation == "resolved_escape":
                outside = case_root / "outside"
                outside.mkdir()
                (issue / "ordinary").symlink_to(outside, target_is_directory=True)
                require(
                    reserved_destination(
                        repository,
                        issue / "ordinary" / "review.md",
                        contract["reserved_component"],
                    ),
                    case["id"],
                )
            else:
                raise AssertionError(operation)
            executed(case)


def check_fingerprints(cases: dict[str, Any], rules: dict[str, Any]) -> None:
    contract = rules["fingerprint"]
    for case in cases["fingerprint"]:
        operation = case["operation"]
        if operation == "canonical":
            require(
                digest({"a": "😀", "b": 2}) == digest({"b": 2, "a": "😀"}), case["id"]
            )
            entries = [manifest_entry("b"), manifest_entry("a")]
            require(
                manifest_digest(entries, rules)
                == manifest_digest(list(reversed(entries)), rules),
                case["id"],
            )
        elif operation == "all_inputs":
            require(
                case["expected_round_inputs"] == contract["round_inputs"],
                "Round inputs",
            )
            require(
                case["expected_slot_inputs"] == contract["slot_inputs"], "Slot inputs"
            )
            round_parts = {name: f"round:{name}" for name in contract["round_inputs"]}
            slot_parts = {name: f"slot:{name}" for name in contract["slot_inputs"]}
            for parts in (round_parts, slot_parts):
                for name in parts:
                    changed = dict(parts)
                    changed[name] = "changed"
                    require(
                        digest(changed) != digest(parts), f"Fingerprint input: {name}"
                    )
        elif operation == "prompt":
            actual = normalize_prompt(case["input"], case["repository"], case["issue"])
            require(actual == case["expected"], "Prompt normalization")
            require(digest(actual) != digest(case["input"]), "Raw/normalized identity")
        elif operation == "duplicate_path":
            try:
                manifest_digest([manifest_entry("a"), manifest_entry("a")], rules)
            except AssertionError:
                pass
            else:
                raise AssertionError("Duplicate manifest accepted")
        elif operation == "manifest_changes":
            entries = [manifest_entry()]
            for field, value in (
                ("mode", 384),
                ("type", "symlink"),
                ("link_target", "other"),
            ):
                changed = copy.deepcopy(entries)
                changed[0][field] = value
                require(
                    manifest_digest(changed, rules) != manifest_digest(entries, rules),
                    field,
                )
        elif operation == "unknown":
            current = {name: name for name in contract["slot_inputs"]}
            previous = dict(current)
            required = set(contract["slot_inputs"])
            require(
                reuse_allowed(current, previous, required), "Known exact reuse refused"
            )
            current["cli_version"] = None
            require(
                not reuse_allowed(current, previous, required),
                "Unknown identity reused",
            )
            fresh = apply_transition(
                rules, "Blocked", "review", {"identity": "unknown"}, external=True
            )
            require(
                fresh["new_run"] and fresh["next"] == "Preparing",
                "Unknown identity did not start fresh",
            )
        elif operation == "empty_identity":
            require(
                not reuse_allowed({}, {}, set(contract["slot_inputs"])),
                "Empty identity reused",
            )
        elif operation == "missing_input":
            current = {name: name for name in contract["slot_inputs"]}
            previous = dict(current)
            del current["cli_version"]
            require(
                not reuse_allowed(current, previous, set(contract["slot_inputs"])),
                "Missing identity input reused",
            )
        elif operation == "normalized_alias":
            for pair in (("a/b", "a//b"), ("a/b", "a/./b")):
                try:
                    manifest_digest(
                        [manifest_entry(pair[0]), manifest_entry(pair[1])], rules
                    )
                except AssertionError:
                    pass
                else:
                    raise AssertionError("Normalized manifest alias accepted")
        elif operation == "secret_input":
            required = set(contract["slot_inputs"])
            current = {name: name for name in required}
            current["credential"] = "secret"
            require(
                not reuse_allowed(current, dict(current), required),
                "Credential identity accepted",
            )
        else:
            raise AssertionError(operation)
        executed(case)


def select_stop_run(requested: str, active: str) -> str:
    require(requested == active, "Stop run is not active")
    return requested


def reclaimable_classes(state: str, rules: dict[str, Any]) -> list[str]:
    if state not in rules["retention"]["allowed_states"]:
        return []
    return list(rules["retention"]["reclaimable_classes"])


def check_status_cli(cases: dict[str, Any], rules: dict[str, Any]) -> None:
    for original in cases["status"]:
        case = copy.deepcopy(original)
        record = case["record"]
        if case.get("remove_field"):
            del record[case["remove_field"]]
            try:
                render_status(case, rules)
            except AssertionError as error:
                require(case["remove_field"] in str(error), case["id"])
            else:
                raise AssertionError("Missing required status field accepted")
            executed(case)
            continue
        with tempfile.TemporaryDirectory(prefix="status-contract-") as directory:
            root = Path(directory)
            runs_path = root / "runs.json"
            pointer_path = root / "current-run.json"
            runs = []
            pointer = None
            if record is not None:
                if record["phase"] == "Complete":
                    payload = b"artifact"
                    record["artifact_digest"] = hashlib.sha256(payload).hexdigest()
                    artifact = root / "review.md"
                    artifact.write_bytes(
                        b"wrong" if not case.get("artifact_match", True) else payload
                    )
                    record["artifact"] = str(artifact)
                else:
                    record["artifact_digest"] = None
                runs = [{"run": record["run"], "created_at": 1, "state": record}]
                pointer = {"run": record["run"], "state_digest": digest(record)}
            if case.get("current_run"):
                older = {"issue": "issue", "run": "run-a", "phase": "Complete"}
                runs.insert(0, {"run": "run-a", "created_at": 0, "state": older})
                require(
                    select_current_run(None, runs) == record, "Current run fallback"
                )
            if case.get("stale_pointer"):
                newer = dict(
                    record,
                    run="run-b",
                    phase="Running",
                    verdict="pending",
                    next="aggregate",
                    artifact="not published",
                    artifact_digest=None,
                )
                runs.append({"run": "run-b", "created_at": 2, "state": newer})
            if case.get("pointer_mismatch"):
                pointer["state_digest"] = "wrong"
            runs_path.write_text(json.dumps(runs), encoding="utf-8")
            if pointer is not None:
                pointer_path.write_text(json.dumps(pointer), encoding="utf-8")
            if case.get("provider_free"):
                original_import = builtins.__import__

                def guarded_import(name, *args, **kwargs):
                    if name.startswith(("agent_flow.backends", "subprocess")):
                        raise AssertionError("provider import attempted")
                    return original_import(name, *args, **kwargs)

                with mock.patch("builtins.__import__", side_effect=guarded_import):
                    result = status_from_files(
                        pointer_path, runs_path, rules, case.get("explicit", False)
                    )
                try:
                    guarded_import("agent_flow.backends.kimi")
                except AssertionError:
                    pass
                else:
                    raise AssertionError("Provider isolation guard did not fire")
            else:
                result = status_from_files(
                    pointer_path, runs_path, rules, case.get("explicit", False)
                )
            require(case["expected"] in result["text"], f"Status: {case['id']}")
            require(
                result["emit_final"] == case["emit_final"], f"Status emit: {case['id']}"
            )
            if "artifact_presented" in case:
                require(
                    result["artifact_presented"] == case["artifact_presented"],
                    case["id"],
                )
        executed(case)
    for case in cases["cli"]:
        active_rules = rules
        if case.get("legacy_extra") or case.get("internal_overlap"):
            active_rules = copy.deepcopy(rules)
            active_rules["cli"]["legacy_backends"].extend(case.get("legacy_extra", []))
            active_rules["internal_events"].extend(case.get("internal_overlap", []))
        for token in case["tokens"]:
            require(dispatch(token, active_rules) == case["expected"], f"CLI: {token}")
        if "stop_run" in case:
            selected = case["stop_run"]
            if selected["requested"] == selected["active"]:
                require(
                    select_stop_run(selected["requested"], selected["active"])
                    == selected["active"],
                    case["id"],
                )
            else:
                try:
                    select_stop_run(selected["requested"], selected["active"])
                except AssertionError:
                    pass
                else:
                    raise AssertionError("Non-active stop run selected")
        executed(case)
    for case in cases["retention"]:
        require(
            reclaimable_classes(case["state"], rules) == case["reclaimable"],
            case["id"],
        )
        executed(case)


def check_coverage(cases: dict[str, Any], rules: dict[str, Any]) -> None:
    registrations = [
        identifier
        for identifiers in rules["case_requirements"].values()
        for identifier in identifiers
    ]
    require(
        len(registrations) == len(set(registrations)),
        "Duplicate case registration",
    )
    required = set(registrations)
    defined = {
        case["id"]
        for group in cases.values()
        if isinstance(group, list)
        for case in group
    }
    require(defined == required, f"Case registry mismatch: {defined ^ required}")
    require(EXECUTED == required, f"Unexecuted cases: {required - EXECUTED}")
    require(len(EXECUTED) == len(defined), "Duplicate case identifiers")


def process_config(
    rules: dict[str, Any], changes: dict[str, Any] | None = None
) -> dict[str, int]:
    config = dict(rules["process"])
    if changes:
        config.update(changes)
    require(config["idle_seconds"] > 0, "Idle bound")
    require(
        config["idle_seconds"]
        <= config["total_seconds"]
        <= config["total_max_seconds"],
        "Total/idle order",
    )
    require(
        0 < config["shutdown_seconds"] <= config["shutdown_max_seconds"],
        "Shutdown bound",
    )
    require(
        rules["limits"]["response_bytes"]
        < config["capture_bytes"]
        <= config["capture_max_bytes"],
        "Capture bound",
    )
    return config


def check_process(cases: dict[str, Any], rules: dict[str, Any]) -> None:
    for case in cases["process"]:
        operation = case["operation"]
        if operation == "defaults":
            config = process_config(rules)
            require(
                config["total_seconds"] == 1800 and config["idle_seconds"] == 300,
                case["id"],
            )
        elif operation == "deadline":
            config = process_config(rules)
            timed_out = (
                case["elapsed"] >= config["total_seconds"]
                or case["since_activity"] >= config["idle_seconds"]
            )
            actual = "timed_out" if timed_out else "running"
            require(actual == case["expected"], case["id"])
        elif operation == "invalid_config":
            try:
                process_config(rules, {case["field"]: case["value"]})
            except AssertionError:
                pass
            else:
                raise AssertionError(case["id"])
        elif operation == "cleanup_failure":
            result = apply_transition(
                rules, "Running", "stop", {"cleanup_success": False}
            )
            require(
                result["next"] == "Blocked" and result["blocked_cause"] == "cleanup",
                case["id"],
            )
            result = apply_transition(
                rules,
                "Blocked",
                "review_resume",
                {"blocked_cause": "cleanup", "cleanup_success": True},
            )
            require(result["next"] == "Stopped" and not result["launch"], case["id"])
        else:
            raise AssertionError(operation)
        executed(case)


def snapshot_manifest(root: Path, rules: dict[str, Any]) -> list[dict[str, Any]]:
    entries = []
    for path in root.rglob("*"):
        if path.is_dir() and not path.is_symlink():
            continue
        stat = path.lstat()
        is_link = path.is_symlink()
        if is_link:
            try:
                path.resolve().relative_to(root.resolve())
            except ValueError as error:
                raise AssertionError("Snapshot link escapes staged root") from error
        entries.append(
            {
                "path": path.relative_to(root).as_posix(),
                "type": "symlink" if is_link else "file",
                "mode": stat.st_mode,
                "size": stat.st_size,
                "sha256": (
                    None if is_link else hashlib.sha256(path.read_bytes()).hexdigest()
                ),
                "link_target": os.readlink(path) if is_link else None,
                "disposition": "present",
            }
        )
    return entries


def check_snapshots(cases: dict[str, Any], rules: dict[str, Any]) -> None:
    for case in cases["snapshot"]:
        with tempfile.TemporaryDirectory(prefix="snapshot-contract-") as directory:
            root = Path(directory)
            live = root / "live"
            live.mkdir()
            (live / "file.md").write_text("before", encoding="utf-8")
            (live / "target.md").write_text("target", encoding="utf-8")
            (live / "link").symlink_to("target.md")
            snapshot = root / "snapshot"
            shutil.copytree(live, snapshot, symlinks=True)
            before = snapshot_manifest(snapshot, rules)
            operation = case["operation"]
            if operation == "content":
                (snapshot / "file.md").write_text("after", encoding="utf-8")
            elif operation == "mode":
                (snapshot / "file.md").chmod(0o600)
            elif operation == "type":
                (snapshot / "file.md").unlink()
                (snapshot / "file.md").symlink_to("target.md")
            elif operation == "link":
                (snapshot / "link").unlink()
                (snapshot / "link").symlink_to("file.md")
            elif operation == "added":
                (snapshot / "added.md").write_text("added", encoding="utf-8")
            elif operation == "removed":
                (snapshot / "file.md").unlink()
            elif operation == "live_edit":
                (live / "file.md").write_text("after", encoding="utf-8")
                (live / "file.md").chmod(0o600)
            elif operation == "external_source_link":
                (snapshot / "external").symlink_to(live / "file.md")
            elif operation == "unchanged":
                pass
            else:
                raise AssertionError(operation)
            try:
                changed = manifest_digest(before, rules) != manifest_digest(
                    snapshot_manifest(snapshot, rules), rules
                )
            except AssertionError:
                changed = True
            require(changed == case["mutated"], case["id"])
            executed(case)


def provider_invocation(provider: str, rules: dict[str, Any]) -> dict[str, Any]:
    contract = rules["provider_transport"][provider]
    prompt_path = Path("run-dir/authoritative-prompt.md")
    prompt_bytes = b"Read <issue>/design.md"
    if provider == "kimi":
        bootstrap = (
            f"Read the authoritative task at {prompt_path} and execute it exactly. "
            "Return only the final JSON object required by that task."
        )
        argv = [
            "kimi",
            "--prompt",
            bootstrap,
            "--output-format",
            "stream-json",
            "--agent-file",
            "agent.md",
            "--skills-dir",
            "skills",
            "--add-dir",
            "run-dir",
        ]
    elif provider == "codex":
        argv = [
            "codex",
            "exec",
            "--json",
            "--model",
            "configured-model",
            "--config",
            "model_reasoning_effort=configured",
            "--ignore-user-config",
            "--ignore-rules",
            "--config",
            "approval_policy=never",
            "--sandbox",
            "read-only",
            "--skip-git-repo-check",
            "--cd",
            "snapshot",
            "--output-schema",
            "schema.json",
            "--output-last-message",
            "raw.json",
        ]
        for feature in contract["disabled_features"]:
            argv.extend(["--disable", feature])
        argv.append("-")
    elif provider == "claude":
        argv = [
            "claude",
            "-p",
            "--safe-mode",
            "--strict-mcp-config",
            "--disable-slash-commands",
            "--no-session-persistence",
            "--output-format",
            "json",
            "--json-schema",
            "schema.json",
            "--tools",
            "Read,Grep,Glob",
            "--permission-mode",
            "dontAsk",
            "--add-dir",
            "run-dir",
        ]
    else:
        raise AssertionError(provider)
    return {
        "argv": argv,
        "prompt_channel": contract["prompt_channel"],
        "prompt_path": prompt_path,
        "prompt_bytes": prompt_bytes,
        "prompt_digest": hashlib.sha256(prompt_bytes).hexdigest(),
        "raw_output": Path("state-home/run/raw.json"),
        "scratch": Path("disposable-slot-scratch"),
    }


def check_provider_transport(cases: dict[str, Any], rules: dict[str, Any]) -> None:
    for case in cases["transport"]:
        provider = case["provider"]
        contract = rules["provider_transport"][provider]
        invocation = provider_invocation(provider, rules)
        argv = invocation["argv"]
        if "remove_flag" in case:
            index = argv.index(case["remove_flag"])
            width = 1 if case["remove_flag"] == "--safe-mode" else 2
            del argv[index : index + width]
        if "remove_feature" in case:
            index = argv.index(case["remove_feature"])
            del argv[index - 1 : index + 1]
        if case.get("positional_prompt"):
            index = argv.index(contract["variadic_option"])
            argv.insert(index + 2, "positional-prompt")
        if "prompt_channel" in case:
            invocation["prompt_channel"] = case["prompt_channel"]
        if case.get("prompt_missing"):
            invocation["prompt_bytes"] = None
        if case.get("prompt_mutated"):
            invocation["prompt_bytes"] = b"mutated"
        if case.get("prompt_redirected"):
            invocation["prompt_path"] = Path("run-dir/other.md")
        valid = all(flag in argv for flag in contract["required_flags"])
        valid = valid and all(
            value in argv for value in contract.get("required_values", [])
        )
        for feature in contract.get("disabled_features", []):
            index = argv.index(feature) if feature in argv else -1
            valid = valid and index > 0 and argv[index - 1] == "--disable"
        valid = valid and invocation["prompt_channel"] == contract["prompt_channel"]
        if provider == "claude":
            tools = argv.index(contract["variadic_option"])
            following = argv[tools + 2] if tools + 2 < len(argv) else ""
            valid = valid and following.startswith("-")
        if provider == "kimi" and "--prompt" in argv:
            bootstrap = argv[argv.index("--prompt") + 1]
            valid = valid and bool(bootstrap)
            valid = valid and str(contract["prompt_file"]) == str(
                invocation["prompt_path"]
            )
            valid = valid and str(invocation["prompt_path"]) in bootstrap
            valid = valid and invocation["prompt_bytes"] is not None
            if invocation["prompt_bytes"] is not None:
                valid = (
                    valid
                    and hashlib.sha256(invocation["prompt_bytes"]).hexdigest()
                    == invocation["prompt_digest"]
                )
        if provider == "codex":
            valid = valid and argv[-1] == "-"
        try:
            invocation["raw_output"].relative_to(invocation["scratch"])
        except ValueError:
            raw_is_supervisor_owned = True
        else:
            raw_is_supervisor_owned = False
        valid = (
            valid
            and raw_is_supervisor_owned
            and rules["provider_transport"]["raw_output_owner"].startswith("supervisor")
        )
        require(valid == case["valid"], case["id"])
        executed(case)


GROUPS = (
    ("requests", check_requests),
    ("responses_and_transport", check_responses),
    ("slots_and_verdicts", check_slots),
    ("state_matrix", check_state),
    ("artifacts", check_artifacts),
    ("fingerprints", check_fingerprints),
    ("status_and_cli", check_status_cli),
    ("process_bounds", check_process),
    ("snapshot_mutation", check_snapshots),
    ("provider_transport", check_provider_transport),
    ("coverage", check_coverage),
)


def main() -> int:
    cases = load("cases.json")
    rules = load("rules.json")
    results = {}
    for name, function in GROUPS:
        try:
            function(cases, rules)
        except Exception as error:
            results[name] = {"status": "failed", "error": str(error)}
        else:
            results[name] = {"status": "passed"}
    report = {
        "contract_version": 1,
        "status": (
            "passed"
            if all(item["status"] == "passed" for item in results.values())
            else "failed"
        ),
        "meaning": "registered discriminating local cases passed; not approval or production proof",
        "groups": results,
        "executed_case_count": len(EXECUTED),
        "executed_case_ids": sorted(EXECUTED),
        "unexecuted_registered_cases": sorted(
            {
                identifier
                for identifiers in rules["case_requirements"].values()
                for identifier in identifiers
            }
            - EXECUTED
        ),
        "unchecked": [
            "real provider CLI behavior, fresh sessions and process cleanup",
            "filesystem power-loss durability",
            "production parser/CLI/provider-free import conformance",
            "full repository snapshot staging and mutation timing",
            "production implementation conformance",
        ],
    }
    print(json.dumps(report, indent=2))
    return 0 if report["status"] == "passed" else 1


if __name__ == "__main__":
    raise SystemExit(main())
