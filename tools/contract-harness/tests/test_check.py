from __future__ import annotations

import copy
import hashlib
import importlib.util
import json
import shutil
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture(scope="module")
def harness():
    spec = importlib.util.spec_from_file_location(
        "round_contract_check", ROOT / "check.py"
    )
    module = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    spec.loader.exec_module(module)
    return module


@pytest.fixture(autouse=True)
def clear_executed_cases(harness):
    harness.EXECUTED.clear()
    yield
    harness.EXECUTED.clear()


@pytest.fixture
def rules(harness):
    return harness.load("rules.json")


@pytest.fixture
def cases(harness):
    return harness.load("cases.json")


@pytest.fixture
def response_schema(harness):
    return harness.load("response.schema.json")


def request_markdown(exclusions: str = "None") -> str:
    return (
        "# Round Review Request — example\n"
        "**Repository:** `/repo`\n"
        "**Issue Folder:** `/repo/planning/issue`\n"
        "**Review Kind:** design\n"
        "**Supporting Documents:** None\n"
        f"**Exclusions:** {exclusions}\n\n"
        "## Observed-Failure Ledger\n\n"
        "No ledger exists for this work.\n"
    )


def slot_case(harness, identifier: str, **changes):
    return {"id": identifier, "kind": "all_empty", "complete": True, **changes}


def test_request_parser_preserves_ledger_and_quoted_label_content(harness):
    text = request_markdown("`goal,with,commas`").replace(
        "No ledger exists for this work.",
        "~~~markdown\n## 2026-12-03 Example\n**Status:** open\n"
        "**Evidence:** preserved\n~~~",
    )
    parsed = harness.parse_markdown_request(text)
    assert parsed["review_kind"] == "design"
    assert parsed["exclusions"] == ["goal,with,commas"]
    assert parsed["supporting_documents"] == []


@pytest.mark.parametrize(
    "raw",
    [
        "unquoted",
        "`a.md` `b.md`",
        ", `a.md`",
        "`a.md`,",
        "`a.md`,, `b.md`",
        "`a.md",
    ],
)
def test_list_parser_rejects_unquoted_and_malformed_separators(harness, raw):
    with pytest.raises(ValueError, match="backtick|separator|expected"):
        harness.parse_list(raw)


def test_every_completed_response_requires_nonexcluded_covered_evidence(
    harness, rules, response_schema
):
    response = harness.base_response("completed")
    response["requirement_coverage"] = []
    errors = harness.validate_response(
        response, response_schema, rules, harness.request_context([])
    )
    assert "nonexcluded covered row" in errors[-1]


def test_requirement_matching_uses_the_same_normalized_labels_on_both_sides(
    harness, rules, response_schema
):
    request = harness.request_context(["Non-Goal"])
    response = harness.base_response("empty")
    response["requirement_coverage"].append(
        {"requirement": " non-goal  ", "status": "deferred", "evidence": "request"}
    )
    assert not harness.validate_response(response, response_schema, rules, request)
    response["requirement_coverage"] = [
        {"requirement": "Non-Goal", "status": "covered", "evidence": "excluded"}
    ]
    assert harness.validate_response(response, response_schema, rules, request)


@pytest.mark.parametrize("raw", [b"", b"not json", b"[]", b"null", b"\xff"])
def test_raw_transport_classifies_malformed_bytes_without_raising(
    harness, rules, response_schema, raw
):
    result = harness.parse_transport(
        raw, response_schema, rules, harness.request_context([])
    )
    assert result == {"outcome": "malformed"}


def test_raw_transport_enforces_exact_byte_boundary_before_parsing(
    harness, rules, response_schema
):
    raw = harness.canonical_bytes(harness.base_response("empty"))
    limit = rules["limits"]["response_bytes"]
    exact = raw + b" " * (limit - len(raw))
    assert (
        harness.parse_transport(
            exact, response_schema, rules, harness.request_context([])
        )["outcome"]
        == "response_ready"
    )
    assert (
        harness.parse_transport(
            exact + b" ", response_schema, rules, harness.request_context([])
        )["outcome"]
        == "malformed"
    )


def test_raw_transport_translates_parser_resource_failures_to_malformed(
    harness, rules, response_schema, monkeypatch
):
    raw = harness.canonical_bytes(harness.base_response("empty"))
    nested = "[" * 2000 + "]" * 2000
    assert (
        harness.parse_transport(
            nested.encode(), response_schema, rules, harness.request_context([])
        )["outcome"]
        == "malformed"
    )

    def fail_parse(_):
        raise MemoryError("injected")

    monkeypatch.setattr(harness.json, "loads", fail_parse)
    assert (
        harness.parse_transport(
            raw, response_schema, rules, harness.request_context([])
        )["outcome"]
        == "malformed"
    )


@pytest.mark.parametrize(
    ("severity", "coverage", "gaps", "expected"),
    [
        (None, "covered", [], "COMPLETE"),
        ("Low", "gap", [], "COMPLETE"),
        ("Low", "covered", ["real provider unchecked"], "COMPLETE"),
        ("Medium", "covered", [], "CHANGES REQUESTED"),
        ("High", "covered", [], "CHANGES REQUESTED"),
        ("Critical", "covered", [], "REJECTED"),
    ],
)
def test_slot_verdict_uses_only_complete_evidence_and_explicit_severity_ladder(
    harness, rules, response_schema, severity, coverage, gaps, expected
):
    case = slot_case(
        harness,
        "fixture",
        kind="findings" if severity else "all_empty",
        severity=severity,
        coverage=coverage,
        verification_gaps=gaps,
    )
    result = harness.evaluate_slots(case, rules, response_schema)
    assert result["complete"] is True
    assert result["verdict"] == expected


@pytest.mark.parametrize(
    "mutation",
    [
        "raw_request",
        "normalized_prompt",
        "snapshot_manifest",
        "provider_flags",
        "cli_version",
    ],
)
def test_each_evidence_identity_mutation_prevents_publication(
    harness, rules, response_schema, mutation
):
    case = slot_case(
        harness, "fixture", kind="mismatch", identity_mutation=mutation, complete=False
    )
    result = harness.evaluate_slots(case, rules, response_schema)
    assert result["identity_match"] is False
    assert result["verdict"] == "UNPUBLISHED"


def test_stop_signals_live_holder_without_launching_or_taking_a_new_lease(
    harness, rules
):
    result = harness.apply_transition(
        rules,
        "Running",
        "stop",
        {"holder": "live", "cleanup_success": True},
        external=True,
    )
    assert result["next"] == "Stopped"
    assert result["cleanup"] is True
    assert result["launch"] is False


@pytest.mark.parametrize("command", ["review", "review_resume"])
def test_live_holder_refuses_new_review_and_resume_before_launch(
    harness, rules, command
):
    context = {"holder": "live"}
    if command == "review_resume":
        context.update(
            blocked_cause="provider",
            recovery_used=False,
            identity="match",
            failure_only=True,
        )
    result = harness.apply_transition(rules, "Blocked", command, context, external=True)
    assert result["refused"] is True
    assert result["launch"] is False


def test_exact_recovery_reuses_completed_siblings_and_consumes_one_resume(
    harness, rules
):
    required = set(rules["fingerprint"]["slot_inputs"])
    slots = {}
    for provider in rules["required_providers"]:
        identity = {name: f"{provider}:{name}" for name in required}
        slots[provider] = {
            "outcome": "failed" if provider == "codex" else "completed_findings",
            "identity": identity,
            "expected_identity": dict(identity),
        }
    decision = harness.derive_recovery(slots, rules, recovery_used=False)
    assert decision["launch"] == ["codex"]
    assert set(decision["reuse"]) == {"kimi", "claude"}
    assert decision["consume_recovery"] is True
    assert (
        harness.derive_recovery(slots, rules, recovery_used=True)["command"] == "refuse"
    )


def test_complete_slots_reconcile_to_finalization_without_provider_or_recovery(
    harness, rules
):
    result = harness.apply_transition(
        rules, "Running", "reconcile", {"holder": "dead", "slots_complete": True}
    )
    assert result["next"] == "Finalizing"
    assert result["launch"] is False
    assert result["consume_recovery"] is False


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("idle_seconds", 0),
        ("total_seconds", 3601),
        ("shutdown_seconds", 0),
        ("shutdown_seconds", 31),
        ("capture_bytes", 524288),
        ("capture_bytes", 8388609),
    ],
)
def test_process_configuration_rejects_each_independent_bound_violation(
    harness, rules, field, value
):
    with pytest.raises(AssertionError):
        harness.process_config(rules, {field: value})


def test_identity_reuse_requires_complete_known_exact_keys_without_credentials(
    harness, rules
):
    required = set(rules["fingerprint"]["slot_inputs"])
    current = {name: name for name in required}
    previous = dict(current)
    assert harness.reuse_allowed(current, previous, required)
    assert not harness.reuse_allowed({}, {}, required)
    missing = dict(current)
    del missing["cli_version"]
    assert not harness.reuse_allowed(missing, previous, required)
    unknown = dict(current, cli_version=None)
    assert not harness.reuse_allowed(unknown, previous, required)
    with_credential = dict(current, credential="secret")
    assert not harness.reuse_allowed(with_credential, dict(with_credential), required)


def test_manifest_rejects_normalized_path_aliases(harness, rules):
    with pytest.raises(AssertionError, match="Duplicate normalized manifest path"):
        harness.manifest_digest(
            [harness.manifest_entry("a/b"), harness.manifest_entry("a/./b")], rules
        )


def test_prompt_normalization_preserves_sibling_roots_and_literal_placeholders(harness):
    text = (
        "Read /repo/planning/issue/design.md; /repo/planning/issue2/a; /repo2; <issue>"
    )
    normalized = harness.normalize_prompt(text, "/repo", "/repo/planning/issue")
    assert normalized == (
        "Read <issue>/design.md; <repository>/planning/issue2/a; /repo2; <issue>"
    )


def test_cli_exposes_stop_and_never_dispatches_internal_events(harness, rules):
    assert harness.dispatch("stop", rules) == "neutral"
    assert harness.dispatch("codex", rules) == "legacy"
    for event in rules["internal_events"]:
        assert harness.dispatch(event, rules) == "refuse"


def test_current_run_selection_rejects_digest_mismatch_and_stale_valid_pointer(harness):
    old = {"phase": "Complete", "run": "run-a"}
    new = {"phase": "Running", "run": "run-b"}
    runs = [
        {"run": "run-a", "created_at": 1, "state": old},
        {"run": "run-b", "created_at": 2, "state": new},
    ]
    with pytest.raises(ValueError, match="stale"):
        harness.select_current_run(
            {"run": "run-a", "state_digest": harness.digest(old)}, runs
        )
    with pytest.raises(ValueError, match="mismatch"):
        harness.select_current_run({"run": "run-b", "state_digest": "wrong"}, runs)
    assert harness.select_current_run(None, runs) == new


def test_artifact_mismatch_status_is_unpublished_and_actionable(harness, rules, cases):
    case = copy.deepcopy(
        next(case for case in cases["status"] if case["id"] == "status.mismatch")
    )
    case["record"]["artifact_digest"] = hashlib.sha256(b"expected").hexdigest()
    result = harness.render_status(case, rules)
    assert "Phase: Blocked" in result["text"]
    assert "Verdict: UNPUBLISHED" in result["text"]
    assert "start a new review" in result["text"]
    assert result["artifact_presented"] is False


def test_schema_subset_rejects_unsupported_keywords(harness):
    schema = harness.load("response.schema.json")
    schema["maxItems"] = 100
    with pytest.raises(AssertionError, match="Unsupported schema keywords"):
        harness.validate_schema_subset(schema)


def test_coverage_registry_detects_missing_and_unexecuted_cases(harness, rules, cases):
    required = {
        identifier
        for identifiers in rules["case_requirements"].values()
        for identifier in identifiers
    }
    harness.EXECUTED.update(required)
    missing = copy.deepcopy(cases)
    missing["slots"] = missing["slots"][:-1]
    with pytest.raises(AssertionError, match="Case registry mismatch"):
        harness.check_coverage(missing, rules)
    harness.EXECUTED.remove(next(iter(required)))
    with pytest.raises(AssertionError, match="Unexecuted cases"):
        harness.check_coverage(cases, rules)


def artifact_identity(repository: Path, issue: Path) -> dict:
    return {
        "repository": str(repository),
        "issue": str(issue),
        "run": "00000000-0000-4000-8000-000000000001",
        "review_kind": "design",
        "evidence_digest": hashlib.sha256(b"evidence").hexdigest(),
    }


@pytest.mark.integration
def test_request_validation_rejects_external_support_link_and_accepts_internal_link(
    harness, tmp_path
):
    repository = tmp_path / "repo"
    issue = repository / "issue"
    issue.mkdir(parents=True)
    (issue / "design.md").write_text("design", encoding="utf-8")
    (repository / "actual.md").write_text("evidence", encoding="utf-8")
    (repository / "internal-link").symlink_to(repository / "actual.md")
    outside = tmp_path / "outside"
    outside.mkdir()
    (outside / "secret.md").write_text("outside", encoding="utf-8")
    (repository / "external-link").symlink_to(outside, target_is_directory=True)
    schema = harness.load("request.schema.json")
    valid = harness.parse_markdown_request(request_markdown())
    valid["repository"] = str(repository)
    valid["issue_folder"] = str(issue)
    valid["supporting_documents"] = ["internal-link"]
    assert not harness.validate_request(valid, schema)
    valid["supporting_documents"] = ["external-link/secret.md"]
    assert "support symlink escape" in harness.validate_request(valid, schema)


@pytest.mark.integration
def test_request_read_failure_is_reported_before_snapshot_or_artifact_writes(
    harness, tmp_path, monkeypatch
):
    repository = tmp_path / "repo"
    issue = repository / "issue"
    issue.mkdir(parents=True)
    (issue / "design.md").write_text("design", encoding="utf-8")
    (repository / "actual.md").write_text("evidence", encoding="utf-8")
    request = harness.parse_markdown_request(request_markdown())
    request.update(
        repository=str(repository),
        issue_folder=str(issue),
        supporting_documents=["actual.md"],
    )

    def fail_open(*_args, **_kwargs):
        raise OSError("injected read failure")

    schema = harness.load("request.schema.json")
    monkeypatch.setattr(Path, "open", fail_open)
    errors = harness.validate_request(request, schema)
    assert "support cannot be opened for reading" in errors
    assert not (issue / "snapshot").exists()
    assert not (issue / "round-reviews").exists()


@pytest.mark.integration
def test_artifact_creation_adoption_and_foreign_content_preservation(
    harness, rules, tmp_path
):
    repository = tmp_path / "repo"
    issue = repository / "issue"
    identity = artifact_identity(repository, issue)
    artifact = harness.render_artifact(
        identity,
        "COMPLETE",
        rules["artifact"]["identity_fields"],
        rules["artifact"]["status_values"],
        rules["artifact"]["required_body"],
    )
    destination = issue / "round-reviews" / f"run-{identity['run']}" / "review.md"
    destination.parent.mkdir(parents=True)
    arguments = (
        destination,
        artifact,
        identity,
        rules["artifact"]["identity_fields"],
        rules["artifact"]["status_values"],
        rules["artifact"]["required_body"],
    )
    assert harness.create_once(*arguments) == "created"
    assert harness.create_once(*arguments) == "adopted"
    content = destination.read_text(encoding="utf-8")
    for heading in rules["artifact"]["required_body"]:
        assert heading in content
    other_identity = dict(
        identity,
        run="00000000-0000-4000-8000-000000000099",
        evidence_digest=hashlib.sha256(b"other").hexdigest(),
    )
    other = harness.render_artifact(
        other_identity,
        "COMPLETE",
        rules["artifact"]["identity_fields"],
        rules["artifact"]["status_values"],
        rules["artifact"]["required_body"],
    )
    destination.write_text(other, encoding="utf-8")
    assert harness.create_once(*arguments) == "foreign"
    assert destination.read_text(encoding="utf-8") == other


@pytest.mark.integration
def test_artifact_rejects_non_uuid_and_missing_body_without_creating_a_file(
    harness, rules, tmp_path
):
    repository = tmp_path / "repo"
    issue = repository / "issue"
    issue.mkdir(parents=True)
    identity = artifact_identity(repository, issue)
    with pytest.raises(AssertionError, match="canonical UUID"):
        harness.render_artifact(
            dict(identity, run="run-1"),
            "COMPLETE",
            rules["artifact"]["identity_fields"],
            rules["artifact"]["status_values"],
            rules["artifact"]["required_body"],
        )
    body = harness.default_artifact_body()
    del body["## Findings"]
    with pytest.raises(AssertionError, match="Artifact body sections"):
        harness.render_artifact(
            identity,
            "COMPLETE",
            rules["artifact"]["identity_fields"],
            rules["artifact"]["status_values"],
            rules["artifact"]["required_body"],
            body,
        )
    assert not (issue / "round-reviews").exists()


@pytest.mark.integration
def test_live_source_edit_preserves_copied_snapshot_and_external_source_link_fails(
    harness, rules, tmp_path
):
    live = tmp_path / "live"
    live.mkdir()
    (live / "file.md").write_text("before", encoding="utf-8")
    (live / "target.md").write_text("target", encoding="utf-8")
    (live / "link").symlink_to("target.md")
    snapshot = tmp_path / "snapshot"
    shutil.copytree(live, snapshot, symlinks=True)
    before = harness.manifest_digest(harness.snapshot_manifest(snapshot, rules), rules)
    (live / "file.md").write_text("after", encoding="utf-8")
    (live / "file.md").chmod(0o600)
    assert (
        harness.manifest_digest(harness.snapshot_manifest(snapshot, rules), rules)
        == before
    )
    (snapshot / "external").symlink_to(live / "file.md")
    with pytest.raises(AssertionError, match="escapes staged root"):
        harness.snapshot_manifest(snapshot, rules)


@pytest.mark.integration
def test_atomic_lease_has_one_owner_and_can_be_reused_after_release(harness, tmp_path):
    lease = tmp_path / "run.lock"
    assert harness.acquire_lease(lease) is True
    assert harness.acquire_lease(lease) is False
    lease.unlink()
    assert harness.acquire_lease(lease) is True


@pytest.mark.integration
def test_harness_entrypoint_reports_every_registered_case_as_executed(
    harness, rules, capsys
):
    assert harness.main() == 0
    report = json.loads(capsys.readouterr().out)
    required = {
        identifier
        for identifiers in rules["case_requirements"].values()
        for identifier in identifiers
    }
    assert report["status"] == "passed"
    assert set(report["executed_case_ids"]) == required
    assert report["executed_case_count"] == len(required)
    assert report["unexecuted_registered_cases"] == []


def test_request_ledger_requires_entries_or_explicit_absence(harness):
    with pytest.raises(ValueError, match="exactly one"):
        harness.parse_markdown_request(
            request_markdown().replace(
                "\n## Observed-Failure Ledger\n\nNo ledger exists for this work.\n",
                "",
            )
        )
    with pytest.raises(ValueError, match="empty"):
        harness.parse_markdown_request(
            request_markdown().replace("No ledger exists for this work.", "")
        )
    with pytest.raises(ValueError, match="Evidence"):
        harness.parse_markdown_request(
            request_markdown().replace(
                "No ledger exists for this work.",
                "~~~markdown\n## 2026-12-03 Example\n**Status:** open\n~~~",
            )
        )
    assert harness.parse_markdown_request(request_markdown())["review_kind"] == "design"


@pytest.mark.integration
def test_design_source_must_be_a_readable_regular_file(harness, tmp_path):
    repository = tmp_path / "repo"
    issue = repository / "issue"
    issue.mkdir(parents=True)
    request = harness.parse_markdown_request(request_markdown())
    request.update(repository=str(repository), issue_folder=str(issue))
    schema = harness.load("request.schema.json")
    assert "design is not a regular readable file" in harness.validate_request(
        request, schema
    )
    (issue / "design.md").mkdir()
    assert "design is not a regular readable file" in harness.validate_request(
        request, schema
    )
    (issue / "design.md").rmdir()
    (issue / "design.md").write_text("design", encoding="utf-8")
    assert not harness.validate_request(request, schema)


def test_response_schema_uses_required_decline_reason_sentinel(
    harness, rules, response_schema
):
    assert "$schema" not in response_schema
    assert "decline_reason" in response_schema["required"]
    for kind in ("completed", "empty", "declined"):
        response = harness.base_response(kind)
        assert not harness.validate_response(
            response, response_schema, rules, harness.request_context([])
        )


def test_noncurrent_resume_refuses_before_launch(harness, rules):
    context = {
        "current": False,
        "blocked_cause": "provider",
        "recovery_used": False,
        "identity": "match",
        "failure_only": True,
    }
    result = harness.apply_transition(
        rules, "Blocked", "review_resume", context, external=True
    )
    assert result["refused"] is True
    assert result["launch"] is False
    assert result["next"] == "Blocked"
    context["current"] = True
    assert (
        harness.apply_transition(
            rules, "Blocked", "review_resume", context, external=True
        )["launch"]
        is True
    )


def test_duplicate_case_registrations_fail_within_and_across_groups(
    harness, rules, cases
):
    required = {
        identifier
        for identifiers in rules["case_requirements"].values()
        for identifier in identifiers
    }
    harness.EXECUTED.update(required)
    within = copy.deepcopy(rules)
    within["case_requirements"]["request-positive"].append("request.valid")
    with pytest.raises(AssertionError, match="Duplicate case registration"):
        harness.check_coverage(cases, within)
    across = copy.deepcopy(rules)
    across["case_requirements"]["request-negative"].append("request.valid")
    with pytest.raises(AssertionError, match="Duplicate case registration"):
        harness.check_coverage(cases, across)


def test_internal_event_overlap_remains_refused_even_when_neutral(harness, rules):
    active = copy.deepcopy(rules)
    active["internal_events"].append("status")
    assert harness.dispatch("status", active) == "refuse"
    active["cli"]["internal_events_external"] = True
    assert harness.dispatch("status", active) == "neutral"


def test_retention_and_stop_run_guards(harness, rules):
    assert harness.reclaimable_classes("Complete", rules) == [
        "snapshot_payload",
        "scratch",
    ]
    assert harness.reclaimable_classes("Running", rules) == []
    assert harness.reclaimable_classes("Blocked", rules) == []
    assert harness.select_stop_run("run-a", "run-a") == "run-a"
    with pytest.raises(AssertionError, match="not active"):
        harness.select_stop_run("run-a", "run-b")


def test_kimi_invocation_binds_bootstrap_to_exact_prompt_digest(harness, rules):
    invocation = harness.provider_invocation("kimi", rules)
    bootstrap = invocation["argv"][invocation["argv"].index("--prompt") + 1]
    assert str(invocation["prompt_path"]) in bootstrap
    assert invocation["prompt_path"] == Path("run-dir/authoritative-prompt.md")
    assert (
        hashlib.sha256(invocation["prompt_bytes"]).hexdigest()
        == invocation["prompt_digest"]
    )


def write_status_state(
    harness, root: Path, record: dict, artifact_content: bytes = b"artifact"
):
    if record["phase"] == "Complete":
        record["artifact_digest"] = hashlib.sha256(b"artifact").hexdigest()
        artifact = root / "review.md"
        artifact.write_bytes(artifact_content)
        record["artifact"] = str(artifact)
    else:
        record["artifact_digest"] = None
    runs = [{"run": record["run"], "created_at": 1, "state": record}]
    (root / "runs.json").write_text(json.dumps(runs), encoding="utf-8")
    pointer = {"run": record["run"], "state_digest": harness.digest(record)}
    (root / "current-run.json").write_text(json.dumps(pointer), encoding="utf-8")
    return runs, pointer


@pytest.mark.integration
def test_status_composes_real_pointer_state_and_artifact_files(
    harness, rules, tmp_path
):
    record = {
        "issue": "issue",
        "run": "run-a",
        "phase": "Complete",
        "providers": ["kimi", "codex", "claude"],
        "verdict": "COMPLETE",
        "blockers": [],
        "next": "none",
        "verification_gaps": 0,
        "artifact": "review.md",
    }
    runs, pointer = write_status_state(harness, tmp_path, record)
    result = harness.status_from_files(
        tmp_path / "current-run.json", tmp_path / "runs.json", rules, True
    )
    assert "Phase: Complete" in result["text"]
    assert result["artifact_presented"] is True

    newer = dict(
        record,
        run="run-b",
        phase="Running",
        providers=["kimi"],
        verdict="pending",
        next="aggregate",
        artifact="not published",
        artifact_digest=None,
    )
    runs.append({"run": "run-b", "created_at": 2, "state": newer})
    (tmp_path / "runs.json").write_text(json.dumps(runs), encoding="utf-8")
    (tmp_path / "current-run.json").write_text(json.dumps(pointer), encoding="utf-8")
    result = harness.status_from_files(
        tmp_path / "current-run.json", tmp_path / "runs.json", rules, True
    )
    assert "Phase: Blocked" in result["text"]
    assert result["artifact_presented"] is False

    runs.pop()
    (tmp_path / "runs.json").write_text(json.dumps(runs), encoding="utf-8")
    (tmp_path / "review.md").write_bytes(b"wrong")
    result = harness.status_from_files(
        tmp_path / "current-run.json", tmp_path / "runs.json", rules, True
    )
    assert "Verdict: UNPUBLISHED" in result["text"]

    record["providers"] = ["kimi"]
    pointer["state_digest"] = harness.digest(record)
    (tmp_path / "runs.json").write_text(json.dumps(runs), encoding="utf-8")
    (tmp_path / "current-run.json").write_text(json.dumps(pointer), encoding="utf-8")
    result = harness.status_from_files(
        tmp_path / "current-run.json", tmp_path / "runs.json", rules, True
    )
    assert "Complete run lacks required providers" in result["text"]
    assert result["artifact_presented"] is False


@pytest.mark.integration
def test_missing_explicit_status_does_not_import_providers(
    harness, rules, tmp_path, monkeypatch
):
    (tmp_path / "runs.json").write_text("[]", encoding="utf-8")
    original_import = __import__

    def guarded_import(name, *args, **kwargs):
        if name.startswith(("agent_flow.backends", "subprocess")):
            raise AssertionError("provider import attempted")
        return original_import(name, *args, **kwargs)

    monkeypatch.setattr("builtins.__import__", guarded_import)
    result = harness.status_from_files(
        tmp_path / "current-run.json", tmp_path / "runs.json", rules, True
    )
    assert result == {
        "text": "NO ACTIVE WORKFLOW",
        "emit_final": True,
        "artifact_presented": False,
    }
    with pytest.raises(AssertionError, match="provider import"):
        guarded_import("agent_flow.backends.kimi")


@pytest.mark.integration
@pytest.mark.parametrize("target", ["round-reviews", "run", "destination"])
def test_artifact_rejects_symlink_ancestors_and_destination(
    harness, rules, tmp_path, target
):
    repository = tmp_path / "repo"
    issue = repository / "issue"
    issue.mkdir(parents=True)
    external = tmp_path / "external"
    external.mkdir()
    identity = artifact_identity(repository, issue)
    artifact = harness.render_artifact(
        identity,
        "COMPLETE",
        rules["artifact"]["identity_fields"],
        rules["artifact"]["status_values"],
        rules["artifact"]["required_body"],
    )
    destination = issue / "round-reviews" / f"run-{identity['run']}" / "review.md"
    if target == "round-reviews":
        (issue / "round-reviews").symlink_to(external, target_is_directory=True)
        (external / f"run-{identity['run']}").mkdir()
    elif target == "run":
        (issue / "round-reviews").mkdir()
        (issue / "round-reviews" / f"run-{identity['run']}").symlink_to(
            external, target_is_directory=True
        )
    else:
        destination.parent.mkdir(parents=True)
        actual = external / "review.md"
        actual.write_text(artifact, encoding="utf-8")
        destination.symlink_to(actual)
    assert (
        harness.create_once(
            destination,
            artifact,
            identity,
            rules["artifact"]["identity_fields"],
            rules["artifact"]["status_values"],
            rules["artifact"]["required_body"],
        )
        == "foreign"
    )
    if target == "destination":
        assert (external / "review.md").read_text(encoding="utf-8") == artifact
    else:
        assert not (external / "review.md").exists()
        assert not (external / f"run-{identity['run']}" / "review.md").exists()


@pytest.mark.integration
def test_legacy_guard_checks_resolved_reserved_alias_and_positive_control(
    harness, rules, tmp_path
):
    repository = tmp_path / "repo"
    issue = repository / "issue"
    issue.mkdir(parents=True)
    reserved = issue / "round-reviews"
    reserved.mkdir()
    (issue / "ordinary").symlink_to(reserved, target_is_directory=True)
    assert harness.reserved_destination(
        repository, issue / "ordinary" / "review.md", "round-reviews"
    )
    assert not harness.reserved_destination(
        repository, issue / "review.md", "round-reviews"
    )
