"""Small in-memory draft store; it contains no account credentials or send path."""
from __future__ import annotations

from datetime import datetime, timezone
import hashlib
import json
import re
import threading
import time
import uuid


def text_argument(value, label: str, maximum: int, *, multiline=False) -> str:
    if not isinstance(value, str) or not value.strip() or len(value) > maximum:
        raise ValueError(f"{label} must contain 1–{maximum} characters.")
    if any((ord(c) < 32 and not (multiline and c in "\n\t"))
           or 127 <= ord(c) <= 159 or 0xD800 <= ord(c) <= 0xDFFF
           or ord(c) in {0x202A, 0x202B, 0x202C, 0x202D, 0x202E, 0x2066, 0x2067, 0x2068, 0x2069}
           for c in value):
        raise ValueError(f"{label} contains unsupported control or direction-changing characters.")
    return value


class DraftStore:
    """Return fresh copies of immutable JSON snapshots, bounded by count and age."""
    def __init__(self, kind: str, *, ttl=900, maximum=20):
        self.kind = kind
        self.ttl = ttl
        self.maximum = maximum
        self._items = {}
        self._lock = threading.RLock()

    def _purge(self):
        cutoff = time.monotonic() - self.ttl
        self._items = {key: item for key, item in self._items.items() if item[0] > cutoff}

    def create(self, values: dict) -> dict:
        with self._lock:
            self._purge()
            if len(self._items) >= self.maximum:
                raise ValueError("There are already 20 active drafts. Discard one or wait for expiry.")
            draft_id = self.kind + "-" + uuid.uuid4().hex
            record = {**values, "draft_id": draft_id,
                      "created_utc": datetime.now(timezone.utc).isoformat(),
                      "expires_after_seconds": self.ttl}
            canonical = json.dumps(record, sort_keys=True, ensure_ascii=False, allow_nan=False)
            record["draft_sha256"] = hashlib.sha256(canonical.encode("utf-8")).hexdigest()
            encoded = json.dumps(record, ensure_ascii=False, allow_nan=False)
            self._items[draft_id] = (time.monotonic(), encoded)
            return json.loads(encoded)

    def get(self, draft_id) -> dict:
        if not isinstance(draft_id, str) or not re.fullmatch(re.escape(self.kind) + r"-[0-9a-f]{32}", draft_id):
            raise ValueError("Use an exact draft_id returned by this connector.")
        with self._lock:
            self._purge()
            item = self._items.get(draft_id)
            if item is None:
                raise ValueError("Draft is missing or expired. Prepare a new draft and review it again.")
            return json.loads(item[1])

    def discard(self, draft_id) -> None:
        with self._lock:
            self.get(draft_id)
            del self._items[draft_id]

    def count(self) -> int:
        with self._lock:
            self._purge()
            return len(self._items)
