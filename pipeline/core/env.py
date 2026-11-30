"""Tiny .env reader: environment first, then repo-root .env (KEY=value lines)."""

from __future__ import annotations

import os
from pathlib import Path

from .paths import ROOT


def get(name: str, env_file: Path | None = None) -> str | None:
    if os.environ.get(name):
        return os.environ[name]
    path = env_file or ROOT / ".env"
    try:
        lines = path.read_text(encoding="utf-8").splitlines()
    except OSError:
        return None
    for line in lines:
        k, sep, v = line.strip().partition("=")
        if sep and k.strip() == name:
            return v.strip().strip("\"'")
    return None
