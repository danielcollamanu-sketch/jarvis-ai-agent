"""v64: cuarta tanda — 15 skills nuevas (252 -> 267) y más diversidad.

Estadística (valores atípicos, percentiles), ciencia (gas ideal,
decibelios, energía sísmica), salud y deporte (ciclos de sueño,
ritmo de carrera), finanzas (ROI/CAGR, precio por unidad), música
(nota ↔ frecuencia), meteorología (Beaufort, punto de rocío),
productividad (matriz de Eisenhower, intervalos) y aula (curvas de
notas). Todas puras y deterministas; ninguna toca red ni disco.
"""
from __future__ import annotations

import math
import re
import time
from typing import Any

# Nota v64: SkillError local (subclase de ValueError, igual que en
# v63_tools) para evitar el import circular con registry.py.
class SkillError(ValueError):
    pass


def _raise(message: str):
    raise SkillError(message)


def _req_str(args: dict[str, Any], key: str) -> str:
    value = args.get(key)
    if not isinstance(value, str) or not value.strip():
        _raise(f"Falta «{key}» (texto no vacío).")
    return value.strip()


def _coerce_num(value: Any, key: str) -> float:
    if isinstance(value, bool):
        _raise(f"«{key}» debe ser numérico.")
    if isinstance(value, (int, float)):
        number = float(value)
    else:
        try:
            number = float(str(value).strip().replace(",", "."))
        except (TypeError, ValueError):
            _raise(f"«{key}» debe ser numérico.")
    if not math.isfinite(number):
        _raise(f"«{key}» está fuera del rango permitido.")
    return number


def _req_num(args: dict[str, Any], key: str, *, lo: float | None = None,
             hi: float | None = None) -> float:
    if key not in args or args.get(key) is None:
        _raise(f"Falta «{key}».")
    number = _coerce_num(args.get(key), key)
    if lo is not None and number < lo:
        _raise(f"«{key}» debe ser >= {lo:g}.")
    if hi is not None and number > hi:
        _raise(f"«{key}» debe ser <= {hi:g}.")
    return number


def _opt_num(args: dict[str, Any], key: str, default: float, *, lo: float | None = None,
             hi: float | None = None) -> float:
    if args.get(key) is None:
        return default
    return _req_num(args, key, lo=lo, hi=hi)


def _round(value: float, digits: int = 6) -> float:
    return round(float(value), digits)


def _num_list(value: Any, key: str, *, minimum: int = 1) -> list[float]:
    if not isinstance(value, list) or len(value) < minimum:
        _raise(f"«{key}» debe ser una lista con al menos {minimum} valores.")
    if len(value) > 10000:
        _raise(f"«{key}» supera el máximo de 10000 valores.")
    return [_coerce_num(v, f"{key}[{i}]") for i, v in enumerate(value)]


def _percentile(sorted_data: list[float], pct: float) -> float:
    if not sorted_data:
        _raise("Sin datos.")
    if len(sorted_data) == 1:
        return sorted_data[0]
    rank = (pct / 100.0) * (len(sorted_data) - 1)
    low = int(math.floor(rank))
    high = min(low + 1, len(sorted_data) - 1)
    frac = rank - low
    return sorted_data[low] + frac * (sorted_data[high] - sorted_data[low])


def _mean(values: list[float]) -> float:
    return sum(values) / len(values)


def _pstdev(values: list[float], mean: float) -> float:
    if len(values) < 2:
        return 0.0
    return math.sqrt(sum((v - mean) ** 2 for v in values) / len(values))


# ------------------------------------------------------------ atípicos
def outlier_detect(args: dict[str, Any]) -> dict[str, Any]:
    data = _num_list(args.get("data"), "data")
    ordered = sorted(data)
    mean = _mean(data)
    stdev = _pstdev(data, mean)
    result: dict[str, Any] = {
        "count": len(data),
        "mean": _round(mean),
        "stdev": _round(stdev),
        "median": _round(_percentile(ordered, 50)),
    }
    if len(data) < 4:
        result["outliers"] = []
        result["note"] = "Con menos de 4 valores no se aplica la regla IQR (se dan media y desviación)."
        return result
    q1 = _percentile(ordered, 25)
    q3 = _percentile(ordered, 75)
    iqr = q3 - q1
    lower, upper = q1 - 1.5 * iqr, q3 + 1.5 * iqr
    extreme_lower, extreme_upper = q1 - 3.0 * iqr, q3 + 3.0 * iqr
    outliers = []
    for index, value in enumerate(data):
        level = None
        if value < extreme_lower or value > extreme_upper:
            level = "extremo"
        elif value < lower or value > upper:
            level = "moderado"
        if level:
            outliers.append({
                "index": index,
                "value": _round(value),
                "z_score": _round((value - mean) / stdev if stdev else 0.0),
                "level": level,
            })
    result.update({
        "q1": _round(q1), "q3": _round(q3), "iqr": _round(iqr),
        "fences": [_round(lower), _round(upper)],
        "extreme_fences": [_round(extreme_lower), _round(extreme_upper)],
        "outliers": outliers,
        "method": "Regla IQR (Tukey): moderado >1.5·IQR, extremo >3·IQR; z con media/desviación poblacional.",
    })
    return result


# ------------------------------------------------------------ percentiles
def percentile_rank(args: dict[str, Any]) -> dict[str, Any]:
    data = _num_list(args.get("data"), "data")
    ordered = sorted(data)
    operation = str(args.get("operation") or "rank").strip().lower()
    if operation == "value_at":
        pct = _req_num(args, "percentile", lo=0, hi=100)
        return {
            "operation": operation,
            "percentile": pct,
            "value": _round(_percentile(ordered, pct)),
            "count": len(data),
            "min": _round(ordered[0]), "max": _round(ordered[-1]),
            "median": _round(_percentile(ordered, 50)),
        }
    if operation != "rank":
        _raise("«operation» debe ser rank o value_at.")
    value = _req_num(args, "value")
    below = sum(1 for v in data if v < value)
    equal = sum(1 for v in data if v == value)
    pct_rank = (below + 0.5 * equal) / len(data) * 100.0
    rank_low = below + equal  # 1-based count of values <= value
    return {
        "operation": operation,
        "value": _round(value),
        "percentile_rank": _round(pct_rank, 2),
        "count_below": below,
        "count_equal": equal,
        "rank_from_lowest": rank_low,
        "count": len(data),
        "min": _round(ordered[0]), "max": _round(ordered[-1]),
        "median": _round(_percentile(ordered, 50)),
        "note": "Rango percentil con empates a medias: (debajo + ½·iguales)/total.",
    }


# -------------------------------------------------------------- gas ideal
_R_GAS = 8.314462618


def ideal_gas_law(args: dict[str, Any]) -> dict[str, Any]:
    keys = ("pressure_kpa", "volume_l", "moles", "temperature_c")
    given = {k: args.get(k) for k in keys if args.get(k) is not None}
    if len(given) != 3:
        _raise("Indica exactamente tres de pressure_kpa, volume_l, moles, temperature_c; el cuarto se despeja.")
    vals = {k: _coerce_num(v, k) for k, v in given.items()}
    for key in ("pressure_kpa", "volume_l", "moles"):
        if key in vals and vals[key] <= 0:
            _raise(f"«{key}» debe ser mayor que cero.")
    if "temperature_c" in vals and vals["temperature_c"] <= -273.15:
        _raise("La temperatura debe estar por encima del cero absoluto (-273.15 °C).")
    missing = next(k for k in keys if k not in vals)

    def temp_k() -> float:
        return vals["temperature_c"] + 273.15

    if missing == "pressure_kpa":
        vals["pressure_kpa"] = vals["moles"] * _R_GAS * temp_k() / vals["volume_l"]
    elif missing == "volume_l":
        vals["volume_l"] = vals["moles"] * _R_GAS * temp_k() / vals["pressure_kpa"]
    elif missing == "moles":
        vals["moles"] = vals["pressure_kpa"] * vals["volume_l"] / (_R_GAS * temp_k())
    else:
        kelvin = vals["pressure_kpa"] * vals["volume_l"] / (vals["moles"] * _R_GAS)
        vals["temperature_c"] = kelvin - 273.15
    return {
        "formula": "P·V = n·R·T (R = 8.314462618 J/(mol·K))",
        "solved": missing,
        "pressure_kpa": _round(vals["pressure_kpa"], 4),
        "volume_l": _round(vals["volume_l"], 4),
        "moles": _round(vals["moles"], 6),
        "temperature_c": _round(vals["temperature_c"], 3),
        "temperature_k": _round(vals["temperature_c"] + 273.15, 3),
        "note": "Gas ideal: la aproximación empeora a alta presión o baja temperatura.",
    }


# ------------------------------------------------------------ nota musical
_NOTE_BASE = {"C": 0, "D": 2, "E": 4, "F": 5, "G": 7, "A": 9, "B": 11,
              "DO": 0, "RE": 2, "MI": 4, "FA": 5, "SOL": 7, "LA": 9, "SI": 11}
_NOTE_NAMES = ["C", "C#", "D", "D#", "E", "F", "F#", "G", "G#", "A", "A#", "B"]


def _midi_to_freq(midi: float) -> float:
    return 440.0 * (2.0 ** ((midi - 69) / 12.0))


def note_frequency(args: dict[str, Any]) -> dict[str, Any]:
    operation = str(args.get("operation") or "to_frequency").strip().lower()
    if operation == "from_frequency":
        freq = _req_num(args, "frequency_hz", lo=0.0001, hi=200000)
        midi_exact = 69.0 + 12.0 * math.log2(freq / 440.0)
        midi_round = int(round(midi_exact))
        cents = (midi_exact - midi_round) * 100.0
        name = _NOTE_NAMES[midi_round % 12] + str(midi_round // 12 - 1)
        return {
            "operation": operation,
            "frequency_hz": _round(freq, 3),
            "nearest_note": name,
            "midi": midi_round,
            "cents_deviation": _round(cents, 1),
            "note": "Desviación en cents respecto a la nota más cercana (A4 = 440 Hz).",
        }
    if operation != "to_frequency":
        _raise("«operation» debe ser to_frequency o from_frequency.")
    raw = _req_str(args, "note").upper().replace(" ", "")
    m = re.fullmatch(r"(DO|RE|MI|FA|SOL|LA|SI|[A-G])(##|BB|#|B|X)?(-?\d{1,2})", raw)
    if not m:
        _raise("La nota debe tener formato como C#4, Bb3 o La4 (solfeo aceptado).")
    letter, accidental, octave_s = m.group(1), m.group(2) or "", int(m.group(3))
    if not (-2 <= octave_s <= 9):
        _raise("La octava debe estar entre -2 y 9.")
    shift = {"": 0, "#": 1, "X": 2, "B": -1, "BB": -2}[accidental]
    semitone = _NOTE_BASE[letter] + shift
    midi = (octave_s + 1) * 12 + semitone
    canonical = _NOTE_NAMES[semitone % 12] + str(octave_s + semitone // 12)
    return {
        "operation": operation,
        "note": raw,
        "canonical_name": canonical,
        "midi": midi,
        "frequency_hz": _round(_midi_to_freq(midi), 3),
        "reference": "A4 (La4) = 440 Hz, temperamento igual.",
    }


# ------------------------------------------------------------- ciclos sueño
def _parse_hhmm(raw: Any, key: str) -> int:
    m = re.fullmatch(r"(\d{1,2}):(\d{2})", str(raw or "").strip())
    if not m:
        _raise(f"«{key}» debe ser una hora HH:MM (24 h).")
    hh, mm = int(m.group(1)), int(m.group(2))
    if hh > 23 or mm > 59:
        _raise(f"«{key}» no es una hora válida.")
    return hh * 60 + mm


def _fmt_hhmm(minutes: int) -> str:
    minutes %= 1440
    return f"{minutes // 60:02d}:{minutes % 60:02d}"


def sleep_cycles(args: dict[str, Any]) -> dict[str, Any]:
    cycle = int(_opt_num(args, "cycle_minutes", 90, lo=30, hi=240))
    latency = int(_opt_num(args, "fall_asleep_minutes", 15, lo=0, hi=120))
    now_min = _parse_hhmm(args["at"], "at") if args.get("at") else None
    if args.get("wake_time"):
        wake = _parse_hhmm(args.get("wake_time"), "wake_time")
        plan = []
        for cycles in range(6, 2, -1):
            bedtime = wake - cycles * cycle - latency
            plan.append({
                "cycles": cycles,
                "sleep_minutes": cycles * cycle,
                "bedtime": _fmt_hhmm(bedtime),
                "bedtime_day_offset": -1 if bedtime < 0 else 0,
                "quality": "recomendado" if cycles >= 5 else ("aceptable" if cycles == 4 else "corto"),
            })
        return {
            "mode": "wake_target",
            "wake_time": _fmt_hhmm(wake),
            "cycle_minutes": cycle,
            "fall_asleep_minutes": latency,
            "plan": plan,
            "note": "Ciclos de longitud indicada (90 min es lo habitual); súmale tu tiempo para dormirte.",
        }
    if args.get("bedtime"):
        bed = _parse_hhmm(args.get("bedtime"), "bedtime")
        plan = []
        for cycles in range(3, 7):
            wake = bed + latency + cycles * cycle
            plan.append({
                "cycles": cycles,
                "sleep_minutes": cycles * cycle,
                "wake_time": _fmt_hhmm(wake),
                "wake_day_offset": 1 if wake >= 1440 else 0,
                "quality": "recomendado" if cycles >= 5 else ("aceptable" if cycles == 4 else "corto"),
            })
        return {
            "mode": "bedtime_now",
            "bedtime": _fmt_hhmm(bed),
            "cycle_minutes": cycle,
            "fall_asleep_minutes": latency,
            "plan": plan,
            "note": "Despertar al completar cada ciclo completo desde la hora indicada.",
        }
    if now_min is not None:
        return sleep_cycles({**args, "bedtime": _fmt_hhmm(now_min)})
    _raise("Indica «wake_time» (a qué hora despertar) o «bedtime» (a qué hora acostarte).")


# ---------------------------------------------------------------------- ROI
def roi_calculator(args: dict[str, Any]) -> dict[str, Any]:
    initial = _req_num(args, "initial", lo=0.0001)
    final = _req_num(args, "final", lo=0)
    profit = final - initial
    roi = profit / initial * 100.0
    out: dict[str, Any] = {
        "initial": _round(initial, 2),
        "final": _round(final, 2),
        "profit": _round(profit, 2),
        "roi_percent": _round(roi, 2),
        "multiple": _round(final / initial, 4),
    }
    if args.get("years") is not None:
        years = _req_num(args, "years", lo=0.01, hi=200)
        if final > 0:
            cagr = ((final / initial) ** (1.0 / years) - 1.0) * 100.0
            out["annualized_percent"] = _round(cagr, 2)
        else:
            out["annualized_percent"] = -100.0
        out["years"] = years
    out["note"] = "Sin contar impuestos, comisiones ni inflación salvo que los incluyas en los importes."
    return out


# ------------------------------------------------------------- Eisenhower
def eisenhower_matrix(args: dict[str, Any]) -> dict[str, Any]:
    tasks = args.get("tasks")
    if not isinstance(tasks, list) or not tasks:
        _raise("«tasks» debe ser una lista no vacía de {title, urgent, important}.")
    if len(tasks) > 200:
        _raise("«tasks» supera el máximo de 200 tareas.")
    quadrants: dict[str, list[str]] = {
        "do": [], "schedule": [], "delegate": [], "eliminate": [],
    }
    labels = {
        "do": "1 · Hacer ahora (urgente e importante)",
        "schedule": "2 · Programar (importante, no urgente)",
        "delegate": "3 · Delegar (urgente, no importante)",
        "eliminate": "4 · Eliminar (ni urgente ni importante)",
    }
    for index, task in enumerate(tasks):
        if not isinstance(task, dict):
            _raise(f"tasks[{index}] debe ser un objeto.")
        title = str(task.get("title") or "").strip()
        if not title:
            _raise(f"tasks[{index}] necesita «title» no vacío.")
        urgent = bool(task.get("urgent"))
        important = bool(task.get("important"))
        key = "do" if urgent and important else "schedule" if important else "delegate" if urgent else "eliminate"
        quadrants[key].append(title)
    return {
        "quadrants": {f"{labels[k]}": {"count": len(v), "tasks": v} for k, v in quadrants.items()},
        "total_tasks": len(tasks),
        "advice": "Protege el cuadrante 2 (programar): es donde se gana el control sin apagar fuegos.",
    }


# ---------------------------------------------------------- precio por unidad
_UNIT_FACTOR = {
    "g": ("mass", 1.0), "kg": ("mass", 1000.0), "mg": ("mass", 0.001),
    "ml": ("volume", 1.0), "l": ("volume", 1000.0), "cl": ("volume", 10.0),
    "ud": ("count", 1.0), "unit": ("count", 1.0), "units": ("count", 1.0),
    "unidad": ("count", 1.0), "unidades": ("count", 1.0),
}
_UNIT_LABEL = {"mass": "precio por kg", "volume": "precio por litro", "count": "precio por unidad"}


def unit_price_compare(args: dict[str, Any]) -> dict[str, Any]:
    items = args.get("items")
    if not isinstance(items, list) or len(items) < 2:
        _raise("«items» necesita al menos 2 productos {name, price, quantity, unit}.")
    if len(items) > 50:
        _raise("«items» supera el máximo de 50 productos.")
    rows = []
    for index, item in enumerate(items):
        if not isinstance(item, dict):
            _raise(f"items[{index}] debe ser un objeto.")
        name = str(item.get("name") or f"Producto {index + 1}").strip()
        price = _req_num(item, "price", lo=0.0001)
        quantity = _req_num(item, "quantity", lo=0.0001)
        unit_raw = str(item.get("unit") or "ud").strip().lower()
        if unit_raw not in _UNIT_FACTOR:
            _raise(f"Unidad no soportada en items[{index}]: usa g, kg, ml, l, cl, ud/unit.")
        family, factor = _UNIT_FACTOR[unit_raw]
        base_qty = quantity * factor
        per_base = price / base_qty
        rows.append({
            "name": name, "price": _round(price, 4), "quantity": quantity,
            "unit": unit_raw, "family": family,
            "base_quantity": _round(base_qty, 4),
            "per_kg": _round(per_base * 1000, 4) if family == "mass" else None,
            "per_liter": _round(per_base * 1000, 4) if family == "volume" else None,
            "per_unit": _round(per_base, 4) if family == "count" else None,
            "_per_base": per_base,
        })
    by_family: dict[str, list[dict[str, Any]]] = {}
    for row in rows:
        by_family.setdefault(row["family"], []).append(row)
    best: dict[str, str] = {}
    for family, group in by_family.items():
        cheapest = min(group, key=lambda r: r["_per_base"])
        best[_UNIT_LABEL[family]] = cheapest["name"]
        group.sort(key=lambda r: r["_per_base"])
    for row in rows:
        del row["_per_base"]
    return {
        "items": rows,
        "cheapest_by_family": best,
        "note": "Compara dentro de cada familia (masa/volumen/unidad); el orden de items queda por precio normalizado.",
    }


# --------------------------------------------------------------- ritmo carrera
def _parse_pace(raw: Any) -> float | None:
    if isinstance(raw, (int, float)) and not isinstance(raw, bool):
        return float(raw)
    m = re.fullmatch(r"(\d{1,3}):(\d{1,2})", str(raw or "").strip())
    if not m:
        return None
    return int(m.group(1)) * 60 + int(m.group(2))


def _parse_time_arg(raw: Any, key: str) -> float:
    if isinstance(raw, (int, float)) and not isinstance(raw, bool):
        return float(raw)
    text = str(raw or "").strip()
    parts = text.split(":")
    try:
        if len(parts) == 3:
            return int(parts[0]) * 3600 + int(parts[1]) * 60 + float(parts[2])
        if len(parts) == 2:
            return int(parts[0]) * 60 + float(parts[1])
        return float(text)
    except ValueError:
        _raise(f"«{key}» debe ser segundos o una duración MM:SS / HH:MM:SS.")


def _fmt_clock(seconds: float) -> str:
    total = int(round(seconds))
    hours, rem = divmod(total, 3600)
    minutes, secs = divmod(rem, 60)
    return f"{hours}:{minutes:02d}:{secs:02d}" if hours else f"{minutes}:{secs:02d}"


def _fmt_pace(seconds_per_km: float) -> str:
    total = int(round(seconds_per_km))
    return f"{total // 60}:{total % 60:02d}"


def race_pace(args: dict[str, Any]) -> dict[str, Any]:
    distance = args.get("distance_km")
    time_raw = args.get("time")
    pace_raw = args.get("pace")
    known = [v is not None for v in (distance, time_raw, pace_raw)]
    target_distance = args.get("target_distance_km")
    if target_distance is not None:
        if distance is None or time_raw is None:
            _raise("Con «target_distance_km» indica la distancia y el tiempo de referencia.")
        ref_d = _req_num(args, "distance_km", lo=0.01, hi=100000)
        ref_t = _parse_time_arg(time_raw, "time")
        if ref_t <= 0:
            _raise("«time» debe ser mayor que cero.")
        tgt_d = _req_num(args, "target_distance_km", lo=0.01, hi=100000)
        predicted = ref_t * (tgt_d / ref_d) ** 1.06
        return {
            "operation": "riegel_prediction",
            "reference_distance_km": _round(ref_d, 3),
            "reference_time": _fmt_clock(ref_t),
            "target_distance_km": _round(tgt_d, 3),
            "predicted_time": _fmt_clock(predicted),
            "predicted_pace": _fmt_pace(predicted / tgt_d) + " /km",
            "formula": "t2 = t1 · (d2/d1)^1.06 (Riegel)",
            "note": "Estimación de resistencia; el estado de forma manda.",
        }
    if sum(known) != 2:
        _raise("Indica dos de: distance_km, time (MM:SS o segundos), pace (MM:SS por km).")
    dist_val = _req_num(args, "distance_km", lo=0.01, hi=100000) if distance is not None else None
    time_val = _parse_time_arg(time_raw, "time") if time_raw is not None else None
    pace_val = _parse_pace(args.get("pace")) if pace_raw is not None else None
    if pace_raw is not None and pace_val is None:
        _raise("«pace» debe ser MM:SS por km o segundos por km.")
    if time_val is not None and time_val <= 0:
        _raise("«time» debe ser mayor que cero.")
    if pace_val is not None and pace_val <= 0:
        _raise("«pace» debe ser mayor que cero.")
    if dist_val is None:
        dist_val = time_val / pace_val
        solved = "distance_km"
    elif time_val is None:
        time_val = pace_val * dist_val
        solved = "time"
    else:
        pace_val = time_val / dist_val
        solved = "pace"
    return {
        "operation": "pace_solve",
        "solved": solved,
        "distance_km": _round(dist_val, 4),
        "time": _fmt_clock(time_val),
        "time_seconds": _round(time_val, 1),
        "pace": _fmt_pace(pace_val) + " /km",
        "pace_sec_per_km": _round(pace_val, 2),
        "speed_kmh": _round(3600.0 / pace_val, 2),
    }


# --------------------------------------------------------------- decibelios
def decibel_convert(args: dict[str, Any]) -> dict[str, Any]:
    operation = str(args.get("operation") or "").strip().lower()
    kind = str(args.get("kind") or "power").strip().lower()
    if kind not in ("power", "voltage"):
        _raise("«kind» debe ser power o voltage.")
    divisor = 10.0 if kind == "power" else 20.0
    if operation == "gain_to_ratio":
        db = _req_num(args, "db")
        ratio = 10.0 ** (db / divisor)
        return {"operation": operation, "kind": kind, "db": _round(db, 4),
                "ratio": _round(ratio, 6),
                "note": f"Ganancia de {kind}: ratio = 10^(dB/{int(divisor)})."}
    if operation == "ratio_to_gain":
        ratio = _req_num(args, "ratio", lo=0.000001)
        db = divisor * math.log10(ratio)
        return {"operation": operation, "kind": kind, "ratio": _round(ratio, 6),
                "db": _round(db, 4)}
    if operation == "sum_sources":
        levels = _num_list(args.get("levels_db"), "levels_db", minimum=1)
        if len(levels) > 1000:
            _raise("«levels_db» supera el máximo de 1000 fuentes.")
        total_power = sum(10.0 ** (lv / 10.0) for lv in levels)
        total_db = 10.0 * math.log10(total_power)
        return {"operation": operation, "sources": len(levels),
                "total_db": _round(total_db, 2),
                "individual_db": [_round(lv, 2) for lv in levels],
                "note": "Suma incoherente de potencias (fuentes no correlacionadas)."}
    _raise("«operation» debe ser gain_to_ratio, ratio_to_gain o sum_sources.")


# --------------------------------------------------------- intervalos timer
def interval_timer(args: dict[str, Any]) -> dict[str, Any]:
    rounds = int(_opt_num(args, "rounds", 4, lo=1, hi=100))
    work = _opt_num(args, "work_seconds", 40, lo=1, hi=86400)
    rest = _opt_num(args, "rest_seconds", 20, lo=0, hi=86400)
    prepare = _opt_num(args, "prepare_seconds", 10, lo=0, hi=3600)
    segments = []
    cursor = 0.0
    if prepare > 0:
        segments.append({"type": "Preparación", "starts_at_s": 0,
                         "ends_at_s": _round(prepare, 1), "duration_s": _round(prepare, 1)})
        cursor = prepare
    for r in range(1, rounds + 1):
        segments.append({"type": f"Trabajo {r}", "starts_at_s": _round(cursor, 1),
                         "ends_at_s": _round(cursor + work, 1), "duration_s": _round(work, 1)})
        cursor += work
        if rest > 0 and r < rounds:
            segments.append({"type": f"Descanso {r}", "starts_at_s": _round(cursor, 1),
                             "ends_at_s": _round(cursor + rest, 1), "duration_s": _round(rest, 1)})
            cursor += rest
    return {
        "rounds": rounds,
        "work_seconds": work,
        "rest_seconds": rest,
        "prepare_seconds": prepare,
        "total_seconds": _round(cursor, 1),
        "total_clock": _fmt_clock(cursor),
        "work_total_seconds": _round(work * rounds, 1),
        "segments": segments,
        "note": "Cronología lista para un temporizador por intervalos (sin descanso tras la última ronda).",
    }


# ------------------------------------------------------------------ Beaufort
_BEAUFORT = [
    (0.3, 0, "Calma"),
    (1.6, 1, "Ventolina"),
    (3.4, 2, "Brisa muy débil"),
    (5.5, 3, "Brisa débil"),
    (8.0, 4, "Brisa moderada"),
    (10.8, 5, "Brisa fresca"),
    (13.9, 6, "Brisa fuerte"),
    (17.2, 7, "Viento fuerte"),
    (20.8, 8, "Temporal"),
    (24.5, 9, "Temporal fuerte"),
    (28.5, 10, "Temporal muy fuerte"),
    (32.7, 11, "Tempestad (violento)"),
]


def beaufort_wind(args: dict[str, Any]) -> dict[str, Any]:
    if args.get("speed_ms") is not None:
        ms = _req_num(args, "speed_ms", lo=0, hi=200)
    elif args.get("speed_kmh") is not None:
        ms = _req_num(args, "speed_kmh", lo=0, hi=720) / 3.6
    else:
        _raise("Indica «speed_ms» (m/s) o «speed_kmh» (km/h).")
    # selección directa: primer tramo [inferior, superior) que contiene la velocidad
    force, label = 12, "Huracán"
    previous = 0.0
    for limit, f, text in _BEAUFORT:
        if previous <= ms < limit:
            force, label = f, text
            break
        previous = limit
    else:
        if ms >= _BEAUFORT[-1][0]:
            force, label = 12, "Huracán"
    return {
        "speed_ms": _round(ms, 2),
        "speed_kmh": _round(ms * 3.6, 1),
        "beaufort_force": force,
        "beaufort_label": label,
        "note": "Escala Beaufort (1805) en su uso meteorológico moderno (10 m de altura).",
    }


# ------------------------------------------------------------ punto de rocío
def dew_point(args: dict[str, Any]) -> dict[str, Any]:
    temp = _req_num(args, "temperature_c", lo=-80, hi=60)
    rh = _req_num(args, "relative_humidity_percent", lo=0.1, hi=100)
    a, b = 17.27, 237.7
    alpha = math.log(rh / 100.0) + (a * temp) / (b + temp)
    dew = b * alpha / (a - alpha)
    spread = temp - dew
    if dew < 10:
        comfort = "seco (puede resecar)"
    elif dew < 16:
        comfort = "confortable para la mayoría"
    elif dew < 18:
        comfort = "ligeramente húmedo"
    elif dew < 21:
        comfort = "pegajoso"
    else:
        comfort = "opresivo"
    return {
        "temperature_c": _round(temp, 2),
        "relative_humidity_percent": _round(rh, 2),
        "dew_point_c": _round(dew, 2),
        "spread_c": _round(spread, 2),
        "comfort": comfort,
        "method": "Fórmula de Magnus (a=17.27, b=237.7 °C); el aire se satura al enfriar a este punto.",
    }


# ------------------------------------------------------------- sismos/TNT
def earthquake_energy(args: dict[str, Any]) -> dict[str, Any]:
    operation = str(args.get("operation") or "from_magnitude").strip().lower()
    if operation == "from_magnitude":
        mag = _req_num(args, "magnitude", lo=-2, hi=12)
        energy_j = 10.0 ** (1.5 * mag + 4.8)
        tnt_kg = energy_j / 4.184e6
        amplitude_vs_m6 = 10.0 ** (mag - 6.0)
        if tnt_kg >= 1e9:
            tnt_text = f"{tnt_kg / 1e9:.3g} Mt de TNT"
        elif tnt_kg >= 1e6:
            tnt_text = f"{tnt_kg / 1e6:.3g} kt de TNT"
        elif tnt_kg >= 1e3:
            tnt_text = f"{tnt_kg / 1e3:.3g} t de TNT"
        else:
            tnt_text = f"{tnt_kg:.3g} kg de TNT"
        return {
            "operation": operation,
            "magnitude": _round(mag, 2),
            "energy_joules": f"{energy_j:.3e}",
            "tnt_equivalent": tnt_text,
            "tnt_kg": f"{tnt_kg:.3e}",
            "amplitude_vs_m6": _round(amplitude_vs_m6, 4),
            "energy_vs_m6": _round(10.0 ** (1.5 * (mag - 6.0)), 3),
            "note": "E = 10^(1.5M+4.8) J (Gutenberg-Richter/Kanamori); cada +1 suma ≈31.6× energía y 10× amplitud.",
        }
    _raise("«operation» debe ser from_magnitude.")


# ------------------------------------------------------------- curva de notas
def grade_curve(args: dict[str, Any]) -> dict[str, Any]:
    scores = _num_list(args.get("scores"), "scores")
    for value in scores:
        if not (0 <= value <= 100):
            _raise("Las notas deben estar entre 0 y 100.")
    operation = str(args.get("operation") or "add_points").strip().lower()
    if operation == "add_points":
        points = _req_num(args, "points", lo=-100, hi=100)
        adjusted = [min(100.0, max(0.0, s + points)) for s in scores]
        detail = {"points_added": points}
    elif operation == "to_mean":
        target = _req_num(args, "target_mean", lo=0, hi=100)
        shift = target - _mean(scores)
        adjusted = [min(100.0, max(0.0, s + shift)) for s in scores]
        detail = {"target_mean": target, "shift_applied": _round(shift, 3)}
    elif operation == "sqrt_curve":
        adjusted = [10.0 * math.sqrt(s) for s in scores]
        detail = {"formula": "nota' = 10·√nota (escala 0-100)"}
    else:
        _raise("«operation» debe ser add_points, to_mean o sqrt_curve.")
    before_mean, after_mean = _mean(scores), _mean(adjusted)
    return {
        "operation": operation,
        **detail,
        "count": len(scores),
        "mean_before": _round(before_mean, 2),
        "mean_after": _round(after_mean, 2),
        "min_before": _round(min(scores)), "max_before": _round(max(scores)),
        "min_after": _round(min(adjusted), 2), "max_after": _round(max(adjusted), 2),
        "approved_before_60": sum(1 for s in scores if s >= 60),
        "approved_after_60": sum(1 for s in adjusted if s >= 60),
        "adjusted": [_round(v, 2) for v in adjusted],
        "note": "Los valores quedan limitados a 0-100; revisa los extremos antes de publicar notas.",
    }


V64_SKILL_SPECS = [
    ("outlier_detect", "Detectar valores atípicos", "Datos",
     "Localiza valores atípicos en una lista con la regla IQR de Tukey (moderados y extremos) y su puntuación z.",
     {"data": [10, 11, 9, 10, 12, 11, 10, 95]}, outlier_detect),
    ("percentile_rank", "Rango percentil", "Datos",
     "Obtiene el rango percentil de un valor dentro de un conjunto, o el valor correspondiente a un percentil dado.",
     {"data": [1, 2, 3, 4, 5, 6, 7, 8, 9, 10], "value": 7}, percentile_rank),
    ("ideal_gas_law", "Ley de los gases ideales", "Física",
     "Resuelve P·V = n·R·T despejando presión, volumen, moles o temperatura con unidades prácticas (kPa, L, °C).",
     {"pressure_kpa": 101.325, "volume_l": 24.5, "moles": 1}, ideal_gas_law),
    ("note_frequency", "Nota musical y frecuencia", "Música",
     "Convierte una nota (C#4, Bb3 o solfeo La4) a hercios y MIDI, o halla la nota más cercana a una frecuencia con su desviación en cents.",
     {"note": "A4"}, note_frequency),
    ("sleep_cycles", "Planificador de ciclos de sueño", "Salud",
     "Sugiere horas de acostarse o de despertar completando ciclos de sueño (90 minutos por defecto) desde una hora objetivo.",
     {"wake_time": "07:00"}, sleep_cycles),
    ("roi_calculator", "ROI y rentabilidad anual", "Finanzas",
     "Retorno de inversión en porcentaje y múltiplo, con rentabilidad anualizada (CAGR) si se indican los años.",
     {"initial": 1000, "final": 1350, "years": 3}, roi_calculator),
    ("eisenhower_matrix", "Matriz de Eisenhower", "Productividad",
     "Ordena tareas en la matriz urgente/importante: hacer, programar, delegar o eliminar, con su conteo por cuadrante.",
     {"tasks": [{"title": "Entregar informe", "urgent": True, "important": True},
                {"title": "Planificar el trimestre", "urgent": False, "important": True}]}, eisenhower_matrix),
    ("unit_price_compare", "Precio por unidad: el mejor", "Finanzas",
     "Compara productos por precio normalizado (por kg, por litro o por unidad) y declara el más barato de cada familia.",
     {"items": [{"name": "Arroz A", "price": 8.5, "quantity": 1, "unit": "kg"},
                {"name": "Arroz B", "price": 4.6, "quantity": 500, "unit": "g"}]}, unit_price_compare),
    ("race_pace", "Ritmo y tiempos de carrera", "Deporte",
     "Completa distancia, tiempo o ritmo por km que falte, predice marcas con la fórmula de Riegel y da la velocidad media.",
     {"distance_km": 10, "time": "49:30"}, race_pace),
    ("decibel_convert", "Decibelios: ganancia y suma", "Física",
     "Convierte decibelios a relación (potencia o tensión) y al revés, y suma niveles de varias fuentes no correlacionadas.",
     {"operation": "gain_to_ratio", "db": 20, "kind": "power"}, decibel_convert),
    ("interval_timer", "Cronograma de intervalos", "Productividad",
     "Arma la línea temporal de un entrenamiento por intervalos (preparación, trabajo y descanso por rondas) con su total.",
     {"rounds": 4, "work_seconds": 40, "rest_seconds": 20}, interval_timer),
    ("beaufort_wind", "Escala Beaufort del viento", "Meteorología",
     "Pasa la velocidad del viento de m/s o km/h a la fuerza Beaufort (0-12) con su descripción clásica.",
     {"speed_kmh": 50}, beaufort_wind),
    ("dew_point", "Punto de rocío", "Meteorología",
     "Estima el punto de rocío desde temperatura y humedad relativa con la fórmula de Magnus, y describe la sensación ambiental.",
     {"temperature_c": 28, "relative_humidity_percent": 70}, dew_point),
    ("earthquake_energy", "Energía de un sismo", "Ciencia",
     "Traduce la magnitud de un terremoto a energía en julios y su equivalente en TNT, con comparación frente a magnitud 6.",
     {"magnitude": 7.1}, earthquake_energy),
    ("grade_curve", "Curva de notas", "Educación",
     "Ajusta una lista de notas (0-100) sumando puntos, hasta una media objetivo o con la curva de raíz cuadrada, con antes/después.",
     {"scores": [42, 55, 61, 78, 90], "operation": "add_points", "points": 5}, grade_curve),
]
