"""Append-only JSONL audit log. Never records message bodies or file contents."""
from __future__ import annotations

import json
import os
import time
from pathlib import Path

_DROP = ("body", "content", "data", "approval_key")


class Audit:
    def __init__(self, path: Path) -> None:
        self.path = Path(path)

    def seen(self, **fields: object) -> bool:
        """True when the most recent record with the same `op` has the given field values
        (so a repeated warning is written once, and again after the facts change)."""
        try:
            with open(str(self.path), "rb") as fh:
                fh.seek(0, os.SEEK_END)
                size = fh.tell()
                fh.seek(max(0, size - 65536))
                tail = fh.read().decode("utf-8", "replace").splitlines()
        except OSError:
            return False
        for line in reversed(tail):
            try:
                rec = json.loads(line)
            except ValueError:
                continue
            if isinstance(rec, dict) and rec.get("op") == fields.get("op"):
                return all(rec.get(k) == v for k, v in fields.items())
        return False

    def record(self, **fields: object) -> None:
        rec = {k: v for k, v in fields.items() if k not in _DROP}
        rec.setdefault("ts", time.strftime("%Y-%m-%dT%H:%M:%S%z"))
        try:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            new = not self.path.exists()
            with open(str(self.path), "a", encoding="utf-8") as fh:
                fh.write(json.dumps(rec, ensure_ascii=False) + "\n")
            if new:
                try:
                    os.chmod(str(self.path), 0o600)
                except OSError:
                    pass
        except OSError:
            pass  # auditing must not break serving
