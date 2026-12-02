"""Repository-contained output override handling."""

from pathlib import Path

from .exceptions import ValidationError


def resolve_output_override(repository: Path, value: str) -> Path:
    candidate = (repository / value).resolve()
    try:
        candidate.relative_to(repository.resolve())
    except ValueError as error:
        raise ValidationError(f"Output override must resolve under repository: {value}") from error
    return candidate
