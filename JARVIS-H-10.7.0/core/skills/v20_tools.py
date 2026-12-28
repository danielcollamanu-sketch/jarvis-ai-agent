"""v20 toolset: csv_reconcile, schedule_conflicts, table_join.

Same contract as v12-v19: executors take the args dict, return JSON-native
dicts and raise ValueError on invalid input. All three are pure, bounded
transforms over caller-supplied data (no I/O, no execution).
"""
from __future__ import annotations

import csv
import io
from datetime import datetime, timezone
from typing import Any

_MAX_CSV_CHARS = 60_000
_MAX_CSV_ROWS = 5_000
_MAX_EVENTS = 500
_MAX_ROWS = 500


def _str_arg(args: dict[str, Any], key: str, limit: int) -> str:
    value = args.get(key)
    if not isinstance(value, str) or not value.strip() or len(value) > limit:
        raise ValueError(f"«{key}» debe ser texto no vacío de hasta {limit} caracteres.")
    return value


# ----------------------------------------------------------------- csv_reconcile

def _parse_csv(text: str, label: str) -> tuple[list[str], list[dict[str, str]]]:
    reader = csv.DictReader(io.StringIO(text))
    if not reader.fieldnames:
        raise ValueError(f"«{label}» no tiene cabecera CSV válida.")
    fields = [str(f).strip() for f in reader.fieldnames if f is not None and str(f).strip()]
    if not fields:
        raise ValueError(f"«{label}» no tiene cabecera CSV válida.")
    rows: list[dict[str, str]] = []
    for raw in reader:
        row = {(k or "").strip(): ("" if v is None else str(v).strip())
               for k, v in raw.items() if k is not None and str(k).strip()}
        if any(row.values()):
            rows.append(row)
        if len(rows) > _MAX_CSV_ROWS:
            raise ValueError(f"«{label}» supera {_MAX_CSV_ROWS} filas.")
    return fields, rows


def csv_reconcile(args: dict[str, Any]) -> dict[str, Any]:
    """Diff two CSV documents by a key column: added / removed / changed rows."""
    left_text = _str_arg(args, "left_csv", _MAX_CSV_CHARS)
    right_text = _str_arg(args, "right_csv", _MAX_CSV_CHARS)
    key = str(args.get("key") or "").strip()
    if not key:
        raise ValueError("«key» (columna clave) es obligatoria.")
    fields_l, rows_l = _parse_csv(left_text, "left_csv")
    fields_r, rows_r = _parse_csv(right_text, "right_csv")
    if key not in fields_l or key not in fields_r:
        raise ValueError(f"La columna clave «{key}» debe existir en ambos CSV.")
    columns_raw = args.get("columns")
    if columns_raw is None:
        compare_cols = [c for c in fields_l if c in fields_r and c != key]
    else:
        if not isinstance(columns_raw, list) or not columns_raw or len(columns_raw) > 50:
            raise ValueError("«columns» debe ser una lista de 1 a 50 columnas.")
        compare_cols = [str(c).strip() for c in columns_raw]
        if any(not c or c == key or c not in fields_l or c not in fields_r for c in compare_cols):
            raise ValueError("Cada columna de «columns» debe existir en ambos CSV y no ser la clave.")

    def _index(rows: list[dict[str, str]]) -> tuple[dict[str, dict[str, str]], list[str]]:
        idx: dict[str, dict[str, str]] = {}
        dups: list[str] = []
        for row in rows:
            k = row.get(key, "")
            if k in idx:
                dups.append(k)
            else:
                idx[k] = row
        return idx, sorted(set(dups))

    left_idx, left_dups = _index(rows_l)
    right_idx, right_dups = _index(rows_r)
    added = sorted(set(right_idx) - set(left_idx))
    removed = sorted(set(left_idx) - set(right_idx))
    changed: list[dict[str, Any]] = []
    changed_keys: set[str] = set()
    for k in sorted(set(left_idx) & set(right_idx)):
        for col in compare_cols:
            lv, rv = left_idx[k].get(col, ""), right_idx[k].get(col, "")
            if lv != rv:
                changed.append({"key": k, "column": col, "left": lv, "right": rv})
                changed_keys.add(k)
    return {"key": key, "compared_columns": compare_cols,
            "left_rows": len(rows_l), "right_rows": len(rows_r),
            "added_count": len(added), "removed_count": len(removed),
            "changed_count": len(changed),
            "unchanged_count": len(set(left_idx) & set(right_idx)) - len(changed_keys),
            "added_keys": added[:50], "removed_keys": removed[:50],
            "added_rows": [right_idx[k] for k in added[:50]],
            "removed_rows": [left_idx[k] for k in removed[:50]],
            "changes": changed[:100],
            "truncated": len(changed) > 100 or len(added) > 50 or len(removed) > 50,
            "duplicate_keys": {"left": left_dups[:50], "right": right_dups[:50]}}


# ------------------------------------------------------------- schedule_conflicts

def _parse_dt(value: Any) -> datetime | None:
    if isinstance(value, bool) or value is None:
        return None
    if isinstance(value, (int, float)):
        try:
            return datetime.fromtimestamp(float(value), tz=timezone.utc).replace(tzinfo=None)
        except (OverflowError, OSError, ValueError):
            return None
    if not isinstance(value, str) or len(value) > 64 or not value.strip():
        return None
    text = value.strip()
    if text.endswith(("Z", "z")):
        text = text[:-1] + "+00:00"
    try:
        parsed = datetime.fromisoformat(text)
    except ValueError:
        return None
    if parsed.tzinfo is not None:
        parsed = parsed.astimezone(timezone.utc).replace(tzinfo=None)
    return parsed


def schedule_conflicts(args: dict[str, Any]) -> dict[str, Any]:
    """Detect overlapping events per person/group (back-to-back is not a conflict)."""
    events_raw = args.get("events")
    if not isinstance(events_raw, list) or not 1 <= len(events_raw) <= _MAX_EVENTS:
        raise ValueError(f"«events» debe ser una lista de 1 a {_MAX_EVENTS} eventos.")
    parsed: list[dict[str, Any]] = []
    invalid: list[int] = []
    for i, raw in enumerate(events_raw):
        if not isinstance(raw, dict):
            raise ValueError(f"El evento {i + 1} no es un objeto.")
        title = str(raw.get("title") or raw.get("titulo") or f"Evento {i + 1}").strip()[:160]
        start = _parse_dt(raw.get("start") or raw.get("inicio"))
        end = _parse_dt(raw.get("end") or raw.get("fin"))
        group = str(raw.get("group") or raw.get("person") or raw.get("persona")
                    or raw.get("resource") or "general").strip() or "general"
        if start is None or end is None or end <= start:
            invalid.append(i)
            continue
        parsed.append({"index": i, "title": title, "group": group, "start": start, "end": end})
    conflicts: list[dict[str, Any]] = []
    back_to_back = 0
    groups: dict[str, list[dict[str, Any]]] = {}
    for ev in parsed:
        groups.setdefault(ev["group"], []).append(ev)
    for group, items in groups.items():
        items.sort(key=lambda e: (e["start"], e["index"]))
        for a in range(len(items)):
            ea = items[a]
            for b in range(a + 1, len(items)):
                eb = items[b]
                if eb["start"] >= ea["end"]:
                    if eb["start"] == ea["end"]:
                        back_to_back += 1
                    break
                overlap_start = max(ea["start"], eb["start"])
                overlap_end = min(ea["end"], eb["end"])
                minutes = int((overlap_end - overlap_start).total_seconds() // 60)
                if minutes > 0:
                    conflicts.append({"group": group, "a_title": ea["title"], "b_title": eb["title"],
                                      "a_index": ea["index"], "b_index": eb["index"],
                                      "overlap_minutes": minutes,
                                      "overlap_start": overlap_start.isoformat()})
    conflicts.sort(key=lambda c: (c["overlap_start"], c["group"], c["a_index"], c["b_index"]))
    return {"event_count": len(events_raw), "valid_events": len(parsed),
            "invalid_indexes": invalid, "groups": sorted(groups),
            "conflict_count": len(conflicts), "conflicts": conflicts[:100],
            "truncated": len(conflicts) > 100, "back_to_back_count": back_to_back}


# --------------------------------------------------------------------- table_join

def _rows_arg(args: dict[str, Any], key: str) -> list[dict[str, Any]]:
    rows = args.get(key)
    if not isinstance(rows, list) or len(rows) > _MAX_ROWS:
        raise ValueError(f"«{key}» debe ser una lista de hasta {_MAX_ROWS} filas.")
    out: list[dict[str, Any]] = []
    for i, row in enumerate(rows):
        if not isinstance(row, dict):
            raise ValueError(f"{key}[{i}] debe ser un objeto.")
        out.append({str(k): v for k, v in row.items()})
    return out


def _merge_rows(left: dict[str, Any] | None, right: dict[str, Any] | None,
                right_key: str, left_key: str, right_cols: list[str], suffix: str) -> dict[str, Any]:
    out: dict[str, Any] = dict(left) if left is not None else {
        left_key: (right.get(right_key) if right else None)}
    if right is not None:
        for col in right_cols:
            if col == right_key and right_key == left_key:
                continue
            out[col + suffix if col in out else col] = right.get(col)
    elif left is not None:
        for col in right_cols:
            if col == right_key and right_key == left_key:
                continue
            out.setdefault(col + suffix if col in out else col, None)
    return out


def table_join(args: dict[str, Any]) -> dict[str, Any]:
    """SQL-style join of two row sets on a key (inner/left/right/full)."""
    left = _rows_arg(args, "left_rows")
    right = _rows_arg(args, "right_rows")
    left_key = str(args.get("left_key") or args.get("key") or "").strip()
    right_key = str(args.get("right_key") or left_key).strip()
    if not left_key:
        raise ValueError("«left_key» (o «key») es obligatoria.")
    how = str(args.get("how") or "left").strip().lower()
    if how == "outer":
        how = "full"
    if how not in ("inner", "left", "right", "full"):
        raise ValueError("«how» debe ser inner, left, right o full.")
    suffix = str(args.get("right_suffix") or "_right")
    if len(suffix) > 20:
        raise ValueError("«right_suffix» supera los 20 caracteres.")

    def _key_union(rows: list[dict[str, Any]]) -> set[str]:
        keys: set[str] = set()
        for row in rows:
            keys.update(row.keys())
        return keys

    if left and left_key not in _key_union(left):
        raise ValueError(f"La clave izquierda «{left_key}» no aparece en left_rows.")
    if right and right_key not in _key_union(right):
        raise ValueError(f"La clave derecha «{right_key}» no aparece en right_rows.")
    right_cols: list[str] = []
    for row in right:
        for col in row.keys():
            if col not in right_cols:
                right_cols.append(col)

    def norm(value: Any) -> str:
        return "" if value is None else str(value)

    right_idx: dict[str, dict[str, Any]] = {}
    duplicate_right = 0
    for row in right:
        k = norm(row.get(right_key))
        if k in right_idx:
            duplicate_right += 1
        else:
            right_idx[k] = row
    merged: list[dict[str, Any]] = []
    matched = 0
    used_right: set[str] = set()
    for lrow in left:
        k = norm(lrow.get(left_key))
        rrow = right_idx.get(k)
        if rrow is not None:
            matched += 1
            used_right.add(k)
            merged.append(_merge_rows(lrow, rrow, right_key, left_key, right_cols, suffix))
        elif how in ("left", "full"):
            merged.append(_merge_rows(lrow, None, right_key, left_key, right_cols, suffix))
    if how in ("right", "full"):
        for k, rrow in right_idx.items():
            if k not in used_right:
                merged.append(_merge_rows(None, rrow, right_key, left_key, right_cols, suffix))
    return {"how": how, "left_key": left_key, "right_key": right_key,
            "rows": merged[:_MAX_ROWS], "truncated": len(merged) > _MAX_ROWS,
            "left_rows": len(left), "right_rows": len(right), "matched": matched,
            "unmatched_left": len(left) - matched,
            "unmatched_right": len(right_idx) - len(used_right),
            "duplicate_right_keys": duplicate_right}


V20_SKILL_SPECS: tuple[tuple[str, str, str, str, dict[str, Any], Any], ...] = (
    ("csv_reconcile", "Reconciliador de CSV", "Datos",
     "Compara dos CSV por una columna clave: filas añadidas, eliminadas y cambiadas (con columnas comparadas a elegir), claves duplicadas y resumen listo para auditar.",
     {"key": "id",
      "left_csv": "id,nombre,precio\n1,Pan,1.20\n2,Leche,0.95\n",
      "right_csv": "id,nombre,precio\n1,Pan,1.25\n3,Huevos,2.40\n"}, csv_reconcile),
    ("schedule_conflicts", "Detector de conflictos de agenda", "Productividad",
     "Detecta solapes entre eventos agrupados por persona o recurso (con minutos de solape), marca eventos inválidos y cuenta los seguidos sin hueco (no son conflicto).",
     {"events": [{"title": "Reunión equipo", "start": "2026-12-26T10:00:00", "end": "2026-12-26T11:00:00", "group": "Ana"},
                 {"title": "Cliente", "start": "2026-12-26T10:30:00", "end": "2026-12-26T11:30:00", "group": "Ana"},
                 {"title": "Gimnasio", "start": "2026-12-26T18:00:00", "end": "2026-12-26T19:00:00", "group": "Ana"}]},
     schedule_conflicts),
    ("table_join", "Unión de tablas por clave", "Datos",
     "Une dos conjuntos de filas estilo SQL (inner/left/right/full) por clave, con sufijo ante columnas duplicadas y conteo de coincidencias y no coincidentes.",
     {"left_rows": [{"id": 1, "nombre": "Ana"}, {"id": 2, "nombre": "Luis"}],
      "right_rows": [{"id": 1, "ciudad": "Madrid"}, {"id": 3, "ciudad": "Oviedo"}],
      "left_key": "id", "how": "left"}, table_join),
)
