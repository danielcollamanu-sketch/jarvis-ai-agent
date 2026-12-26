from __future__ import annotations

import json
from typing import Any


def sse_event(event: str, data: dict[str, Any]) -> str:
    safe_event = "".join(ch for ch in str(event) if ch.isalnum() or ch in "_-:")[:40] or "message"
    payload = json.dumps(data, ensure_ascii=False, separators=(",", ":"), default=str)
    return f"event: {safe_event}\ndata: {payload}\n\n"
