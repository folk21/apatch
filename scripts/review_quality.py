#!/usr/bin/env python3
"""Run local advisory architecture checks as a structured REV provider."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from apatch_lib.mo_review.quality_scan import main


if __name__ == "__main__":
    raise SystemExit(main())
