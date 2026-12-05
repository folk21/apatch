"""Advisory Python complexity, file-size, duplicate-body and literal checks."""

import ast
import hashlib

from .quality_baseline import QualityInputError
from .quality_models import Diagnostic, SourceUnit


MAX_FUNCTION_NODES = 8000
MAX_FILE_LINES = 500
MAX_BRANCH_SCORE = 15


def _branch_score(node: ast.AST) -> int:
    """Approximate branching score, not a Radon/McCabe complexity value."""
    score = 1
    stack = list(ast.iter_child_nodes(node))
    visited = 0
    while stack:
        child = stack.pop()
        visited += 1
        if visited > MAX_FUNCTION_NODES:
            raise QualityInputError("Function AST exceeds analysis limits")
        if isinstance(child, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef, ast.Lambda)):
            continue
        if isinstance(child, (ast.If, ast.For, ast.AsyncFor, ast.While, ast.IfExp,
                              ast.ExceptHandler, ast.With, ast.AsyncWith, ast.Match)):
            score += 1
        elif isinstance(child, ast.BoolOp):
            score += len(child.values) - 1
        elif isinstance(child, ast.comprehension):
            score += len(child.ifs)
        stack.extend(ast.iter_child_nodes(child))
    return score


def _functions(tree: ast.AST):
    """Use the first named definition per nested scope, without counting nested bodies."""
    for node in ast.walk(tree):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            yield node


def _maintainability(units: list[SourceUnit]) -> list[Diagnostic]:
    findings = []
    clones: dict[str, list[tuple[str, str, int]]] = {}
    for unit in units:
        if unit.lines > MAX_FILE_LINES:
            findings.append(Diagnostic("maintainability", "MAINT001", unit.path, 1,
                f"Large Python module: {unit.lines} lines (threshold {MAX_FILE_LINES})", f"file-size:{unit.lines}"))
        for comparison in (node for node in ast.walk(unit.tree) if isinstance(node, ast.Compare)):
            literals = [item.value for item in comparison.comparators
                        if isinstance(item, ast.Constant)
                        and type(item.value) in {int, float}
                        and item.value not in {-1, 0, 1, 2}]
            if literals:
                digest = hashlib.sha256(ast.dump(comparison, include_attributes=False).encode()).hexdigest()
                findings.append(Diagnostic("maintainability", "MAINT005", unit.path,
                    comparison.lineno, "Unexplained numeric comparison; consider a named constant",
                    f"numeric:{digest}"))
        for node in _functions(unit.tree):
            length = getattr(node, "end_lineno", node.lineno) - node.lineno + 1
            score = _branch_score(node)
            if score > MAX_BRANCH_SCORE:
                findings.append(Diagnostic("maintainability", "MAINT002", unit.path, node.lineno,
                    f"Complex function {node.name}: approximate branching score {score} "
                    f"(threshold {MAX_BRANCH_SCORE})", f"{node.name}:{score}"))
            if length > 100:
                findings.append(Diagnostic("maintainability", "MAINT003", unit.path, node.lineno,
                    f"Long function {node.name}: {length} lines (threshold 100)", f"{node.name}:{length}"))
            if len(node.body) >= 10:
                dump = ast.dump(ast.Module(body=node.body, type_ignores=[]), include_attributes=False)
                digest = hashlib.sha256(dump.encode()).hexdigest()
                clones.setdefault(digest, []).append((unit.path, node.name, node.lineno))
    for digest, matches in sorted(clones.items()):
        if len(matches) < 2:
            continue
        unique = sorted(set((path, name) for path, name, _ in matches))
        if len(unique) < 2:
            continue
        for path, name, line in matches[1:]:
            findings.append(Diagnostic("maintainability", "MAINT004", path, line,
                f"Exact function-body duplicate: {name} (also in {matches[0][0]})",
                f"duplicate:{digest}:{name}"))
    return findings


