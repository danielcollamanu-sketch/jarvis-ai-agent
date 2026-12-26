from __future__ import annotations

from typing import Any, Iterable


def pack_context_pieces(pieces: Iterable[tuple[Any, Any]], max_chars: int) -> str:
    """Pack priority-ordered context pieces into a bounded character budget.

    Same contract as the historical inline loop in ``PersonalAgent``:
    higher priority first, blocks clipped to the remaining budget, blocks
    joined with blank lines. Two processing savings are added:

    - exact-duplicate blocks are emitted once;
    - long lines (>= 40 chars after stripping) already emitted by a
      higher-priority block are not repeated downstream. Short lines
      (headers, bullets markers) are always kept, so structure survives.

    This reduces the characters the model must process without dropping
    any unique information: duplicates by definition add no content.
    """
    try:
        ordered = sorted(pieces, key=lambda item: item[0], reverse=True)
    except Exception:
        ordered = list(pieces)
    try:
        remaining = max(0, int(max_chars))
    except (TypeError, ValueError, OverflowError):
        remaining = 0
    packed: list[str] = []
    seen_blocks: set[str] = set()
    seen_lines: set[str] = set()
    for _priority, block in ordered:
        if remaining <= 0:
            break
        text = str(block or "").strip()
        if not text or text in seen_blocks:
            continue
        seen_blocks.add(text)
        kept: list[str] = []
        for line in text.splitlines():
            key = line.strip()
            if len(key) >= 40:
                if key in seen_lines:
                    continue
                seen_lines.add(key)
            kept.append(line)
        deduped = "\n".join(kept).strip()
        if not deduped:
            continue
        clipped = deduped[:remaining]
        packed.append(clipped)
        remaining -= len(clipped) + 2
    return "\n\n".join(packed)
