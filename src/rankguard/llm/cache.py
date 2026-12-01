"""Disk cache for LLM responses: one JSON file per key in `.rankguard-cache/`.

Key = sha256(model + prompt_version + inputs). Bumping a prompt's
PROMPT_VERSION changes every key, which invalidates old entries.
"""

from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path
from typing import Any


def cache_key(model: str, prompt_version: str, *inputs: str) -> str:
    h = hashlib.sha256()
    for part in (model, prompt_version, *inputs):
        h.update(part.encode("utf-8"))
        h.update(b"\x00")
    return h.hexdigest()


class DiskCache:
    def __init__(self, directory: str | Path):
        self.directory = Path(directory)

    def _path(self, key: str) -> Path:
        return self.directory / key[:2] / f"{key}.json"

    def get(self, key: str) -> Any | None:
        p = self._path(key)
        if not p.exists():
            return None
        try:
            return json.loads(p.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return None

    def set(self, key: str, value: Any) -> None:
        p = self._path(key)
        p.parent.mkdir(parents=True, exist_ok=True)
        tmp = p.with_suffix(".tmp")
        tmp.write_text(json.dumps(value), encoding="utf-8")
        os.replace(tmp, p)
