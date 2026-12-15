"""Kimi review-request normalization and staged source evidence."""

from __future__ import annotations

import io
import json
import os
import re
import shutil
import subprocess
import tarfile
from dataclasses import dataclass
from pathlib import Path

from .contracts import ReviewRequest
from .exceptions import ValidationError
from .invocation import EvidenceEntry

_FIELD = re.compile(r"^\*\*(?P<name>[^*]+):\*\*\s*(?P<value>.*)$")
_HEADING = re.compile(r"^##\s+(.+?)\s*$")
_REVISION = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._/@{}^~+:-]*$")


@dataclass(frozen=True)
class EvidencePlan:
    entries: tuple[EvidenceEntry, ...]
    manifest_path: Path


def prepare_review_evidence(request: ReviewRequest, run_directory: Path) -> EvidencePlan:
    fields = _context_fields(request.raw_markdown)
    if "Article" in fields or "Companion code repo" in fields:
        raise ValidationError(
            "External-agent review does not support article factual-accuracy requests; "
            "use a research-capable review workflow."
        )
    design = _parse_locator(fields.get("Design doc"), request.repository, "Design doc")
    bundle = _parse_locator(fields.get("Review bundle"), request.repository, "Review bundle")
    scope = request.review_scope.strip()
    if scope.startswith("-"):
        raise ValidationError("Review Scope must not be option-shaped.")

    evidence_directory = run_directory / "evidence"
    evidence_directory.mkdir(parents=True, exist_ok=True)
    entries: list[EvidenceEntry] = []
    semantics = "design-only"
    design_is_scope = bool(
        design is not None and _scope_names_path(scope, request.repository, design.path)
    )

    if scope == "working-tree":
        semantics = "working-tree plus any supplied bundle/design"
        entries.extend(_working_tree(request.repository, evidence_directory))
    elif not design_is_scope and _looks_like_revision(scope):
        semantics = _revision_semantics(scope)
        entries.append(_revision_diff(request.repository, scope, evidence_directory))
        entries.append(_revision_tree(request.repository, scope, evidence_directory))
    elif bundle is not None:
        semantics = "review bundle plus optional design"
    elif design is not None:
        semantics = "design-only"
    else:
        raise ValidationError(
            "Review requires working-tree, a validated Git revision/range, "
            "a readable Review bundle, or a readable Design doc."
        )

    if bundle is not None:
        entries.append(_stage_file(bundle, evidence_directory, "bundle"))
    if design is not None:
        entries.append(_stage_file(design, evidence_directory, "design"))

    manifest_path = run_directory / "evidence-manifest.json"
    manifest_path.write_text(
        json.dumps(
            {
                "repository": str(request.repository),
                "review_scope": scope,
                "semantics": semantics,
                "entries": [
                    {
                        "kind": entry.kind,
                        "original": entry.original,
                        "staged_path": str(entry.staged_path),
                        "line_count": entry.line_count,
                    }
                    for entry in entries
                ],
            },
            indent=2,
        )
        + "\n",
        encoding="utf-8",
    )
    return EvidencePlan(tuple(entries), manifest_path)


def evidence_prompt(plan: EvidencePlan) -> str:
    lines = [
        "Staged review evidence is available through the temporary workspace.",
        f"Evidence manifest: {plan.manifest_path}",
    ]
    for entry in plan.entries:
        suffix = f" ({entry.line_count} lines)" if entry.line_count is not None else ""
        lines.append(f"- {entry.kind}: {entry.staged_path}{suffix}; original: {entry.original}")
    lines.append(
        "Staged evidence is authoritative; never substitute mutable checkout contents for it."
    )
    lines.append("Read every required source and state any remaining verification gap explicitly.")
    return "\n".join(lines)


@dataclass(frozen=True)
class _Locator:
    path: Path
    original: str
    line_count: int | None


def _context_fields(markdown: str) -> dict[str, list[str]]:
    fields: dict[str, list[str]] = {}
    in_context = False
    fenced = False
    for line in markdown.splitlines():
        stripped = line.strip()
        if stripped.startswith("```") or stripped.startswith("~~~"):
            fenced = not fenced
            continue
        heading = _HEADING.match(line) if not fenced else None
        if heading:
            title = heading.group(1).strip()
            if in_context:
                break
            in_context = title == "Context"
            continue
        if not in_context or fenced:
            continue
        match = _FIELD.match(stripped)
        if match:
            fields.setdefault(match.group("name").strip(), []).append(match.group("value").strip())
    for name in ("Design doc", "Review bundle"):
        if len(fields.get(name, [])) > 1:
            raise ValidationError(f"Context field {name} must not be duplicated.")
    return {name: values for name, values in fields.items()}


def _parse_locator(values: list[str] | None, repository: Path, name: str) -> _Locator | None:
    if not values:
        return None
    value = values[0]
    # The sentinel is matched after unwrapping a backtick pair, because every other value in
    # REVIEW-REQUEST-TEMPLATE.md's Context block is backtick-quoted -- so `none` is what an
    # author writes, and matching the bare word only would resolve it as the path "<repo>/none"
    # and reject the request for a design document it correctly says does not exist.
    sentinel = re.sub(r"^`([^`]*)`", r"\1", value).strip()
    if name == "Design doc" and re.match(r"(?i)^none(?:\s*$|\s*\.\s*.*|\s+—\s*.*)$", sentinel):
        return None
    match = re.match(r"^`([^`]+)`(.*)$", value)
    if not match:
        raise ValidationError(f"{name} must start with one nonempty backtick-quoted path.")
    raw_path, annotation = match.group(1), match.group(2).strip()
    if name == "Review bundle":
        annotation = re.sub(r"(\blines\s*[:=]\s*)`([^`]*)`", r"\1\2", annotation)
    if "`" in annotation:
        raise ValidationError(f"{name} must start with one nonempty backtick-quoted path.")
    if not raw_path:
        raise ValidationError(f"{name} path must not be empty.")
    candidate = Path(raw_path)
    if not candidate.is_absolute():
        candidate = repository / candidate
        try:
            candidate.resolve().relative_to(repository.resolve())
        except ValueError as error:
            raise ValidationError(f"{name} relative path escapes Repository.") from error
    resolved = candidate.resolve()
    if not resolved.is_file():
        raise ValidationError(f"{name} is not a readable regular file: {resolved}")
    line_count = _line_count(annotation, name) if name == "Review bundle" else None
    return _Locator(resolved, raw_path, line_count)


def _line_count(annotation: str, name: str) -> int | None:
    if not annotation:
        return None
    matches = re.findall(r"lines\s*[:=]\s*([+-]?\d+)|([+-]?\d+)\s+lines\b", annotation)
    values = [int(first or second) for first, second in matches]
    if any(value <= 0 for value in values):
        raise ValidationError(f"{name} line count must be positive: {annotation}")
    if len(set(values)) > 1:
        raise ValidationError(f"{name} has conflicting line counts: {annotation}")
    if values:
        return values[0]
    if annotation.startswith(("·", "—")) or re.search(r"lines\s*[:=]|\d+\s+lines\b", annotation):
        raise ValidationError(f"{name} has a malformed line-count annotation: {annotation}")
    return None


def _scope_names_path(scope: str, repository: Path, design: Path) -> bool:
    if not scope or any(character.isspace() for character in scope):
        return False
    candidate = Path(scope)
    if not candidate.is_absolute():
        candidate = repository / candidate
    return candidate.resolve() == design.resolve()


def _looks_like_revision(scope: str) -> bool:
    return bool(
        scope and not any(character.isspace() for character in scope) and _REVISION.fullmatch(scope)
    )


def _validate_endpoint(repository: Path, endpoint: str) -> None:
    if not endpoint or endpoint.startswith("-") or ":" in endpoint or "*" in endpoint:
        raise ValidationError(f"Invalid Git revision endpoint: {endpoint!r}")
    _run_git(
        repository,
        ["rev-parse", "--verify", "--end-of-options", f"{endpoint}^{{commit}}"],
    )


def _revision_diff(repository: Path, scope: str, directory: Path) -> EvidenceEntry:
    range_match = re.match(r"^(.+?)(\.\.\.?)(.+)$", scope)
    if range_match:
        left, separator, right = range_match.groups()
        _validate_endpoint(repository, left)
        _validate_endpoint(repository, right)
        argv = ["diff", "--no-ext-diff", "--unified=80", "--end-of-options", scope, "--"]
        original = f"git diff {scope}"
    else:
        _validate_endpoint(repository, scope)
        listing = (
            _run_git(repository, ["rev-list", "--parents", "-n", "1", scope])
            .decode("utf-8")
            .split()
        )
        if len(listing) < 2:
            argv = [
                "diff-tree",
                "--root",
                "--no-commit-id",
                "--no-ext-diff",
                "--format=",
                "-p",
                "--end-of-options",
                scope,
                "--",
            ]
            original = f"root commit patch {scope}"
        else:
            parent = listing[1]
            argv = [
                "diff",
                "--no-ext-diff",
                "--unified=80",
                "--end-of-options",
                parent,
                scope,
                "--",
            ]
            original = f"first-parent commit patch {scope} ({len(listing) - 1} parents)"
    payload = _run_git(repository, argv)
    staged = directory / "review.diff"
    staged.write_bytes(payload)
    return EvidenceEntry("diff", original, staged)


def _revision_tree(repository: Path, scope: str, directory: Path) -> EvidenceEntry:
    range_match = re.match(r"^(.+?)(\.\.\.?)(.+)$", scope)
    target = range_match.group(3) if range_match else scope
    archive = _run_git(
        repository,
        ["archive", "--format=tar", "--end-of-options", target],
    )
    tree = directory / "revision-tree"
    tree.mkdir()
    with tarfile.open(fileobj=io.BytesIO(archive), mode="r:") as bundle:
        bundle.extractall(tree, filter="data")
    return EvidenceEntry("revision-tree", f"target tree {target}", tree)


def _working_tree(repository: Path, directory: Path) -> list[EvidenceEntry]:
    payload = _run_git(
        repository,
        [
            "diff",
            "--no-ext-diff",
            "--unified=80",
            "--end-of-options",
            "HEAD",
            "--",
            ".",
            ":(exclude)**/round-reviews/**",
        ],
    )
    staged = directory / "working-tree.diff"
    staged.write_bytes(payload)
    untracked = _run_git(
        repository,
        [
            "ls-files",
            "--others",
            "--exclude-standard",
            "--",
            ".",
            ":(exclude)**/round-reviews/**",
        ],
    )
    untracked_path = directory / "untracked-files.txt"
    untracked_path.write_bytes(untracked)
    snapshot = _working_tree_snapshot(repository, directory / "working-tree")
    return [
        EvidenceEntry("diff", "working tree vs HEAD", staged),
        EvidenceEntry("untracked-manifest", "git ls-files --others", untracked_path),
        snapshot,
    ]


def _working_tree_snapshot(repository: Path, destination: Path) -> EvidenceEntry:
    listing = _run_git(
        repository,
        [
            "ls-files",
            "--cached",
            "--others",
            "--exclude-standard",
            "-z",
            "--",
            ".",
            ":(exclude)**/round-reviews/**",
        ],
    )
    symlinks = {}
    skipped_submodules = {}
    for raw_path in listing.split(b"\0"):
        if not raw_path:
            continue
        relative = Path(os.fsdecode(raw_path))
        if _has_symlink_ancestor(repository, relative):
            continue
        source = repository / relative
        if not source.exists() and not source.is_symlink():
            continue
        resolved = source.resolve()
        try:
            resolved.relative_to(repository.resolve())
        except ValueError as error:
            raise ValidationError(
                f"Working-tree evidence escapes repository: {relative}"
            ) from error
        if (
            not source.is_symlink()
            and source.is_dir()
            and _is_submodule_gitlink(repository, relative)
        ):
            # A submodule's contents are a separate repository's evidence, not this
            # one's, so the gitlink is omitted rather than copied or recursed into.
            skipped_submodules[relative.as_posix()] = "git submodule (gitlink)"
            continue
        target = destination / relative
        target.parent.mkdir(parents=True, exist_ok=True)
        if source.is_symlink():
            link_target = os.readlink(source)
            if Path(link_target).is_absolute():
                link_target = str(destination / resolved.relative_to(repository.resolve()))
            target.symlink_to(link_target)
            symlinks[relative.as_posix()] = os.readlink(source)
        elif source.is_file():
            shutil.copyfile(source, target)
        else:
            raise ValidationError(f"Unsupported working-tree evidence type: {source}")
    (destination / ".agent-flow-symlinks.json").write_text(
        json.dumps({"symlinks": symlinks, "skipped_submodules": skipped_submodules}, indent=2)
        + "\n",
        encoding="utf-8",
    )
    return EvidenceEntry(
        "working-tree-snapshot", "tracked and untracked working-tree files", destination
    )


def _has_symlink_ancestor(repository: Path, relative: Path) -> bool:
    return any(
        parent != Path(".") and (repository / parent).is_symlink() for parent in relative.parents
    )


def _is_submodule_gitlink(repository: Path, relative: Path) -> bool:
    # `ls-files` only ever reports blobs, symlinks, or gitlinks (mode 160000) --
    # never a bare directory -- so a tracked path that is a directory on disk is
    # a submodule only if the index itself records it as a gitlink. Asking the
    # index directly (rather than inferring from is_dir() alone) also correctly
    # rejects a directory that merely occupies a tracked file's path on disk,
    # and an untracked nested repository that ls-files reports with a trailing
    # slash, which is a directory but never shows a gitlink mode.
    mode_line = _run_git(repository, ["ls-files", "-s", "-z", "--", relative.as_posix()])
    return mode_line.startswith(b"160000 ")


def _stage_file(locator: _Locator, directory: Path, kind: str) -> EvidenceEntry:
    staged = directory / ("review-bundle.txt" if kind == "bundle" else "design.md")
    try:
        shutil.copyfile(locator.path, staged)
    except OSError as error:
        raise ValidationError(f"Unable to stage {kind} evidence: {error}") from error
    return EvidenceEntry(kind, locator.original, staged, locator.line_count)


def _revision_semantics(scope: str) -> str:
    if "..." in scope:
        return "merge-base range plus any supplied bundle/design"
    if ".." in scope:
        return "two-endpoint range plus any supplied bundle/design"
    return "single commit patch plus any supplied bundle/design"


def _run_git(repository: Path, arguments: list[str]) -> bytes:
    try:
        result = subprocess.run(
            ["git", *arguments],
            cwd=repository,
            stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            check=False,
        )
    except OSError as error:
        raise ValidationError(f"git evidence command failed to start: {error}") from error
    if result.returncode != 0:
        detail = result.stderr.decode("utf-8", errors="replace").strip()[:500]
        raise ValidationError(f"Unable to prepare review evidence: {detail}")
    return result.stdout
