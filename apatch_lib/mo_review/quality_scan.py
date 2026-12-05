"""Read-only architecture and maintainability diagnostics for Python module owners."""

from __future__ import annotations

import argparse
import ast
import json
import re
import sys
from pathlib import Path

from .quality_baseline import QualityInputError, baseline_document, load_baseline
from .quality_models import Diagnostic, SourceUnit
from .quality_architecture import _architecture
from .quality_maintainability import _maintainability, MAX_FILE_LINES, MAX_BRANCH_SCORE


MAX_PYTHON_FILES = 1200
MAX_SOURCE_ENTRIES = 5000
MAX_FILE_BYTES = 1048576
MAX_SOURCE_BYTES = 33554432
MAX_DIAGNOSTICS = 450


def _source_units(root: Path, package: str) -> list[SourceUnit]:
    """Parse bounded, ordinary Python sources; do not execute or follow symlinks."""
    if not re.fullmatch(r"[a-zA-Z][a-zA-Z0-9_]*", package):
        raise QualityInputError("Package must be a single Python identifier")
    source_dir = root / package
    if source_dir.is_symlink() or not source_dir.is_dir():
        raise QualityInputError("Source package does not exist or is symlinked")
    paths = []
    for index, entry in enumerate(source_dir.rglob("*")):
        if index >= MAX_SOURCE_ENTRIES:
            raise QualityInputError("Too many source package entries")
        if entry.is_symlink():
            raise QualityInputError("Source package contains a symlink")
        if entry.suffix == ".py":
            paths.append(entry)
    paths.sort()
    if len(paths) > MAX_PYTHON_FILES:
        raise QualityInputError("Too many Python source files")
    result = []
    total = 0
    for path in paths:
        current = root
        for part in path.relative_to(root).parts:
            current = current / part
            if current.is_symlink():
                raise QualityInputError("Source path contains a symlink")
        if not path.is_file():
            raise QualityInputError("Source path must be a regular file")
        size = path.stat().st_size
        total += size
        if size > MAX_FILE_BYTES or total > MAX_SOURCE_BYTES:
            raise QualityInputError("Python source exceeds scan limits")
        raw = path.read_bytes()
        if len(raw) != size:
            raise QualityInputError("Python source changed during scan")
        try:
            text = raw.decode("utf-8")
            tree = ast.parse(text, filename=path.as_posix())
        except (UnicodeError, SyntaxError, RecursionError) as exc:
            raise QualityInputError(f"Cannot parse Python source: {path.relative_to(root)}") from exc
        relative = path.relative_to(root).as_posix()
        parts = path.relative_to(source_dir).with_suffix("").parts
        module_parts = (package, *parts[:-1], *(() if parts[-1] == "__init__" else (parts[-1],)))
        module = ".".join(module_parts)
        parent = module if path.name == "__init__.py" else module.rpartition(".")[0]
        owner = parts[0] if parts[0].startswith("mo_") and len(parts) > 1 else None
        result.append(SourceUnit(relative, owner, module, parent, tree, text.count("\n") + bool(text and not text.endswith("\n"))))
    if not result:
        raise QualityInputError("Source package contains no Python files")
    return result


def scan(root: Path, package: str = "apatch_lib") -> list[Diagnostic]:
    units = _source_units(root, package)
    findings = _architecture(units, package) + _maintainability(units)
    findings.sort(key=lambda item: (item.group, item.code, item.path, item.line, item.identity))
    if len(findings) > MAX_DIAGNOSTICS:
        raise QualityInputError("Too many diagnostic findings; scan would be incomplete")
    return findings


def report(findings: list[Diagnostic], excluded: set[str]) -> dict:
    tools = []
    for group in ("architecture", "maintainability"):
        selected = [item for item in findings if item.group == group]
        new = [item for item in selected if item.signature not in excluded]
        sarif = {"version": "2.1.0", "runs": [{
            "invocations": [{"executionSuccessful": True}],
            "results": [item.sarif() for item in new],
            "properties": {"analyzer": "apatch-ast-v1", "candidates": len(selected),
                           "baseline_matched": len(selected) - len(new),
                           "file_line_limit": MAX_FILE_LINES,
                           "branch_score_limit": MAX_BRANCH_SCORE},
        }]}
        tools.append({"id": group, "format": "sarif-2.1.0",
                      "status": "FINDINGS" if new else "SUCCEEDED", "report": sarif})
    return {"schema_version": 1, "tools": tools}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=Path.cwd())
    parser.add_argument("--package", default="apatch_lib")
    parser.add_argument("--baseline", help="Existing relative JSON baseline; never created implicitly")
    parser.add_argument("--emit-baseline", action="store_true",
                        help="Print proposed fingerprints for separate manual review (not a REV provider)")
    arguments = parser.parse_args(argv)
    try:
        root = arguments.root.resolve(strict=True)
        if not root.is_dir():
            raise QualityInputError("Root must be a directory")
        findings = scan(root, arguments.package)
        if arguments.emit_baseline:
            if arguments.baseline:
                raise QualityInputError("Cannot combine --baseline and --emit-baseline")
            payload = baseline_document({item.signature for item in findings})
        else:
            excluded = load_baseline(root, arguments.baseline) if arguments.baseline else set()
            payload = report(findings, excluded)
    except (OSError, QualityInputError) as exc:
        print(f"QUALITY_SCAN_INCOMPLETE: {exc}", file=sys.stderr)
        return 2
    print(json.dumps(payload, sort_keys=True, separators=(",", ":")))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
