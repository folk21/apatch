"""Static module owner dependencies, forbidden edges and import cycles."""

import ast

from .quality_models import Diagnostic, SourceUnit


FORBIDDEN_DEPENDENCIES = {
    "mo_storage": frozenset({"mo_workflows", "mo_presentation"}),
    "mo_git": frozenset({"mo_workflows", "mo_presentation"}),
}


def _import_targets(node: ast.AST, unit: SourceUnit, package: str):
    if isinstance(node, ast.Import):
        yield from (alias.name for alias in node.names)
    elif isinstance(node, ast.ImportFrom):
        if node.level:
            parts = unit.package.split(".")
            if node.level > len(parts):
                return
            prefix = parts[:len(parts) - node.level + 1]
            module = ".".join((*prefix, *((node.module or "").split(".") if node.module else ())))
        else:
            module = node.module or ""
        yield module
        if module == package:
            for alias in node.names:
                yield module + "." + alias.name


def _owner_from_import(name: str, package: str) -> str | None:
    parts = name.split(".")
    if len(parts) >= 2 and parts[0] == package and parts[1].startswith("mo_"):
        return parts[1]
    return None


def _architecture(units: list[SourceUnit], package: str) -> list[Diagnostic]:
    examples: dict[tuple[str, str], tuple[str, int]] = {}
    for unit in units:
        if unit.owner is None:
            continue
        for node in ast.walk(unit.tree):
            if not isinstance(node, (ast.Import, ast.ImportFrom)):
                continue
            for name in _import_targets(node, unit, package):
                target = _owner_from_import(name, package)
                if target and target != unit.owner:
                    key = (unit.owner, target)
                    examples.setdefault(key, (unit.path, node.lineno))
    findings = []
    for (source, target), (path, line) in sorted(examples.items()):
        if target in FORBIDDEN_DEPENDENCIES.get(source, ()):
            findings.append(Diagnostic("architecture", "ARCH001", path, line,
                f"Forbidden owner dependency: {source} -> {target}", f"{source}->{target}"))

    graph: dict[str, set[str]] = {}
    for source, target in examples:
        graph.setdefault(source, set()).add(target)
        graph.setdefault(target, set())
    indices: dict[str, int] = {}
    lows: dict[str, int] = {}
    stack: list[str] = []
    active: set[str] = set()
    components: list[tuple[str, ...]] = []

    def visit(owner: str) -> None:
        indices[owner] = lows[owner] = len(indices)
        stack.append(owner)
        active.add(owner)
        for target in sorted(graph[owner]):
            if target not in indices:
                visit(target)
                lows[owner] = min(lows[owner], lows[target])
            elif target in active:
                lows[owner] = min(lows[owner], indices[target])
        if lows[owner] == indices[owner]:
            members = []
            while True:
                member = stack.pop()
                active.remove(member)
                members.append(member)
                if member == owner:
                    break
            if len(members) > 1:
                components.append(tuple(sorted(members)))

    for owner in sorted(graph):
        if owner not in indices:
            visit(owner)
    for members in sorted(components):
        internal = sorted(edge for edge in examples if edge[0] in members and edge[1] in members)
        for source, target in internal:
            path, line = examples[(source, target)]
            findings.append(Diagnostic("architecture", "ARCH002", path, line,
                f"Import dependency participates in a cycle: {source} -> {target} "
                f"({len(members)} mutually reachable owners)", f"{source}->{target}"))
    return findings


