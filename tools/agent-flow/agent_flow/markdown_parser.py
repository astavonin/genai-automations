"""Markdown contract parsing for codex-flow request files."""

from __future__ import annotations

import re
from pathlib import Path

from .contracts import ImplementationRequest, ReviewRequest, RoundRequest
from .exceptions import ValidationError

FIELD_PATTERN = re.compile(r"^\*\*(?P<name>[^*]+):\*\*\s*(?P<value>.*)$")
HEADING_PATTERN = re.compile(r"^(?P<level>#+)\s+(?P<title>.+?)\s*$")

_ODV_FIELD_NAME = "On-Device Verification"
_LEDGER_FIELD_NAME = "Observed-Failure Ledger"
_ODV_TERMINATOR = "Context Files"


def parse_implementation_request(request_path: Path) -> ImplementationRequest:
    """Parse and validate an implementation request document."""
    text = _read_text(request_path)
    lines = text.splitlines()

    title = _find_first_heading(lines)
    if not title.startswith("Design"):
        raise ValidationError("Implementation request must start with a Design heading.")

    section = _extract_section(lines, "Implementation Context")
    repository = _require_absolute_path(_extract_field(section, "Repository"), "Repository")

    functional_requirements = _extract_bullets_after_field(section, "Functional Requirements")
    non_functional_requirements = _extract_bullets_after_field(
        section, "Non-Functional Requirements"
    )
    constraints = _extract_bullets_after_field(section, "Constraints")
    verification = _extract_code_block_after_field(section, "Verification")
    on_device_verification = _extract_on_device_verification(section)
    observed_failure_ledger = _extract_field_block(section, _LEDGER_FIELD_NAME)
    context_files = _extract_bullets_after_field(section, "Context Files")

    if not functional_requirements and not non_functional_requirements:
        raise ValidationError(
            "Implementation request must include at least one Functional or Non-Functional requirement."
        )
    if not verification.strip():
        raise ValidationError("Implementation request must include a non-empty Verification block.")

    return ImplementationRequest(
        request_path=request_path.resolve(),
        repository=repository,
        functional_requirements=functional_requirements,
        non_functional_requirements=non_functional_requirements,
        constraints=constraints,
        verification=verification.strip(),
        on_device_verification=on_device_verification,
        observed_failure_ledger=observed_failure_ledger,
        context_files=context_files,
        raw_markdown=text,
    )


# Lines that are template scaffolding rather than ledger content: fence delimiters, horizontal
# rules, HTML comments, and the ledger's own H1. Stripped before the section is judged non-empty.
# The fence alternatives accept a trailing info string because REVIEW-REQUEST-TEMPLATE.md opens
# its ledger fence as `~~~markdown`: anchored to a bare delimiter, that line survived into the
# body and pushed the absent-ledger sentence off the start, rejecting every request that
# followed the template and had no ledger to paste.
_LEDGER_SCAFFOLDING = re.compile(r"^(~~~\S*|```\S*|-{3,}|<!--.*|#\s+Observed Failures\b.*)$")
# The one sentence that may stand in for a ledger, with the documented suffixes.
_LEDGER_ABSENT = re.compile(r"^No ledger exists for this work\.?( — .+)?$", re.IGNORECASE)


def parse_review_request(request_path: Path) -> ReviewRequest:
    """Parse and validate a review request document."""
    text = _read_text(request_path)
    lines = text.splitlines()

    title = _find_first_heading(lines)
    if not title.startswith("Review Request"):
        raise ValidationError("Review request must start with a Review Request heading.")

    repository = _require_absolute_path(_extract_global_field(lines, "Repository"), "Repository")
    review_scope = _extract_global_field(lines, "Review Scope")
    if not review_scope:
        raise ValidationError("Review Scope must not be empty.")

    output_file = _extract_global_field(lines, "Output File")
    if not output_file:
        raise ValidationError("Output File is required for review requests.")

    branch = _optional_global_field(lines, "Branch")
    date = _optional_global_field(lines, "Date")
    requirements = _extract_bullets_in_section(lines, "Requirements")
    constraints = _extract_bullets_in_section(lines, "Constraints")
    evidence = _extract_code_block_in_section(lines, "Evidence")
    review_focus = _extract_bullets_in_section(lines, "Review Focus")

    # `_extract_section` raises `Missing required section` when the heading is absent, so
    # reaching here means the section exists and the bullets do not. Naming the shape is what
    # distinguishes the two: the earlier wording read as "you omitted the section" and cost a
    # two-provider review round to a request whose requirements were prose under bold labels.
    if not requirements:
        raise ValidationError(
            "Review request's Requirements section carries no '- ' bullet; the parser reads "
            "bullet lines only, so prose or a bold label is not a requirement."
        )
    if not constraints:
        raise ValidationError(
            "Review request's Constraints section carries no '- ' bullet; the parser reads "
            "bullet lines only, so prose or a bold label is not a constraint."
        )
    if not evidence.strip():
        raise ValidationError("Review request must include a non-empty Evidence block.")
    if not review_focus:
        raise ValidationError(
            "Review request's Review Focus section carries no '- ' bullet; the parser reads "
            "bullet lines only, so prose or a bold label is not a focus item."
        )

    # Codex sees only this document, so an omitted ledger is indistinguishable from a fix with
    # no observed failure. Left unvalidated, that silently turns a user-approved waiver into a
    # High finding no coder can clear. Require an explicit statement either way.
    #
    # Catch the missing-section error so absent and present-but-empty both produce the
    # actionable message; _extract_section's generic "Missing required section" tells the
    # author nothing about what to write.
    ledger_lines = _extract_ledger_section(lines)
    # Positive-form check. A negative one ("not empty, not the placeholder") let the template's
    # own scaffolding through — a lone `---` separator, the explanatory prose around the fence,
    # an HTML comment, or an unresolved `<issue-folder>` path all read as content while saying
    # nothing. Require the section to be one of the two things it is allowed to be.
    ledger_body = "\n".join(
        line
        for line in ledger_lines
        if line.strip() and not _LEDGER_SCAFFOLDING.match(line.strip())
    )
    states_no_ledger = _LEDGER_ABSENT.match(ledger_body.strip())
    carries_entries = "**Status:**" in ledger_body or ledger_body.lstrip().startswith("## ")
    if not (states_no_ledger or carries_entries):
        raise ValidationError(
            "Review request must include a filled-in Observed-Failure Ledger section — "
            "paste the ledger inside the ~~~markdown fence (it must carry its entries, each "
            "with a **Status:** line), or state 'No ledger exists for this work.' (append "
            "' — external MR.' for an MR we do not own, or ' — article review.' for an "
            "article review)."
        )

    request = ReviewRequest(
        request_path=request_path.resolve(),
        repository=repository,
        branch=branch,
        review_scope=review_scope,
        output_file=output_file,
        date=date,
        requirements=requirements,
        constraints=constraints,
        evidence=evidence.strip(),
        review_focus=review_focus,
        raw_markdown=text,
    )
    try:
        _ = request.output_path
    except ValueError as err:
        raise ValidationError(str(err)) from err
    return request


def parse_round_request(request_path: Path) -> RoundRequest:
    review = parse_review_request(request_path)
    raw_issue = _optional_global_field(review.raw_markdown.splitlines(), "Issue Folder")
    if not raw_issue:
        raise ValidationError("Issue Folder is required for a neutral three-provider review.")
    relative_issue = Path(raw_issue)
    if relative_issue.is_absolute():
        raise ValidationError("Issue Folder must be repository-relative.")
    issue_folder = (review.repository / relative_issue).resolve()
    try:
        issue_folder.relative_to(review.repository.resolve())
    except ValueError as error:
        raise ValidationError("Issue Folder must resolve under Repository.") from error
    if not issue_folder.is_dir():
        raise ValidationError(f"Issue Folder is not a readable directory: {issue_folder}")
    return RoundRequest(review=review, issue_folder=issue_folder)


def _extract_ledger_section(lines: list[str]) -> list[str]:
    """Collect the Observed-Failure Ledger body, fence-aware.

    The generic section extractor stops at the next level-2 heading. The ledger is the one
    section whose payload legitimately *contains* level-2 headings — its entries are
    `## <date> <symptom>` — so a pasted ledger would be truncated at its first entry and read
    as empty. Track fences and only treat an unfenced `## ` as the section terminator. Returns
    an empty list when the section is absent, so the caller can raise one actionable error for
    both the absent and the unfilled case.
    """
    found = False
    fenced = False
    collected: list[str] = []
    for line in lines:
        stripped = line.strip()
        if stripped.startswith("~~~") or stripped.startswith("```"):
            if found:
                fenced = not fenced
                collected.append(line)
                continue
        match = HEADING_PATTERN.match(line)
        if match and len(match.group("level")) == 2 and not fenced:
            if found:
                break
            if _normalize_heading(match.group("title")) == "Observed-Failure Ledger":
                found = True
                continue
        if found:
            collected.append(line)
    return collected


def _read_text(path: Path) -> str:
    try:
        if not path.exists():
            # For a relative path the missing piece is always the working directory: codex-flow may
            # be running somewhere the caller did not choose, and the path can look entirely correct
            # relative to the repo root. Absolute paths need no such context, so do not add noise.
            if path.is_absolute():
                raise ValidationError(f"Request file not found: {path}")
            raise ValidationError(f"Request file not found: {path} (resolved against {Path.cwd()})")
        return path.read_text(encoding="utf-8")
    except (OSError, UnicodeError) as error:
        raise ValidationError(
            f"Request file is not a readable UTF-8 document: {path} ({error})"
        ) from error


def request_title(request_path: Path) -> str:
    """Return a request's H1 text, for callers dispatching on request type."""
    return _find_first_heading(_read_text(request_path).splitlines())


def _find_first_heading(lines: list[str]) -> str:
    for line in lines:
        match = HEADING_PATTERN.match(line)
        if match and len(match.group("level")) == 1:
            return match.group("title").strip()
    raise ValidationError("Request must contain a top-level heading.")


def _extract_section(lines: list[str], heading: str) -> list[str]:
    """Collect a level-2 section's body, ignoring headings inside fenced blocks.

    Fence awareness matters because a section may legitimately contain pasted Markdown whose
    own `## ` lines are content, not structure — an observed-failure ledger is the case that
    forced this. In Markdown a `## ` inside a fence was never a heading, so honouring fences
    is the correct reading rather than a special case.
    """
    found = False
    fenced = False
    collected: list[str] = []
    for line in lines:
        stripped = line.strip()
        if stripped.startswith("~~~") or stripped.startswith("```"):
            fenced = not fenced
            if found:
                collected.append(line)
                continue
        match = HEADING_PATTERN.match(line)
        if match and len(match.group("level")) == 2 and not fenced:
            title = _normalize_heading(match.group("title"))
            if found:
                break
            if title == heading:
                found = True
                continue
        if found:
            collected.append(line)
    if not found:
        raise ValidationError(f"Missing required section: {heading}")
    return collected


def _extract_field(lines: list[str], name: str) -> str:
    for line in lines:
        match = FIELD_PATTERN.match(line.strip())
        if match and match.group("name").strip() == name:
            return match.group("value").strip()
    raise ValidationError(f"Missing required field: {name}")


def _optional_global_field(lines: list[str], name: str) -> str | None:
    try:
        return _extract_global_field(lines, name)
    except ValidationError:
        return None


def _extract_global_field(lines: list[str], name: str) -> str:
    value = _extract_field(lines, name)
    if not value:
        raise ValidationError(f"Field must not be empty: {name}")
    return value.strip("`")


def _extract_bullets_after_field(lines: list[str], name: str) -> list[str]:
    # An implementation request is delimited BY its labels -- `**Functional Requirements:**`
    # and `**Non-Functional Requirements:**` are sibling fields, so the next label ends this
    # list. A review request's labels group bullets INSIDE one section instead; hence the flag.
    start = _line_index_for_field(lines, name)
    return _collect_bullets(lines, start + 1, labels_delimit=True)


def _extract_bullets_in_section(lines: list[str], heading: str) -> list[str]:
    section = _extract_section(lines, heading)
    return _collect_bullets(section, 0, labels_delimit=False)


def _extract_code_block_after_field(lines: list[str], name: str) -> str:
    start = _line_index_for_field(lines, name)
    return _collect_code_block(lines, start + 1)


def _extract_code_block_in_section(lines: list[str], heading: str) -> str:
    section = _extract_section(lines, heading)
    return _collect_code_block(section, 0)


def _line_index_for_field(lines: list[str], name: str) -> int:
    for index, line in enumerate(lines):
        match = FIELD_PATTERN.match(line.strip())
        if match and match.group("name").strip() == name:
            return index
    raise ValidationError(f"Missing required field: {name}")


def _collect_bullets(lines: list[str], start: int, *, labels_delimit: bool) -> list[str]:
    """Every `- ` item in the region. `labels_delimit` decides what a bare label means.

    A review request's bullet section is routinely written in groups -- a
    `**Functional Requirements:**` label, its bullets, a blank line, a
    `**Non-Functional Requirements:**` label, more bullets. That is the shape
    `DESIGN-TEMPLATE.md` section 3 uses and `review-setup/SKILL.md` requires be
    transcribed verbatim, so with `labels_delimit=False` this reads the whole
    section rather than rejecting it or stopping at the first group.

    Two earlier stopping rules made that shape fail, in opposite and equally bad
    ways. Breaking on any FIELD_PATTERN line rejected the request outright,
    because a label is a field match with no value. Breaking on a blank line was
    worse: it accepted the request and silently kept only the first group, so a
    review ran against a requirement list missing a third of its entries and
    nothing said so.

    `labels_delimit=True` is the implementation-request caller, where those same
    labels are sibling *fields* and the next one genuinely ends this list.

    Either way a label is distinguished from a real field by its empty value -- a
    field with no value is not a field, which is why `_require_field` rejects one.
    The region always ends at a heading, at a field carrying a value, and at any
    other content line once items exist, so trailing prose and tables stay out.
    """
    items: list[str] = []
    for raw_line in lines[start:]:
        line = raw_line.strip()
        if not line:
            if items and labels_delimit:
                break
            continue
        if HEADING_PATTERN.match(line):
            break
        field = FIELD_PATTERN.match(line)
        if field:
            if labels_delimit or field.group("value").strip():
                break
            continue
        if line.startswith("- "):
            items.append(line[2:].strip().strip("`"))
            continue
        if items:
            break
    return items


def _collect_code_block(lines: list[str], start: int) -> str:
    in_block = False
    block_lines: list[str] = []
    for raw_line in lines[start:]:
        line = raw_line.rstrip("\n")
        stripped = line.strip()
        if not in_block:
            if stripped.startswith("```"):
                in_block = True
            elif stripped:
                if HEADING_PATTERN.match(stripped) or FIELD_PATTERN.match(stripped):
                    break
            continue
        if stripped.startswith("```"):
            return "\n".join(block_lines).strip()
        block_lines.append(line)
    raise ValidationError("Expected fenced code block.")


def _require_absolute_path(value: str, field_name: str) -> Path:
    cleaned = value.strip("`")
    path = Path(cleaned)
    if not path.is_absolute():
        raise ValidationError(f"{field_name} must be an absolute path.")
    return path.resolve()


def _normalize_heading(title: str) -> str:
    normalized = title.strip()
    return re.sub(r"^\d+(?:\.\d+)*\.\s+", "", normalized)


def _extract_field_block(lines: list[str], name: str) -> str | None:
    """Collect a bold field and its continuation lines, up to the next bold field.

    Used for the optional Observed-Failure Ledger field in a design doc's Implementation
    Context. Returns None when absent or empty, so an implementation request written before
    the field existed still parses — the same optional-field discipline as On-Device
    Verification.
    """
    collected: list[str] = []
    found = False
    fenced = False
    for line in lines:
        stripped = line.strip()
        if stripped.startswith("~~~") or stripped.startswith("```"):
            fenced = not fenced
            if found:
                collected.append(line)
            continue
        match = FIELD_PATTERN.match(line)
        if match and not fenced:
            if found:
                break
            if match.group("name").strip() == name:
                found = True
                value = match.group("value").strip()
                if value:
                    collected.append(value)
                continue
        if found:
            collected.append(line)
    if not found:
        return None
    body = "\n".join(collected).strip()
    return body or None


def _extract_on_device_verification(lines: list[str]) -> str | None:
    """Extract the On-Device Verification field and its continuation lines.

    Collects from the matched field line up to (but not including) the
    ``**Context Files:**`` field or the end of the section lines.  Returns
    ``None`` if the field is absent OR if the field is present but has no
    content after stripping whitespace.

    Terminator:
        ``**Context Files:**`` is the required terminator — any content
        between ``**On-Device Verification:**`` and ``**Context Files:**``
        is absorbed into the payload.

    Sub-field absorption:
        Bold-field lines within the ODV block (such as ``**Entry point:**``
        and ``**CI integration:**``) are intentionally absorbed as sub-fields
        per DESIGN-TEMPLATE.md §3.  They are not treated as section
        terminators; only ``**Context Files:**`` stops collection.

    Missing terminator:
        If ``**Context Files:**`` is absent or reordered, the extractor
        absorbs all remaining section lines.  The subsequent
        ``_extract_bullets_after_field(section, "Context Files")`` call then
        raises ``ValidationError`` because the terminator field is missing.
    """
    start: int | None = None
    for index, line in enumerate(lines):
        match = FIELD_PATTERN.match(line.strip())
        if match and match.group("name").strip() == _ODV_FIELD_NAME:
            start = index
            break

    if start is None:
        return None

    # Capture the inline value on the header line (e.g. a one-line skip note),
    # then gather any continuation lines up to **Context Files:**.
    header_match = FIELD_PATTERN.match(lines[start].strip())
    inline_value = header_match.group("value").strip() if header_match else ""

    continuation: list[str] = []
    for line in lines[start + 1 :]:
        match = FIELD_PATTERN.match(line.strip())
        if match and match.group("name").strip() == _ODV_TERMINATOR:
            break
        continuation.append(line)

    full_text = "\n".join([inline_value, *continuation]).strip()
    return full_text or None
