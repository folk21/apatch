"""Values shared by local architecture and maintainability analyses."""

import ast
from dataclasses import dataclass

from .quality_baseline import fingerprint


@dataclass(frozen=True)
class Diagnostic:
    group: str
    code: str
    path: str
    line: int
    message: str
    identity: str

    @property
    def signature(self) -> str:
        return fingerprint(self.code, self.path, self.identity)

    def sarif(self) -> dict:
        return {
            "ruleId": self.code,
            "level": "warning" if self.code.startswith("ARCH") else "note",
            "message": {"text": self.message},
            "locations": [{"physicalLocation": {
                "artifactLocation": {"uri": self.path},
                "region": {"startLine": self.line},
            }}],
        }


@dataclass(frozen=True)
class SourceUnit:
    path: str
    owner: str | None
    module: str
    package: str
    tree: ast.Module
    lines: int


