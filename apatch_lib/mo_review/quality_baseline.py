"""Validate advisory architecture-review baselines without changing source files."""

import hashlib
import json
import re
from pathlib import Path


BASELINE_VERSION = 1
MAX_BASELINE_BYTES = 131072
MAX_BASELINE_IDS = 5000
_DIGEST = re.compile(r"[a-f0-9]{64}\Z")


class QualityInputError(ValueError):
    """Reject incomplete or untrusted local analysis inputs."""


def fingerprint(rule: str, path: str, identity: str) -> str:
    """Keep identities stable when unrelated lines move."""
    payload = json.dumps([BASELINE_VERSION, rule, path, identity], separators=(",", ":"))
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def baseline_document(ids: set[str]) -> dict:
    return {"schema_version": BASELINE_VERSION, "fingerprints": sorted(ids)}


def load_baseline(root: Path, name: str) -> set[str]:
    """Allow only a bounded regular JSON file inside the source checkout."""
    relative = Path(name)
    if (relative.is_absolute() or not relative.parts
            or any(part in {".", ".."} for part in name.replace("\\", "/").split("/"))
            or "\\" in name):
        raise QualityInputError("Baseline must be a repository-relative path")
    current = root
    for part in relative.parts:
        current = current / part
        if current.is_symlink():
            raise QualityInputError("Baseline must not use symlinks")
    if not current.is_file() or current.stat().st_size > MAX_BASELINE_BYTES:
        raise QualityInputError("Baseline is missing, nonregular or too large")
    try:
        raw = current.read_bytes()
        if len(raw) > MAX_BASELINE_BYTES:
            raise QualityInputError("Baseline exceeds size limit")
        data = json.loads(raw.decode("utf-8"), object_pairs_hook=_unique_keys)
    except (UnicodeError, ValueError) as exc:
        raise QualityInputError("Baseline is not valid UTF-8 JSON") from exc
    if (type(data) is not dict or set(data) != {"schema_version", "fingerprints"}
            or type(data["schema_version"]) is not int
            or data["schema_version"] != BASELINE_VERSION
            or type(data["fingerprints"]) is not list
            or len(data["fingerprints"]) > MAX_BASELINE_IDS
            or any(type(item) is not str or not _DIGEST.fullmatch(item)
                   for item in data["fingerprints"])
            or data["fingerprints"] != sorted(set(data["fingerprints"]))):
        raise QualityInputError("Baseline schema or fingerprint list is invalid")
    return set(data["fingerprints"])


def _unique_keys(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise QualityInputError("Duplicate baseline JSON member")
        result[key] = value
    return result
