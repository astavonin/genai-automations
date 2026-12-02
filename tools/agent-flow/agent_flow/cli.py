"""Generic multi-backend CLI."""

from __future__ import annotations

import argparse
import sys


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="agent-flow",
        description="Run implementation and review workflows through an external agent backend.",
    )
    parser.add_argument("backend", choices=("codex", "kimi", "claude"))
    arguments = list(sys.argv[1:] if argv is None else argv)
    if not arguments:
        parser.print_help()
        return 0
    if arguments[0] in ("-h", "--help"):
        parser.print_help()
        return 0
    backend = arguments.pop(0)
    parser.parse_args([backend])
    if backend == "codex":
        from .backends.codex.cli import main as backend_main
    elif backend == "kimi":
        from .backends.kimi.cli import main as backend_main
    else:
        from .backends.claude.cli import main as backend_main
    return backend_main(arguments)


if __name__ == "__main__":
    raise SystemExit(main())
