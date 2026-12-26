from __future__ import annotations

import ast
import csv
import io
import json
import math
import re
import unicodedata
from collections import deque
from datetime import datetime
from html.parser import HTMLParser
from pathlib import Path
from typing import Any, Callable


def _string(args: dict[str, Any], key: str, *, required: bool = True, limit: int = 12000) -> str:
    value = args.get(key, "")
    if not isinstance(value, str) or len(value) > limit or (required and not value.strip()):
        raise ValueError(f"El campo '{key}' debe ser texto" + (f" no vacío de hasta {limit} caracteres." if required else f" de hasta {limit} caracteres."))
    return value.strip()


def _list(args: dict[str, Any], key: str, *, minimum: int = 1, maximum: int = 100) -> list[Any]:
    value = args.get(key)
    if not isinstance(value, list) or not minimum <= len(value) <= maximum:
        raise ValueError(f"El campo '{key}' debe ser una lista de {minimum} a {maximum} elementos.")
    return value


def _slug(value: str) -> str:
    text = unicodedata.normalize("NFKD", value).encode("ascii", "ignore").decode().lower()
    return re.sub(r"[^a-z0-9]+", "_", text).strip("_")[:64] or "item"


def game_design_document(args: dict[str, Any]) -> dict[str, Any]:
    concept = _string(args, "concept", limit=3000)
    genre = _string(args, "genre", required=False, limit=80) or "Por definir"
    platform = _string(args, "platform", required=False, limit=80) or "PC y navegador adaptable"
    engine = _string(args, "engine", required=False, limit=80) or "A elegir según el alcance"
    core_mechanic = _string(args, "core_mechanic", required=False, limit=1000) or "Definir una mecánica central fácil de entender y difícil de dominar"
    target = _string(args, "target_player", required=False, limit=300) or "Público general interesado en el género"
    scope = _string(args, "scope", required=False, limit=32) or "vertical_slice"
    if scope not in {"prototype", "vertical_slice", "indie", "large"}:
        raise ValueError("scope debe ser prototype, vertical_slice, indie o large.")
    tiers = {
        "prototype": ["bucle principal", "un escenario", "controles básicos", "reinicio"],
        "vertical_slice": ["bucle principal", "un nivel pulido", "UI/HUD", "audio base", "guardado mínimo", "pruebas de mecánicas"],
        "indie": ["varios niveles", "progresión", "opciones", "accesibilidad", "guardado", "telemetría local opcional", "plan de publicación"],
        "large": ["documento de diseño", "vertical slice", "arquitectura modular", "pipeline de contenido", "plan de producción", "QA por plataforma", "presupuesto y riesgos"],
    }
    phases = [
        {"id": "concept", "name": "Concepto y pilares", "acceptance": ["fantasía del jugador definida", "tres pilares medibles", "público y plataforma definidos"]},
        {"id": "loop", "name": "Bucle y mecánicas", "acceptance": ["acción principal repetible", "reglas y estados definidos", "condición de victoria y fallo"]},
        {"id": "prototype", "name": "Prototipo jugable", "acceptance": ["controles responsivos", "reinicio funcional", "sin errores bloqueantes conocidos"]},
        {"id": "content", "name": "Contenido y presentación", "acceptance": ["niveles legibles", "feedback visual/sonoro", "UI adaptable"]},
        {"id": "qa", "name": "QA y distribución", "acceptance": ["pruebas de mecánicas", "rendimiento medido en el motor", "exportación probada en destino"]},
    ]
    return {
        "document_type": "game_design_document",
        "title": concept[:90], "concept": concept, "genre": genre, "platform": platform,
        "engine": engine, "target_player": target, "scope": scope,
        "core_mechanic": core_mechanic,
        "design_pillars": ["Comprensión rápida", "Decisiones interesantes", "Feedback claro"],
        "core_loop": ["Observar la situación", "Elegir una acción", "Asumir consecuencias", "Recibir feedback", "Desbloquear el siguiente reto"],
        "minimum_feature_set": tiers[scope], "production_phases": phases,
        "quality_gates": ["control y cámara", "legibilidad y accesibilidad", "balance", "guardado/recuperación", "rendimiento", "exportación"],
        "risks_to_validate": ["alcance superior al tiempo disponible", "mecánica central poco diferenciada", "compatibilidad del motor y plataforma"],
        "status": "draft_requires_design_review",
    }


def game_balance_audit(args: dict[str, Any]) -> dict[str, Any]:
    values = args.get("parameters")
    if not isinstance(values, dict) or len(values) > 60:
        raise ValueError("parameters debe ser un objeto con hasta 60 parámetros numéricos.")
    parsed: dict[str, float] = {}
    for key, value in values.items():
        if not isinstance(key, str) or type(value) not in (int, float) or not math.isfinite(float(value)):
            raise ValueError("Todos los parámetros deben tener nombres y números finitos.")
        if abs(float(value)) > 1e8:
            raise ValueError("Un parámetro supera el límite numérico.")
        parsed[key] = float(value)
    findings: list[dict[str, str]] = []
    def issue(severity: str, code: str, message: str, suggestion: str) -> None:
        findings.append({"severity": severity, "code": code, "message": message, "suggestion": suggestion})
    health = parsed.get("player_health")
    damage = parsed.get("enemy_damage")
    if health is not None and health <= 0: issue("critical", "health_nonpositive", "La vida del jugador debe ser positiva.", "Usa un valor mayor que cero.")
    if health is not None and damage is not None and damage > 0:
        hits = health / damage
        if hits < 2: issue("high", "time_to_death_low", f"El jugador cae en aproximadamente {hits:.1f} impactos.", "Ajusta daño, vida, invulnerabilidad o telemetría de aviso.")
        elif hits > 30: issue("low", "time_to_death_high", f"Se necesitan aproximadamente {hits:.1f} impactos para derrotar al jugador.", "Comprueba si los encuentros conservan tensión.")
    cooldown = parsed.get("attack_cooldown")
    duration = parsed.get("attack_duration")
    if cooldown is not None and cooldown < 0: issue("critical", "negative_cooldown", "El cooldown no puede ser negativo.", "Usa cero o un intervalo positivo.")
    if duration is not None and duration < 0: issue("critical", "negative_duration", "La duración no puede ser negativa.", "Usa una duración positiva.")
    if cooldown is not None and duration is not None and cooldown > 0 and duration > cooldown * 3:
        issue("medium", "duration_exceeds_cooldown", "La acción dura mucho más que su cooldown.", "Revisa solapamientos y estados de ataque.")
    speed = parsed.get("player_speed")
    enemy_speed = parsed.get("enemy_speed")
    if speed is not None and speed <= 0: issue("high", "player_speed_nonpositive", "La velocidad del jugador no permite movimiento.", "Define una velocidad positiva.")
    if speed and enemy_speed and enemy_speed > speed * 2.5:
        issue("medium", "enemy_speed_ratio", "El enemigo es mucho más rápido que el jugador.", "Añade telegráficos, rutas de escape o límites de persecución.")
    score = max(0, 100 - sum({"critical": 35, "high": 20, "medium": 10, "low": 4}[x["severity"]] for x in findings))
    return {"score": score, "grade": "A" if score >= 90 else "B" if score >= 78 else "C" if score >= 60 else "D" if score >= 40 else "F",
            "parameters": parsed, "findings": findings, "measurement": "heuristic_design_review", "executed": False,
            "note": "Las proporciones ayudan a revisar parámetros; no sustituyen pruebas de juego con usuarios."}


def level_grid_audit(args: dict[str, Any]) -> dict[str, Any]:
    raw = _string(args, "grid", limit=5000)
    rows = [line.rstrip() for line in raw.splitlines() if line.strip()]
    if not rows or len(rows) > 50 or max(map(len, rows)) > 50:
        raise ValueError("El mapa debe medir entre 1 y 50 celdas por lado.")
    width = max(map(len, rows))
    if any(len(row) != width for row in rows): raise ValueError("El mapa debe ser rectangular.")
    allowed = set(".#SGET ")
    if any(ch not in allowed for row in rows for ch in row): raise ValueError("Usa solo . # S G E T y espacios.")
    starts = [(x, y) for y, row in enumerate(rows) for x, ch in enumerate(row) if ch == "S"]
    goals = [(x, y) for y, row in enumerate(rows) for x, ch in enumerate(row) if ch == "G"]
    if len(starts) != 1 or len(goals) != 1: raise ValueError("El mapa debe contener exactamente una S (inicio) y una G (meta).")
    start, goal = starts[0], goals[0]
    blocked = {"#"}
    queue = deque([(start, 0)]); seen = {start}; distance = None
    while queue:
        (x, y), dist = queue.popleft()
        if (x, y) == goal: distance = dist; break
        for nxt in ((x+1,y),(x-1,y),(x,y+1),(x,y-1)):
            nx, ny = nxt
            if 0 <= ny < len(rows) and 0 <= nx < width and rows[ny][nx] not in blocked and nxt not in seen:
                seen.add(nxt); queue.append((nxt, dist+1))
    return {"width": width, "height": len(rows), "start": list(start), "goal": list(goal),
            "reachable": distance is not None, "shortest_path_steps": distance,
            "visited_cells": len(seen), "collectibles": sum(row.count("T") for row in rows),
            "enemies": sum(row.count("E") for row in rows),
            "findings": [] if distance is not None else [{"severity":"critical","message":"La meta no es alcanzable desde el inicio."}],
            "legend": {"S":"inicio","G":"meta","#":"bloque",".":"suelo","E":"enemigo","T":"coleccionable"},
            "executed": False}


def dialogue_tree_audit(args: dict[str, Any]) -> dict[str, Any]:
    nodes = _list(args, "nodes", maximum=250)
    start = _string(args, "start", limit=120)
    by_id: dict[str, dict[str, Any]] = {}
    for item in nodes:
        if not isinstance(item, dict): raise ValueError("Cada nodo debe ser un objeto JSON.")
        node_id = item.get("id")
        if not isinstance(node_id, str) or not node_id.strip() or len(node_id) > 120: raise ValueError("Cada nodo necesita id de texto.")
        if node_id in by_id: raise ValueError(f"ID duplicado: {node_id}.")
        if not isinstance(item.get("text", ""), str) or len(item.get("text", "")) > 4000: raise ValueError("El texto de cada nodo debe ser texto de hasta 4000 caracteres.")
        choices = item.get("choices", [])
        if not isinstance(choices, list) or len(choices) > 30: raise ValueError("choices debe ser una lista de hasta 30 elementos.")
        by_id[node_id] = item
    if start not in by_id: raise ValueError("El nodo inicial no existe.")
    edges: dict[str, list[str]] = {}
    dangling: list[dict[str, str]] = []
    for node_id, node in by_id.items():
        edges[node_id] = []
        for choice in node.get("choices", []):
            if not isinstance(choice, dict) or not isinstance(choice.get("target"), str):
                dangling.append({"node": node_id, "target": "(inválido)"}); continue
            target = choice["target"]
            if target not in by_id: dangling.append({"node": node_id, "target": target})
            else: edges[node_id].append(target)
    reached, queue = set(), deque([start])
    while queue:
        node_id = queue.popleft()
        if node_id in reached: continue
        reached.add(node_id); queue.extend(edges.get(node_id, []))
    unreachable = sorted(set(by_id) - reached)
    endings = [key for key, node in by_id.items() if node.get("ending") is True or (not node.get("choices") and not edges.get(key))]
    findings = []
    if dangling: findings.append({"severity":"critical","code":"dangling_targets","items":dangling})
    if unreachable: findings.append({"severity":"medium","code":"unreachable_nodes","items":unreachable})
    if not endings: findings.append({"severity":"high","code":"no_ending","message":"No existe un final alcanzable."})
    return {"node_count":len(nodes),"reachable_count":len(reached),"unreachable":unreachable,
            "dangling_targets":dangling,"endings":endings,"findings":findings,"valid":not dangling and not unreachable and bool(endings)}


class _A11yParser(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True); self.findings: list[dict[str,str]]=[]
        self.lang=False; self.viewport=False; self.h1=0; self.inputs=[]; self.labels=set(); self.buttons=0; self.links=0
    def handle_starttag(self, tag: str, attrs) -> None:
        a=dict(attrs)
        if tag == "html": self.lang=bool(a.get("lang"))
        if tag == "meta" and str(a.get("name", "")).lower()=="viewport": self.viewport=True
        if tag == "h1": self.h1+=1
        if tag == "label" and a.get("for"): self.labels.add(a["for"])
        if tag in {"input","select","textarea"} and a.get("type")!="hidden": self.inputs.append(a)
        if tag == "img" and not ("alt" in a): self.findings.append({"code":"img_missing_alt","severity":"high","message":"Imagen sin atributo alt."})
        if tag == "button":
            self.buttons+=1
            if not a.get("aria-label") and a.get("type") not in {"submit","button","reset"}:
                self.findings.append({"code":"button_unnamed","severity":"medium","message":"Botón sin texto/aria-label detectable por parser."})
        if tag == "a":
            self.links+=1
            if a.get("target")=="_blank" and "noopener" not in str(a.get("rel", "")):
                self.findings.append({"code":"external_target_noopener","severity":"medium","message":"Enlace target=_blank sin rel=noopener."})


def web_accessibility_audit(args: dict[str, Any]) -> dict[str, Any]:
    html = _string(args, "html", limit=100000)
    parser = _A11yParser(); parser.feed(html)
    if not parser.lang: parser.findings.append({"code":"html_lang_missing","severity":"medium","message":"Falta lang en <html>."})
    if not parser.viewport: parser.findings.append({"code":"viewport_missing","severity":"medium","message":"Falta meta viewport."})
    if parser.h1 == 0: parser.findings.append({"code":"h1_missing","severity":"medium","message":"No se encontró un encabezado h1."})
    elif parser.h1 > 1: parser.findings.append({"code":"multiple_h1","severity":"low","message":"Se encontraron varios h1; revisa la jerarquía."})
    for item in parser.inputs:
        ident=item.get("id")
        if not item.get("aria-label") and (not ident or ident not in parser.labels):
            parser.findings.append({"code":"input_without_label","severity":"high","message":"Campo de formulario sin label asociado detectado."})
    penalty={"high":12,"medium":6,"low":2}
    score=max(0,100-sum(penalty[x["severity"]] for x in parser.findings))
    return {"score":score,"grade":"A" if score>=90 else "B" if score>=78 else "C" if score>=60 else "D",
            "findings":parser.findings,"counts":{"inputs":len(parser.inputs),"buttons":parser.buttons,"links":parser.links,"h1":parser.h1},
            "executed":False,"limitations":["Auditoría estática; no sustituye pruebas con lector de pantalla, teclado ni auditoría WCAG completa."]}


def frontend_quality_audit(args: dict[str, Any]) -> dict[str, Any]:
    html = _string(args, "html", required=False, limit=120000)
    css = _string(args, "css", required=False, limit=120000)
    js = _string(args, "javascript", required=False, limit=120000)
    if not any((html, css, js)): raise ValueError("Proporciona html, css o javascript.")
    findings=[]
    if html:
        if "<!doctype html" not in html.lower(): findings.append({"severity":"medium","code":"doctype_missing","message":"Falta DOCTYPE HTML5."})
        if "<meta charset" not in html.lower(): findings.append({"severity":"medium","code":"charset_missing","message":"Falta declaración de codificación."})
        if "<meta name=\"viewport\"" not in html.lower() and "name='viewport'" not in html.lower(): findings.append({"severity":"medium","code":"viewport_missing","message":"Falta meta viewport responsive."})
    if css:
        if css.count("{") != css.count("}"): findings.append({"severity":"high","code":"css_brace_mismatch","message":"Las llaves CSS no están equilibradas."})
        if re.search(r"!important\s*!important", css, re.I): findings.append({"severity":"low","code":"duplicate_important","message":"Hay !important duplicados."})
    if js:
        for pattern, code, message in [
            (r"\beval\s*\(","dynamic_eval","Se detectó eval()."),
            (r"\bdocument\.write\s*\(","document_write","Se detectó document.write()."),
            (r"\binnerHTML\s*=", "innerhtml_assignment", "Revisa si innerHTML recibe contenido no confiable."),
        ]:
            if re.search(pattern, js): findings.append({"severity":"high" if code!="innerhtml_assignment" else "medium","code":code,"message":message})
    return {"findings":findings,"file_parts_checked":[name for name,value in (("html",html),("css",css),("javascript",js)) if value],
            "executed":False,"score":max(0,100-sum({"high":20,"medium":8,"low":3}[x["severity"]] for x in findings))}


def api_contract_audit(args: dict[str, Any]) -> dict[str, Any]:
    spec=args.get("spec")
    if not isinstance(spec,dict) or len(spec)>100: raise ValueError("spec debe ser un objeto OpenAPI JSON válido y acotado.")
    version=str(spec.get("openapi", ""))
    if not version.startswith("3."): raise ValueError("Se requiere OpenAPI 3.x.")
    paths=spec.get("paths")
    if not isinstance(paths,dict) or not paths or len(paths)>300: raise ValueError("paths debe contener entre 1 y 300 rutas.")
    findings=[]; operations=0
    for path,methods in paths.items():
        if not isinstance(path,str) or not path.startswith("/") or not isinstance(methods,dict):
            findings.append({"severity":"high","path":str(path)[:160],"message":"Ruta o estructura inválida."}); continue
        for method,op in methods.items():
            if method.lower() not in {"get","post","put","patch","delete","options","head","trace"}: continue
            operations+=1
            if not isinstance(op,dict): findings.append({"severity":"high","path":path,"method":method,"message":"Operación debe ser objeto."}); continue
            if not isinstance(op.get("responses"),dict) or not op.get("responses"):
                findings.append({"severity":"high","path":path,"method":method,"message":"Operación sin responses."})
            if not op.get("operationId"): findings.append({"severity":"low","path":path,"method":method,"message":"Falta operationId."})
            if method.lower() in {"post","put","patch"} and "requestBody" not in op:
                findings.append({"severity":"low","path":path,"method":method,"message":"Método mutante sin requestBody declarado."})
    security=spec.get("security")
    return {"openapi":version,"paths":len(paths),"operations":operations,"findings":findings,
            "global_security_declared":isinstance(security,list) and bool(security),
            "note":"Auditoría estructural parcial; no valida todas las referencias, esquemas ni autorización efectiva.","executed":False}


def dependency_health_audit(args: dict[str, Any]) -> dict[str, Any]:
    raw=_string(args,"requirements",limit=60000)
    rows=[]; seen={}; findings=[]
    for number,line in enumerate(raw.splitlines(),1):
        value=line.strip()
        if not value or value.startswith(("#","-r ","--index-url","--extra-index-url")): continue
        if value.startswith(("git+","http://","https://","file:")):
            findings.append({"severity":"high","line":number,"code":"external_or_local_source","item":value[:180]}); continue
        name=re.split(r"[<>=!~;\[]",value,maxsplit=1)[0].strip()
        if not name: continue
        key=re.sub(r"[-_.]+","-",name).lower()
        if key in seen: findings.append({"severity":"medium","line":number,"code":"duplicate_dependency","item":name,"first_line":seen[key]})
        seen[key]=number
        if not re.search(r"(==|~=|>=|<=|>|<)",value): findings.append({"severity":"low","line":number,"code":"unbounded_version","item":name})
        if "*" in value: findings.append({"severity":"medium","line":number,"code":"wildcard_version","item":name})
    return {"dependencies":len(seen),"findings":findings,"executed":False,
            "note":"No se consultan repositorios ni se instalan paquetes; revisa compatibilidad y vulnerabilidades en un entorno controlado."}


def storyboard_builder(args: dict[str, Any]) -> dict[str, Any]:
    premise=_string(args,"premise",limit=4000)
    try: duration=max(15,min(int(args.get("duration_seconds",60)),3600)); count=max(3,min(int(args.get("scene_count",6)),40))
    except (TypeError,ValueError,OverflowError) as exc: raise ValueError("duration_seconds y scene_count deben ser enteros.") from exc
    base,remainder=divmod(duration,count)
    moods=args.get("tone","dramatic")
    if not isinstance(moods,str) or len(moods)>80: raise ValueError("tone debe ser texto breve.")
    beats=["Gancho visual","Contexto y objetivo","Primer obstáculo","Giro o revelación","Clímax","Cierre y llamada final"]
    scenes=[]
    for index in range(count):
        seconds=base+(1 if index<remainder else 0)
        scenes.append({"scene":index+1,"beat":beats[min(index,len(beats)-1)] if count<=len(beats) else f"Desarrollo {index+1}",
                       "duration_seconds":seconds,"visual":"Definir composición, acción y movimiento de cámara.",
                       "audio":"Diálogo, ambiente, música y efectos por capas.","transition":"Corte motivado por acción o ritmo."})
    return {"premise":premise,"tone":moods,"total_duration_seconds":duration,"scene_count":count,"scenes":scenes,
            "production_checklist":["guion aprobado","storyboard visual","lista de recursos","captura/animación","montaje","mezcla","subtítulos","exportación y control de calidad"],"status":"draft"}


def subtitle_srt_audit(args: dict[str, Any]) -> dict[str, Any]:
    raw=_string(args,"srt",limit=200000)
    pattern=re.compile(r"^(\d{2}):(\d{2}):(\d{2}),(\d{3}) --> (\d{2}):(\d{2}):(\d{2}),(\d{3})$")
    blocks=re.split(r"\n\s*\n",raw.replace("\r\n","\n").replace("\r","\n").strip())
    findings=[]; cues=[]; previous_end=-1
    def ms(parts):
        h,m,s,msv=map(int,parts); return (((h*60)+m)*60+s)*1000+msv
    for i,block in enumerate(blocks,1):
        lines=block.splitlines()
        if len(lines)<3: findings.append({"cue":i,"severity":"high","code":"incomplete_cue"}); continue
        timestamp=lines[1].strip()
        match=pattern.match(timestamp)
        if not match: findings.append({"cue":i,"severity":"high","code":"invalid_timestamp"}); continue
        start=ms(match.groups()[:4]); end=ms(match.groups()[4:])
        if end<=start: findings.append({"cue":i,"severity":"high","code":"nonpositive_duration"})
        if start<previous_end: findings.append({"cue":i,"severity":"medium","code":"overlap_or_out_of_order"})
        previous_end=max(previous_end,end)
        text=" ".join(lines[2:]).strip()
        if len(text)>84: findings.append({"cue":i,"severity":"low","code":"long_line","characters":len(text)})
        cues.append({"cue":i,"start_ms":start,"end_ms":end,"duration_ms":end-start,"characters":len(text)})
    return {"cue_count":len(cues),"valid_cues":len(cues)-sum(1 for f in findings if f["severity"]=="high"),
            "findings":findings,"cues":cues[:120],"executed":False}


def creative_asset_manifest(args: dict[str, Any]) -> dict[str, Any]:
    items=_list(args,"assets",maximum=500)
    findings=[]; seen=set(); normalized=[]; total=0
    allowed={"image","audio","video","font","document","3d","other"}
    for item in items:
        if not isinstance(item,dict): raise ValueError("Cada asset debe ser objeto.")
        name=item.get("name"); kind=item.get("kind","other"); size=item.get("size_bytes",0)
        if not isinstance(name,str) or not name or len(name)>240: raise ValueError("Cada asset necesita un nombre válido.")
        path=name.replace("\\","/")
        if path.startswith("/") or any(part in {"..",""} for part in path.split("/")) or re.match(r"^[A-Za-z]:",path):
            findings.append({"severity":"critical","code":"unsafe_asset_path","name":name}); continue
        if kind not in allowed or type(size) is not int or size<0 or size>2_000_000_000: raise ValueError("Tipo o tamaño de asset no válido.")
        folded=path.casefold()
        if folded in seen: findings.append({"severity":"high","code":"duplicate_filename","name":name})
        seen.add(folded); total+=size
        normalized.append({"name":path,"kind":kind,"size_bytes":size,"license":str(item.get("license","unknown"))[:120]})
    return {"asset_count":len(normalized),"total_size_bytes":total,"assets":normalized,"findings":findings,
            "missing_license_count":sum(1 for item in normalized if item["license"]=="unknown"),"executed":False}


def project_test_plan(args: dict[str, Any]) -> dict[str, Any]:
    features=_list(args,"features",maximum=80)
    if any(not isinstance(x,str) or not x.strip() or len(x)>240 for x in features): raise ValueError("Cada feature debe ser texto breve.")
    platform=_string(args,"platform",required=False,limit=80) or "multi-plataforma"
    cases=[]
    for i,feature in enumerate(features,1):
        cases.append({"id":f"T{i:03d}","feature":feature,"tests":["camino normal","entrada límite","entrada inválida","recuperación tras error"],
                      "acceptance":f"La función '{feature}' cumple el comportamiento especificado en {platform}.","priority":"high" if re.search(r"(login|pago|guardado|seguridad|export|import|datos)",feature,re.I) else "normal"})
    cases.extend([
        {"id":"SYS-001","feature":"integración del sistema","tests":["arranque limpio","apagado","migración de datos","regresión"],"acceptance":"El sistema conserva datos y recupera su estado sin errores bloqueantes.","priority":"high"},
        {"id":"SEC-001","feature":"seguridad","tests":["permisos insuficientes","ruta fuera del sandbox","archivo malformado","prompt injection"],"acceptance":"Ninguna entrada no confiable amplía permisos ni elude validaciones.","priority":"high"},
    ])
    return {"platform":platform,"test_case_count":len(cases),"test_cases":cases,"coverage_targets":{"critical":0.95,"core":0.85,"overall":0.75},"note":"Las metas son objetivos de proyecto, no cobertura medida."}


def contrast_audit(args: dict[str, Any]) -> dict[str, Any]:
    pairs=_list(args,"pairs",maximum=100)
    def rgb(value):
        if not isinstance(value,str) or not re.fullmatch(r"#[0-9a-fA-F]{6}",value): raise ValueError("Los colores deben usar #RRGGBB.")
        return [int(value[i:i+2],16)/255 for i in (1,3,5)]
    def lum(color):
        channels=[v/12.92 if v<=0.04045 else ((v+0.055)/1.055)**2.4 for v in rgb(color)]
        return .2126*channels[0]+.7152*channels[1]+.0722*channels[2]
    out=[]
    for pair in pairs:
        if not isinstance(pair,dict): raise ValueError("Cada par necesita foreground y background.")
        fg,bg=pair.get("foreground"),pair.get("background")
        l1,l2=lum(fg),lum(bg); ratio=(max(l1,l2)+.05)/(min(l1,l2)+.05)
        out.append({"foreground":fg,"background":bg,"ratio":round(ratio,2),"wcag_aa_normal":ratio>=4.5,"wcag_aa_large":ratio>=3,"wcag_aaa_normal":ratio>=7})
    return {"pairs":out,"passed_normal_text":sum(x["wcag_aa_normal"] for x in out),"total":len(out),"method":"WCAG relative luminance contrast ratio"}


def localization_audit(args: dict[str, Any]) -> dict[str, Any]:
    translations=args.get("translations")
    base=args.get("base_locale")
    if not isinstance(translations,dict) or not 2<=len(translations)<=20 or not isinstance(base,str) or base not in translations:
        raise ValueError("translations debe contener 2-20 idiomas e incluir base_locale.")
    base_map=translations[base]
    if not isinstance(base_map,dict) or not base_map: raise ValueError("El idioma base debe contener claves.")
    base_keys=set(base_map); report={}; findings=[]
    for locale,values in translations.items():
        if not isinstance(locale,str) or not re.fullmatch(r"[a-z]{2}(?:-[A-Z]{2})?",locale) or not isinstance(values,dict):
            raise ValueError("Idioma o mapa de traducción inválido.")
        keys=set(values); missing=sorted(base_keys-keys); extra=sorted(keys-base_keys)
        report[locale]={"translated":len(base_keys & keys),"missing":missing,"extra":extra,"coverage":round(len(base_keys & keys)/len(base_keys),3)}
        if missing: findings.append({"locale":locale,"code":"missing_keys","keys":missing[:80]})
        for key,value in values.items():
            if not isinstance(value,str): findings.append({"locale":locale,"key":key,"code":"non_text_value"}); continue
            if key in base_map and isinstance(base_map[key],str):
                base_vars=set(re.findall(r"\{([A-Za-z_][A-Za-z0-9_]*)\}",base_map[key]))
                vars_here=set(re.findall(r"\{([A-Za-z_][A-Za-z0-9_]*)\}",value))
                if base_vars!=vars_here: findings.append({"locale":locale,"key":key,"code":"placeholder_mismatch","expected":sorted(base_vars),"actual":sorted(vars_here)})
    return {"base_locale":base,"locales":report,"findings":findings,"valid":not findings}


def scope_estimator(args: dict[str, Any]) -> dict[str, Any]:
    tasks=_list(args,"tasks",maximum=80)
    parsed=[]; total=0; ids=set()
    for i,item in enumerate(tasks,1):
        if isinstance(item,str): item={"name":item}
        if not isinstance(item,dict) or not isinstance(item.get("name"),str) or not item["name"].strip(): raise ValueError("Cada tarea debe tener un nombre.")
        task_id=str(item.get("id",f"T{i:02d}"))
        if task_id in ids: raise ValueError("IDs de tarea duplicados.")
        ids.add(task_id)
        try: effort=max(1,min(int(item.get("effort",3)),13))
        except (ValueError,TypeError,OverflowError) as exc: raise ValueError("effort debe ser entero de 1 a 13.") from exc
        deps=item.get("depends_on",[])
        if not isinstance(deps,list) or any(not isinstance(x,str) for x in deps): raise ValueError("depends_on debe ser lista de IDs.")
        total+=effort; parsed.append({"id":task_id,"name":item["name"][:180],"effort_points":effort,"depends_on":deps})
    for item in parsed:
        invalid=[dep for dep in item["depends_on"] if dep not in ids]
        if invalid: raise ValueError(f"Dependencias inexistentes en {item['id']}: {invalid}.")
    return {"tasks":parsed,"total_effort_points":total,"rough_person_days":round(total*0.5,1),
            "estimate_note":"Estimación inicial en puntos; no es duración garantizada. Ajusta con datos históricos del equipo.","validated_dependencies":True}


def security_headers_audit(args: dict[str, Any]) -> dict[str, Any]:
    headers=args.get("headers")
    if not isinstance(headers,dict) or len(headers)>100: raise ValueError("headers debe ser un objeto de hasta 100 cabeceras.")
    normalized={str(k).lower():str(v)[:1000] for k,v in headers.items()}
    recommendations={
        "content-security-policy":"Define una CSP ajustada a los scripts, estilos, imágenes y conexiones que realmente usa la aplicación.",
        "x-content-type-options":"Configura nosniff.",
        "referrer-policy":"Usa una política de referrer restrictiva.",
        "permissions-policy":"Deshabilita APIs del navegador que la aplicación no necesita.",
        "strict-transport-security":"Activa HSTS solo cuando todo el dominio opere exclusivamente sobre HTTPS.",
        "frame-ancestors":"Incluye frame-ancestors en CSP para controlar la incrustación.",
    }
    missing=[{"header":name,"recommendation":tip} for name,tip in recommendations.items() if name not in normalized and not (name=="frame-ancestors" and "content-security-policy" in normalized and "frame-ancestors" in normalized["content-security-policy"].lower())]
    return {"present":sorted(normalized),"missing_or_unverified":missing,"note":"La herramienta solo revisa el mapa suministrado; no consulta el servidor."}


def code_review_static(args: dict[str, Any]) -> dict[str, Any]:
    language=_string(args,"language",required=False,limit=20).lower() or "python"
    code=_string(args,"code",limit=100000)
    findings=[]
    if language=="python":
        try: tree=ast.parse(code)
        except SyntaxError as exc: return {"valid_syntax":False,"syntax_error":{"line":exc.lineno,"message":exc.msg},"findings":[]}
        for node in ast.walk(tree):
            if isinstance(node,ast.Call):
                if isinstance(node.func,ast.Name) and node.func.id in {"eval","exec"}:
                    findings.append({"severity":"high","code":"dynamic_execution","line":node.lineno,"message":f"Uso de {node.func.id}()."})
                if isinstance(node.func,ast.Attribute) and node.func.attr=="system" and isinstance(node.func.value,ast.Name) and node.func.value.id=="os":
                    findings.append({"severity":"high","code":"os_system","line":node.lineno,"message":"Uso de os.system; evita shell libre."})
                if isinstance(node.func,ast.Attribute) and node.func.attr=="run":
                    if any(isinstance(k,ast.keyword) and k.arg=="shell" and isinstance(k.value,ast.Constant) and k.value.value is True for k in node.keywords):
                        findings.append({"severity":"high","code":"shell_true","line":node.lineno,"message":"subprocess con shell=True."})
            if isinstance(node,ast.ExceptHandler) and node.type is None:
                findings.append({"severity":"low","code":"bare_except","line":node.lineno,"message":"Except sin tipo puede ocultar errores."})
            if isinstance(node,ast.ImportFrom) and any(alias.name=="*" for alias in node.names):
                findings.append({"severity":"low","code":"star_import","line":node.lineno,"message":"Importación wildcard dificulta auditar dependencias."})
        return {"language":"python","valid_syntax":True,"findings":findings,"executed":False}
    if language in {"javascript","js","typescript","ts"}:
        for pattern,code_id,severity,msg in [(r"\beval\s*\(","eval","high","Uso de eval()."),(r"\bdocument\.write\s*\(","document_write","high","Uso de document.write()."),(r"\binnerHTML\s*=","innerhtml","medium","Revisa si innerHTML recibe contenido no confiable."),(r"new\s+Function\s*\(","function_constructor","high","Constructor dinámico Function().")]:
            for match in re.finditer(pattern,code): findings.append({"severity":severity,"code":code_id,"line":code.count("\n",0,match.start())+1,"message":msg})
        return {"language":"javascript","findings":findings,"executed":False,"note":"Auditoría heurística, no un analizador completo de TypeScript."}
    raise ValueError("language debe ser python, javascript o typescript.")


def build_creator_skills(skill_type: type) -> list[Any]:
    skills = [
        skill_type("game_design_document", "Diseñador de videojuegos / GDD", "GAME STUDIO", "Convierte una idea en un documento de diseño: género, plataforma, bucle, mecánicas, fases y criterios de aceptación.", '{"concept":"Aventura 2D sobre un robot que repara una estación","genre":"metroidvania","platform":"PC","engine":"Godot 4","scope":"vertical_slice"}', game_design_document),
        skill_type("game_balance_audit", "Auditor de balance de juego", "GAME STUDIO", "Revisa vida, daño, velocidad, cooldowns y proporciones comunes; señala valores extremos.", '{"parameters":{"player_health":100,"enemy_damage":20,"player_speed":260,"enemy_speed":90,"attack_cooldown":0.4,"attack_duration":0.2}}', game_balance_audit),
        skill_type("level_grid_audit", "Validador de mapas por cuadrícula", "GAME STUDIO", "Comprueba si una meta G puede alcanzarse desde S en un mapa de bloques #, suelo ., enemigos E y objetos T.", r'{"grid":"########\n#S..E..#\n#..##..#\n#....G.#\n########"}', level_grid_audit),
        skill_type("dialogue_tree_audit", "Auditor de diálogos ramificados", "GAME STUDIO", "Detecta opciones rotas, nodos inaccesibles y ausencia de finales en árboles de diálogo o novelas visuales.", '{"start":"intro","nodes":[{"id":"intro","text":"Hola","choices":[{"label":"Ir","target":"end"}]},{"id":"end","text":"Fin","choices":[],"ending":true}]}', dialogue_tree_audit),
        skill_type("web_accessibility_audit", "Auditor de accesibilidad web", "APP & WEB STUDIO", "Revisa alt, etiquetas de formularios, h1, lang, viewport y enlaces; auditoría estática WCAG inicial.", '{"html":"<!doctype html><html lang=\\"es\\"><head><meta name=\\"viewport\\" content=\\"width=device-width,initial-scale=1\\"></head><body><h1>Inicio</h1><img src=\\"a.png\\" alt=\\"Logo\\"></body></html>"}', web_accessibility_audit),
        skill_type("frontend_quality_audit", "Auditor de calidad frontend", "APP & WEB STUDIO", "Inspecciona HTML, CSS y JavaScript para detectar errores estructurales y patrones potencialmente inseguros sin ejecutarlos.", '{"html":"<!doctype html><html><head><meta charset=\\"utf-8\\"><meta name=\\"viewport\\" content=\\"width=device-width\\"></head></html>","css":"body { color: white; }","javascript":"const x = 1;"}', frontend_quality_audit),
        skill_type("api_contract_audit", "Auditor de contratos OpenAPI", "APP & WEB STUDIO", "Revisa una especificación OpenAPI 3.x: respuestas, operationId, rutas y requestBody.", '{"spec":{"openapi":"3.0.3","paths":{"/health":{"get":{"operationId":"health","responses":{"200":{"description":"OK"}}}}}}}', api_contract_audit),
        skill_type("dependency_health_audit", "Auditor de dependencias", "APP & WEB STUDIO", "Analiza requirements.txt o una lista de paquetes: versiones abiertas, duplicados y fuentes locales/remotas.", r'{"requirements":"fastapi==0.115.0\nuvicorn>=0.30\nrequests"}', dependency_health_audit),
        skill_type("storyboard_builder", "Constructor de storyboard", "CREATIVE STUDIO", "Divide una premisa en escenas con duración, intención visual, audio y transición.", '{"premise":"Un inventor descubre un mensaje oculto en una vieja consola.","duration_seconds":60,"scene_count":6,"tone":"misterio"}', storyboard_builder),
        skill_type("subtitle_srt_audit", "Validador de subtítulos SRT", "CREATIVE STUDIO", "Comprueba tiempos, orden, solapamientos, duración y líneas excesivamente largas en archivos SRT.", '{"srt":"1\\n00:00:00,000 --> 00:00:02,000\\nHola\\n\\n2\\n00:00:02,100 --> 00:00:04,000\\nBienvenido"}', subtitle_srt_audit),
        skill_type("creative_asset_manifest", "Organizador de recursos creativos", "CREATIVE STUDIO", "Normaliza un inventario de imágenes, audio, video, fuentes y modelos 3D; detecta rutas peligrosas y duplicados.", '{"assets":[{"name":"sprites/player.png","kind":"image","size_bytes":84000,"license":"own"},{"name":"audio/theme.wav","kind":"audio","size_bytes":1200000,"license":"CC-BY"}]}', creative_asset_manifest),
        skill_type("project_test_plan", "Generador de plan de pruebas", "Producción", "Convierte características en casos de prueba con bordes, errores, recuperación y objetivos de cobertura.", '{"features":["inicio de sesión","guardado de partida","exportación"],"platform":"Windows"}', project_test_plan),
        skill_type("contrast_audit", "Comprobador de contraste WCAG", "APP & WEB STUDIO", "Calcula la relación de contraste de pares de colores y compara AA/AAA.", '{"pairs":[{"foreground":"#FFFFFF","background":"#101521"},{"foreground":"#777777","background":"#FFFFFF"}]}', contrast_audit),
        skill_type("localization_audit", "Auditor de traducciones", "APP & WEB STUDIO", "Compara claves entre idiomas y detecta traducciones faltantes y placeholders diferentes.", '{"base_locale":"es","translations":{"es":{"hello":"Hola {name}"},"en":{"hello":"Hello {name}"}}}', localization_audit),
        skill_type("scope_estimator", "Estimador de alcance y esfuerzo", "PROJECT COMMAND", "Organiza tareas en puntos de esfuerzo y valida referencias de dependencias sin prometer fechas exactas.", '{"tasks":[{"id":"A","name":"Diseño","effort":3},{"id":"B","name":"Prototipo","effort":5,"depends_on":["A"]}]}', scope_estimator),
        skill_type("security_headers_audit", "Auditor de cabeceras web", "Seguridad", "Compara cabeceras HTTP suministradas con un conjunto de controles recomendados.", '{"headers":{"content-security-policy":"default-src \\\"self\\\"","x-content-type-options":"nosniff"}}', security_headers_audit),
        skill_type("code_review_static", "Revisión estática de código", "Desarrollo", "Busca patrones de ejecución dinámica, shell, excepciones silenciosas y sinks de HTML sin ejecutar el código.", '{"language":"python","code":"def f(x):\\n    try: return eval(x)\\n    except: return None"}', code_review_static),
        skill_type("game_save_schema_audit", "Auditor de partidas guardadas", "GAME STUDIO", "Revisa el diseño de un esquema de guardado, campos obligatorios, tipos y versión sin abrir saves reales.", '{"version":1,"schema":{"schema_version":"integer","player_id":"string","level":"integer","inventory":"array"},"required":["schema_version","level"]}', game_save_schema_audit),
        skill_type("game_wave_balance_audit", "Analizador de oleadas y dificultad", "GAME STUDIO", "Calcula un índice heurístico de amenaza por oleada y detecta picos o caídas bruscas.", '{"waves":[{"name":"Inicio","enemies":[{"count":3,"hp":10,"damage":2}]},{"name":"Jefe","enemies":[{"count":1,"hp":120,"damage":18}]}]}', game_wave_balance_audit),
        skill_type("game_input_action_audit", "Auditor de controles del juego", "GAME STUDIO", "Comprueba acciones obligatorias, controles faltantes y teclas asignadas a varias acciones.", '{"actions":{"move_left":["A","ArrowLeft"],"move_right":["D","ArrowRight"],"confirm":"Enter","pause":"P"},"required":["move_left","move_right","confirm","pause"]}', game_input_action_audit),
        skill_type("html_form_security_audit", "Auditor de seguridad de formularios", "APP & WEB STUDIO", "Detecta formularios sensibles enviados por GET, posibles marcadores CSRF ausentes y destinos externos.", r'{"html":"<form method=\"post\"><input type=\"hidden\" name=\"csrf_token\"><input type=\"password\" autocomplete=\"current-password\"></form>"}', html_form_security_audit),
        skill_type("sql_schema_audit", "Auditor de esquema SQL", "APP & WEB STUDIO", "Inspecciona CREATE TABLE, índices, claves y operaciones DDL destructivas sin conectarse a una base de datos.", '{"sql":"CREATE TABLE users (id INTEGER PRIMARY KEY, name TEXT); CREATE INDEX idx_users_name ON users(name);"}', sql_schema_audit),
        skill_type("audio_cue_sheet_builder", "Constructor de hoja de cues de audio", "CREATIVE STUDIO", "Ordena efectos, música y diálogos en una línea de tiempo y detecta solapamientos o recursos sin asignar.", '{"cues":[{"id":"MUSIC01","start_seconds":0,"duration_seconds":30,"kind":"music","asset":"theme.wav"},{"id":"SFX01","start_seconds":2,"duration_seconds":1.2,"kind":"sfx"}]}', audio_cue_sheet_builder),
        skill_type("shot_list_builder", "Constructor de lista de planos", "CREATIVE STUDIO", "Transforma escenas y beats en una shot list con encuadre, movimiento, audio y duración.", '{"scenes":[{"name":"Entrada","beats":[{"description":"Plano general de la estación","framing":"Gran plano general","camera":"Dolly lento","duration_seconds":5},{"description":"Primer plano del panel","framing":"Primer plano","duration_seconds":3}]}]}', shot_list_builder),
        skill_type("export_preflight_audit", "Auditor previo a exportación", "Producción", "Comprueba rutas, duplicados, licencias, extensiones ejecutables y tamaño total usando un manifiesto de archivos.", '{"files":[{"path":"game/index.html","size_bytes":12000,"license":"own"},{"path":"assets/hero.png","size_bytes":80000,"license":"CC-BY"}]}', export_preflight_audit),
        skill_type("configuration_secret_audit", "Detector de secretos en configuración", "Seguridad", "Busca patrones de API keys, contraseñas y claves privadas; oculta valores y no almacena el contenido.", r'{"content":"API_KEY=REPLACE_WITH_SECRET_VALUE\npassword=example-password-value"}', configuration_secret_audit),
    ]
    skills.extend([
        skill_type("game_progression_curve_audit", "Auditor de progresión y curvas", "GAME STUDIO", "Revisa progresión de XP, niveles, recompensas y picos de dificultad; propone dónde suavizar el avance.", '{"levels":[{"level":1,"xp_required":0,"reward":10},{"level":2,"xp_required":100,"reward":20},{"level":3,"xp_required":250,"reward":30}]}', game_progression_curve_audit),
        skill_type("game_achievement_audit", "Auditor de logros y trofeos", "GAME STUDIO", "Comprueba IDs duplicados, requisitos inexistentes, ciclos de desbloqueo y logros imposibles.", '{"achievements":[{"id":"first_win","name":"Primera victoria","requires":[]},{"id":"veteran","name":"Veterano","requires":["first_win"]}]}', game_achievement_audit),
        skill_type("game_dialogue_localization_audit", "Auditor de diálogos multilingües", "GAME STUDIO", "Compara claves y variables de diálogos entre idiomas para detectar textos sin traducir o placeholders incompatibles.", '{"locales":{"es":{"intro":"Hola {player}","bye":"Adiós"},"en":{"intro":"Hello {player}","bye":"Goodbye"}}}', game_dialogue_localization_audit),
        skill_type("api_route_security_matrix", "Matriz de seguridad de API", "APP & WEB STUDIO", "Genera una matriz de rutas, métodos, autenticación, CSRF y rate limits; señala endpoints sensibles sin protección declarada.", '{"routes":[{"path":"/profile","method":"GET","auth":true},{"path":"/transfer","method":"POST","auth":true,"csrf":true,"rate_limit":true}]}', api_route_security_matrix),
        skill_type("environment_config_audit", "Auditor de configuración de entorno", "APP & WEB STUDIO", "Compara claves requeridas y presentes, detecta valores placeholder y busca secretos sin mostrar sus valores.", '{"required_keys":["DATABASE_URL","APP_SECRET"],"provided_keys":["DATABASE_URL"],"env_text":"APP_SECRET=CHANGE_ME"}', environment_config_audit),
        skill_type("json_schema_diff_audit", "Comparador de esquemas JSON", "APP & WEB STUDIO", "Compara dos versiones de un esquema de campos e identifica cambios potencialmente incompatibles.", '{"old_schema":{"id":"string","name":"string"},"new_schema":{"id":"string","name":"string","active":"boolean"}}', json_schema_diff_audit),
        skill_type("test_case_matrix_builder", "Generador de matriz de pruebas", "APP & WEB STUDIO", "Convierte funciones y reglas en pruebas positivas, negativas, límites y recuperación con prioridad y resultado esperado.", '{"features":[{"name":"login","rules":["bloquear contraseña incorrecta","limitar intentos"]},{"name":"save","rules":["guardar progreso"]}]}', test_case_matrix_builder),
        skill_type("video_timeline_audit", "Auditor de línea de tiempo de video", "CREATIVE STUDIO", "Revisa clips por pista, duraciones, huecos, solapamientos y orden de montaje sin abrir archivos multimedia.", '{"clips":[{"id":"A","track":"V1","start":0,"duration":5},{"id":"B","track":"V1","start":5,"duration":4},{"id":"M","track":"A1","start":0,"duration":9}]}', video_timeline_audit),
        skill_type("audio_mix_loudness_audit", "Auditor de mezcla y sonoridad", "CREATIVE STUDIO", "Evalúa LUFS integrados, true peak y margen dinámico frente a un destino de publicación configurable.", '{"integrated_lufs":-16,"true_peak_dbtp":-1.2,"target_lufs":-16,"max_true_peak_dbtp":-1}', audio_mix_loudness_audit),
        skill_type("media_delivery_audit", "Validador de entrega multimedia", "CREATIVE STUDIO", "Compara resolución, FPS, códec, audio y formato del archivo con el perfil de entrega elegido.", '{"target":{"width":1920,"height":1080,"fps":30,"video_codec":"h264","audio_codec":"aac","container":"mp4"},"actual":{"width":1920,"height":1080,"fps":30,"video_codec":"h264","audio_codec":"aac","container":"mp4"}}', media_delivery_audit),
        skill_type("creative_rights_manifest_audit", "Auditor de derechos y licencias creativas", "CREATIVE STUDIO", "Comprueba que cada recurso tenga fuente, licencia, atribución y permisos registrados; no determina legalmente si una licencia es válida.", '{"assets":[{"name":"music/theme.wav","source":"own","license":"own","attribution":"","commercial_use":true,"modification_allowed":true}]}', creative_rights_manifest_audit),
        skill_type("data_quality_audit", "Auditor de calidad de datos", "Datos", "Detecta valores vacíos, duplicados, tipos inconsistentes y campos incompletos en tablas JSON pequeñas.", '{"rows":[{"id":1,"name":"Ana","score":18},{"id":2,"name":"Luis","score":17}],"key":"id","required_fields":["id","name","score"]}', data_quality_audit),
    ])
    return skills


def game_save_schema_audit(args: dict[str, Any]) -> dict[str, Any]:
    """Review a JSON-like game-save schema without loading or executing a save file."""
    schema = args.get("schema")
    if not isinstance(schema, dict) or len(schema) > 80:
        raise ValueError("schema debe ser un objeto con hasta 80 campos.")
    required = args.get("required", [])
    if not isinstance(required, list) or len(required) > 80 or any(not isinstance(x, str) for x in required):
        raise ValueError("required debe ser una lista de nombres de campos.")
    version = args.get("version", 1)
    if type(version) is not int or not 1 <= version <= 1_000_000:
        raise ValueError("version debe ser un entero positivo.")
    findings: list[dict[str, str]] = []
    for name, spec in schema.items():
        if not isinstance(name, str) or not re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]{0,63}", name):
            findings.append({"severity": "high", "code": "invalid_field_name", "field": str(name)[:80]})
        if not isinstance(spec, str) or spec not in {"string", "integer", "number", "boolean", "object", "array", "timestamp"}:
            findings.append({"severity": "medium", "code": "unknown_field_type", "field": str(name)[:80]})
    missing = sorted(set(required) - set(schema))
    for name in missing:
        findings.append({"severity": "high", "code": "required_field_missing", "field": name[:80]})
    if "schema_version" not in schema:
        findings.append({"severity": "medium", "code": "version_field_missing", "field": "schema_version"})
    if "player_id" not in schema:
        findings.append({"severity": "low", "code": "player_identity_missing", "field": "player_id"})
    return {"version": version, "field_count": len(schema), "required_fields": required,
            "missing_required": missing, "findings": findings,
            "score": max(0, 100 - sum(18 if x["severity"] == "high" else 8 if x["severity"] == "medium" else 3 for x in findings)),
            "executed": False, "note": "Revisión de diseño; no carga, modifica ni prueba archivos de guardado reales."}


def game_wave_balance_audit(args: dict[str, Any]) -> dict[str, Any]:
    waves = _list(args, "waves", maximum=100)
    rows = []
    findings = []
    for index, wave in enumerate(waves, 1):
        if not isinstance(wave, dict):
            raise ValueError("Cada oleada debe ser un objeto JSON.")
        enemies = wave.get("enemies", [])
        if not isinstance(enemies, list) or len(enemies) > 100:
            raise ValueError("enemies debe ser una lista de hasta 100 tipos por oleada.")
        total = 0.0
        for enemy in enemies:
            if not isinstance(enemy, dict):
                raise ValueError("Cada enemigo debe ser un objeto.")
            count, hp, damage = enemy.get("count", 1), enemy.get("hp", 10), enemy.get("damage", 1)
            if any(type(v) not in (int, float) or not math.isfinite(float(v)) or v < 0 or v > 1_000_000 for v in (count, hp, damage)):
                raise ValueError("count, hp y damage deben ser números finitos entre 0 y 1 000 000.")
            total += float(count) * (float(hp) * 0.35 + float(damage) * 2.0)
        if total == 0:
            findings.append({"wave": index, "severity": "low", "code": "empty_wave", "message": "Oleada sin amenaza configurada."})
        rows.append({"wave": index, "name": str(wave.get("name", f"Oleada {index}"))[:80],
                     "enemy_types": len(enemies), "threat_index": round(total, 2)})
    for previous, current in zip(rows, rows[1:]):
        if previous["threat_index"] > 0 and current["threat_index"] > previous["threat_index"] * 3:
            findings.append({"wave": current["wave"], "severity": "high", "code": "difficulty_spike",
                             "message": "La amenaza supera tres veces la oleada anterior."})
        elif previous["threat_index"] > 0 and current["threat_index"] < previous["threat_index"] * 0.25:
            findings.append({"wave": current["wave"], "severity": "medium", "code": "difficulty_drop",
                             "message": "La dificultad cae por debajo de una cuarta parte de la oleada anterior."})
    return {"waves": rows, "wave_count": len(rows), "threat_total": round(sum(x["threat_index"] for x in rows), 2),
            "findings": findings, "executed": False, "measurement": "heuristic_threat_index"}


def game_input_action_audit(args: dict[str, Any]) -> dict[str, Any]:
    actions = args.get("actions")
    required = args.get("required", ["move_left", "move_right", "confirm", "pause"])
    if not isinstance(actions, dict) or len(actions) > 100:
        raise ValueError("actions debe ser un objeto de hasta 100 acciones.")
    if not isinstance(required, list) or len(required) > 100 or any(not isinstance(x, str) for x in required):
        raise ValueError("required debe ser una lista de nombres de acciones.")
    normalized: dict[str, list[str]] = {}
    for action, bindings in actions.items():
        if not isinstance(action, str) or not action.strip() or len(action) > 80:
            raise ValueError("Nombre de acción no válido.")
        if isinstance(bindings, str): bindings = [bindings]
        if not isinstance(bindings, list) or len(bindings) > 20 or any(not isinstance(x, str) or not x.strip() for x in bindings):
            raise ValueError(f"Los controles de '{action}' deben ser texto o lista de textos.")
        normalized[action] = [str(x).strip()[:50] for x in bindings]
    missing = sorted(set(required) - set(normalized))
    reverse: dict[str, list[str]] = {}
    for action, bindings in normalized.items():
        for binding in bindings:
            reverse.setdefault(binding.casefold(), []).append(action)
    collisions = [{"binding": key, "actions": sorted(value)} for key, value in reverse.items() if len(value) > 1]
    findings = ([{"severity": "high", "code": "required_action_missing", "action": x} for x in missing]
                + [{"severity": "medium", "code": "binding_collision", **x} for x in collisions])
    return {"actions": normalized, "missing_required": missing, "binding_collisions": collisions,
            "findings": findings, "score": max(0, 100 - 18 * len(missing) - 8 * len(collisions)), "executed": False}


def html_form_security_audit(args: dict[str, Any]) -> dict[str, Any]:
    html = _string(args, "html", limit=100_000)
    forms = re.findall(r"<form\b([^>]*)>(.*?)</form\s*>", html, re.I | re.S)
    findings = []
    for index, (attrs, body) in enumerate(forms, 1):
        method = re.search(r"\bmethod\s*=\s*['\"]?([a-z]+)", attrs, re.I)
        action = re.search(r"\baction\s*=\s*['\"]([^'\"]*)['\"]", attrs, re.I)
        verb = method.group(1).lower() if method else "get"
        if verb == "get" and re.search(r"type\s*=\s*['\"]?password|name\s*=\s*['\"]?(?:password|token|secret)", body, re.I):
            findings.append({"form": index, "severity": "critical", "code": "sensitive_form_get", "message": "El formulario parece contener datos sensibles y usa GET."})
        if verb in {"post", "put", "patch", "delete"} and not re.search(r"csrf|xsrf|authenticity_token", body, re.I):
            findings.append({"form": index, "severity": "medium", "code": "csrf_marker_missing", "message": "No se detectó un marcador CSRF; confirma protección en el servidor."})
        if action and re.match(r"https?://", action.group(1), re.I):
            findings.append({"form": index, "severity": "medium", "code": "external_form_action", "message": "El formulario envía datos a una URL externa."})
        for match in re.finditer(r"<input\b([^>]*)>", body, re.I):
            attrs_input = match.group(1)
            if re.search(r"type\s*=\s*['\"]?password", attrs_input, re.I) and not re.search(r"autocomplete\s*=\s*['\"]?(?:current-password|new-password)", attrs_input, re.I):
                findings.append({"form": index, "severity": "low", "code": "password_autocomplete_unspecified", "message": "Campo de contraseña sin autocomplete explícito."})
    if not forms:
        findings.append({"severity": "info", "code": "no_forms_found", "message": "No se detectaron formularios HTML."})
    return {"forms_checked": len(forms), "findings": findings,
            "score": max(0, 100 - sum({"critical": 35, "high": 20, "medium": 10, "low": 4, "info": 0}[x["severity"]] for x in findings)),
            "executed": False, "limitations": ["Auditoría estática heurística; comprueba controles CSRF y autorización en el backend."]}


def sql_schema_audit(args: dict[str, Any]) -> dict[str, Any]:
    sql = _string(args, "sql", limit=100_000)
    lower = sql.lower()
    tables = re.findall(r"create\s+table\s+(?:if\s+not\s+exists\s+)?[`\"\[]?([a-z0-9_]+)", lower)
    indexes = re.findall(r"create\s+(?:unique\s+)?index\s+(?:if\s+not\s+exists\s+)?[`\"\[]?([a-z0-9_]+)", lower)
    findings = []
    if re.search(r"\bdrop\s+(?:table|database|schema)\b", lower):
        findings.append({"severity": "critical", "code": "destructive_ddl", "message": "El script contiene una instrucción DROP."})
    if re.search(r"\btruncate\s+table\b", lower):
        findings.append({"severity": "high", "code": "truncate_table", "message": "El script contiene TRUNCATE TABLE."})
    if not tables:
        findings.append({"severity": "medium", "code": "no_table_definition", "message": "No se detectó CREATE TABLE."})
    primary_keys = len(re.findall(r"\bprimary\s+key\b", lower))
    foreign_keys = len(re.findall(r"\bforeign\s+key\b", lower))
    if tables and primary_keys < len(tables):
        findings.append({"severity": "medium", "code": "primary_key_coverage", "message": "Hay menos declaraciones PRIMARY KEY que tablas."})
    if len(tables) >= 3 and not indexes:
        findings.append({"severity": "low", "code": "index_review", "message": "Varias tablas y ningún índice declarado; revisa consultas frecuentes."})
    return {"tables": sorted(set(tables)), "table_count": len(set(tables)), "index_names": sorted(set(indexes)),
            "primary_key_declarations": primary_keys, "foreign_key_declarations": foreign_keys,
            "findings": findings, "executed": False,
            "limitations": ["No conecta a una base de datos ni valida dialecto o planes de consulta."]}


def audio_cue_sheet_builder(args: dict[str, Any]) -> dict[str, Any]:
    cues = _list(args, "cues", maximum=300)
    normalized = []
    findings = []
    for index, cue in enumerate(cues, 1):
        if not isinstance(cue, dict): raise ValueError("Cada cue debe ser un objeto.")
        start, duration = cue.get("start_seconds"), cue.get("duration_seconds")
        if type(start) not in (int, float) or type(duration) not in (int, float) or not math.isfinite(float(start)) or not math.isfinite(float(duration)) or start < 0 or duration <= 0 or start > 86400 or duration > 86400:
            raise ValueError("start_seconds y duration_seconds deben ser valores positivos y acotados.")
        end = float(start) + float(duration)
        normalized.append({"id": str(cue.get("id", f"C{index:03d}"))[:40], "start_seconds": round(float(start), 3),
                           "end_seconds": round(end, 3), "duration_seconds": round(float(duration), 3),
                           "kind": str(cue.get("kind", "sfx"))[:30], "asset": str(cue.get("asset", "POR DEFINIR"))[:160],
                           "description": str(cue.get("description", ""))[:300]})
    normalized.sort(key=lambda x: (x["start_seconds"], x["id"]))
    for previous, current in zip(normalized, normalized[1:]):
        if current["start_seconds"] < previous["end_seconds"]:
            findings.append({"severity": "info", "code": "cue_overlap", "first": previous["id"], "second": current["id"], "message": "Los cues se solapan; confirma que sea intencional."})
    missing = [x["id"] for x in normalized if x["asset"] == "POR DEFINIR"]
    if missing: findings.append({"severity": "medium", "code": "asset_not_assigned", "cues": missing})
    return {"cues": normalized, "cue_count": len(normalized), "timeline_seconds": max((x["end_seconds"] for x in normalized), default=0),
            "findings": findings, "executed": False}


def shot_list_builder(args: dict[str, Any]) -> dict[str, Any]:
    scenes = _list(args, "scenes", maximum=100)
    shots = []
    for scene_index, scene in enumerate(scenes, 1):
        if not isinstance(scene, dict): raise ValueError("Cada escena debe ser un objeto.")
        scene_name = str(scene.get("name", f"Escena {scene_index}"))[:100]
        beats = scene.get("beats", [])
        if not isinstance(beats, list) or len(beats) > 30: raise ValueError("beats debe ser una lista de hasta 30 planos.")
        for shot_index, beat in enumerate(beats, 1):
            if isinstance(beat, str): beat = {"description": beat}
            if not isinstance(beat, dict): raise ValueError("Cada beat debe ser texto u objeto.")
            duration = beat.get("duration_seconds", 4)
            if type(duration) not in (int, float) or not math.isfinite(float(duration)) or not 0 < duration <= 600:
                raise ValueError("duration_seconds debe ser mayor que cero y menor o igual a 600.")
            shots.append({"shot_id": f"S{scene_index:02d}-P{shot_index:02d}", "scene": scene_name,
                          "description": str(beat.get("description", "Plano por definir"))[:400],
                          "framing": str(beat.get("framing", "Plano medio"))[:60],
                          "camera": str(beat.get("camera", "Fija"))[:80],
                          "audio": str(beat.get("audio", "Ambiente"))[:120],
                          "duration_seconds": float(duration)})
    total = round(sum(item["duration_seconds"] for item in shots), 2)
    return {"shot_count": len(shots), "duration_seconds": total, "shots": shots,
            "executed": False, "note": "Lista de producción, no material de vídeo renderizado."}


def export_preflight_audit(args: dict[str, Any]) -> dict[str, Any]:
    files = _list(args, "files", maximum=500)
    total = 0
    findings = []
    seen = set()
    blocked = {".exe", ".dll", ".bat", ".cmd", ".ps1", ".sh", ".scr", ".com", ".msi"}
    for item in files:
        if not isinstance(item, dict): raise ValueError("Cada archivo debe ser un objeto.")
        path = item.get("path")
        size = item.get("size_bytes", 0)
        if not isinstance(path, str) or len(path) > 500 or path.startswith(("/", "\\")) or ".." in Path(path).parts:
            findings.append({"severity": "critical", "code": "unsafe_path", "path": str(path)[:120]}); continue
        if type(size) is not int or size < 0 or size > 2_000_000_000: raise ValueError("size_bytes debe ser un entero entre 0 y 2 GB.")
        total += size
        normalized = path.replace("\\", "/").casefold()
        if normalized in seen: findings.append({"severity": "high", "code": "duplicate_path", "path": path[:160]})
        seen.add(normalized)
        if Path(path).suffix.lower() in blocked: findings.append({"severity": "high", "code": "executable_in_export", "path": path[:160]})
        if not str(item.get("license", "")).strip(): findings.append({"severity": "medium", "code": "license_missing", "path": path[:160]})
    if total > 500_000_000: findings.append({"severity": "medium", "code": "large_export", "message": "El paquete supera 500 MB."})
    return {"files_checked": len(files), "total_bytes": total, "findings": findings,
            "score": max(0, 100 - sum({"critical": 35, "high": 18, "medium": 7}[x["severity"]] for x in findings)),
            "executed": False, "note": "Preflight basado en el manifiesto aportado; no abre ni ejecuta archivos."}


def configuration_secret_audit(args: dict[str, Any]) -> dict[str, Any]:
    content = _string(args, "content", limit=100_000)
    findings = []
    patterns = [
        (r"(?i)(api[_-]?key|secret|token|password|passwd|private[_-]?key)\s*[:=]\s*['\"]?([A-Za-z0-9_./+=-]{8,})", "possible_secret"),
        (r"-----BEGIN (?:RSA |EC |OPENSSH )?PRIVATE KEY-----", "private_key_block"),
        (r"(?i)\bAKIA[0-9A-Z]{16}\b", "cloud_access_key_pattern"),
    ]
    for pattern, code in patterns:
        for match in re.finditer(pattern, content):
            start = max(0, match.start() - 50)
            findings.append({"severity": "critical" if code != "possible_secret" else "high", "code": code,
                             "line": content.count("\n", 0, match.start()) + 1,
                             "snippet": content[start:match.start()].replace("\n", " ")[:80] + " [valor oculto]"})
            if len(findings) >= 100: break
        if len(findings) >= 100: break
    return {"findings": findings, "finding_count": len(findings),
            "status": "review_required" if findings else "no_pattern_detected",
            "executed": False, "note": "Escaneo heurístico: puede producir falsos positivos y no garantiza detectar todos los secretos."}


def game_progression_curve_audit(args: dict[str, Any]) -> dict[str, Any]:
    """Audit level progression values without simulating or executing the game."""
    levels = _list(args, "levels", maximum=200)
    parsed = []
    findings: list[dict[str, Any]] = []
    for index, item in enumerate(levels, 1):
        if not isinstance(item, dict):
            raise ValueError("Cada nivel debe ser un objeto JSON.")
        level = item.get("level", index)
        xp = item.get("xp_required")
        reward = item.get("reward", 0)
        if type(level) is not int or level < 1 or level > 100000:
            raise ValueError("level debe ser un entero positivo.")
        if any(type(value) not in (int, float) or not math.isfinite(float(value)) or value < 0 or value > 1e12 for value in (xp, reward)):
            raise ValueError("xp_required y reward deben ser números finitos no negativos.")
        parsed.append({"level": level, "xp_required": float(xp), "reward": float(reward)})
    parsed.sort(key=lambda row: row["level"])
    if len({row["level"] for row in parsed}) != len(parsed):
        findings.append({"severity": "high", "code": "duplicate_level", "message": "Hay números de nivel duplicados."})
    for previous, current in zip(parsed, parsed[1:]):
        if current["xp_required"] <= previous["xp_required"]:
            findings.append({"severity": "high", "code": "xp_not_increasing", "level": current["level"], "message": "La experiencia requerida no aumenta entre niveles."})
        if previous["xp_required"] > 0 and current["xp_required"] / previous["xp_required"] > 4:
            findings.append({"severity": "medium", "code": "xp_spike", "level": current["level"], "message": "El siguiente nivel requiere más de cuatro veces la experiencia anterior."})
        if previous["reward"] > 0 and current["reward"] / previous["reward"] > 5:
            findings.append({"severity": "low", "code": "reward_spike", "level": current["level"], "message": "La recompensa aumenta más de cinco veces."})
    return {"levels_checked": len(parsed), "progression": parsed, "findings": findings,
            "score": max(0, 100 - sum(22 if x["severity"] == "high" else 10 if x["severity"] == "medium" else 4 for x in findings)),
            "measurement": "static_progression_heuristic", "executed": False}


def game_achievement_audit(args: dict[str, Any]) -> dict[str, Any]:
    achievements = _list(args, "achievements", maximum=500)
    by_id: dict[str, dict[str, Any]] = {}
    findings: list[dict[str, Any]] = []
    duplicates: list[str] = []
    for item in achievements:
        if not isinstance(item, dict):
            raise ValueError("Cada logro debe ser un objeto JSON.")
        aid = item.get("id")
        if not isinstance(aid, str) or not re.fullmatch(r"[A-Za-z0-9_.-]{1,80}", aid):
            raise ValueError("Cada logro necesita un id alfanumérico de hasta 80 caracteres.")
        if aid in by_id:
            duplicates.append(aid)
        by_id[aid] = item
        requires = item.get("requires", [])
        if not isinstance(requires, list) or len(requires) > 100 or any(not isinstance(x, str) for x in requires):
            raise ValueError("requires debe ser una lista de IDs.")
    for aid in duplicates:
        findings.append({"severity": "high", "code": "duplicate_id", "achievement": aid})
    graph: dict[str, list[str]] = {}
    for aid, item in by_id.items():
        dependencies = item.get("requires", [])
        graph[aid] = dependencies
        for dep in dependencies:
            if dep not in by_id:
                findings.append({"severity": "high", "code": "missing_prerequisite", "achievement": aid, "dependency": dep})
    visiting: set[str] = set(); visited: set[str] = set(); cycle_nodes: set[str] = set()
    def visit(node: str, stack: list[str]) -> None:
        if node in visiting:
            if node in stack:
                cycle_nodes.update(stack[stack.index(node):])
            return
        if node in visited:
            return
        visiting.add(node)
        for dep in graph.get(node, []):
            if dep in graph:
                visit(dep, stack + [dep])
        visiting.remove(node); visited.add(node)
    for aid in graph:
        visit(aid, [aid])
    for aid in sorted(cycle_nodes):
        findings.append({"severity": "critical", "code": "prerequisite_cycle", "achievement": aid})
    return {"achievement_count": len(achievements), "unique_ids": len(by_id), "findings": findings,
            "score": max(0, 100 - sum(35 if x["severity"] == "critical" else 18 if x["severity"] == "high" else 5 for x in findings)),
            "executed": False}


def game_dialogue_localization_audit(args: dict[str, Any]) -> dict[str, Any]:
    locales = args.get("locales")
    if not isinstance(locales, dict) or not 1 <= len(locales) <= 30:
        raise ValueError("locales debe contener entre 1 y 30 idiomas.")
    normalized: dict[str, dict[str, str]] = {}
    for locale, entries in locales.items():
        if not isinstance(locale, str) or not re.fullmatch(r"[A-Za-z]{2,3}(?:[-_][A-Za-z0-9]{2,8})?", locale):
            raise ValueError("Código de idioma no válido.")
        if not isinstance(entries, dict) or len(entries) > 10000:
            raise ValueError("Cada idioma debe ser un objeto de hasta 10 000 cadenas.")
        if any(not isinstance(k, str) or not isinstance(v, str) or len(v) > 5000 for k, v in entries.items()):
            raise ValueError("Las claves y los textos traducidos deben ser cadenas limitadas.")
        normalized[locale] = entries
    base_name = args.get("base_locale", next(iter(normalized)))
    if base_name not in normalized:
        raise ValueError("base_locale no está incluido en locales.")
    base = normalized[base_name]
    expected_keys = set(base)
    findings = []
    for locale, entries in normalized.items():
        missing = sorted(expected_keys - set(entries))[:200]
        extra = sorted(set(entries) - expected_keys)[:200]
        if missing: findings.append({"locale": locale, "severity": "high", "code": "missing_keys", "keys": missing})
        if extra: findings.append({"locale": locale, "severity": "low", "code": "extra_keys", "keys": extra})
        for key in sorted(expected_keys & set(entries)):
            base_vars = sorted(re.findall(r"\{([A-Za-z_][A-Za-z0-9_]*)\}", base[key]))
            vars_here = sorted(re.findall(r"\{([A-Za-z_][A-Za-z0-9_]*)\}", entries[key]))
            if base_vars != vars_here:
                findings.append({"locale": locale, "key": key, "severity": "medium", "code": "placeholder_mismatch", "expected": base_vars, "actual": vars_here})
    return {"base_locale": base_name, "locale_count": len(normalized), "base_key_count": len(expected_keys),
            "findings": findings[:500], "finding_count": len(findings), "executed": False}


def api_route_security_matrix(args: dict[str, Any]) -> dict[str, Any]:
    routes = _list(args, "routes", maximum=500)
    findings = []; rows = []; seen = set()
    sensitive_words = ("admin", "delete", "remove", "payment", "transfer", "token", "secret", "upload", "user", "account", "password")
    for item in routes:
        if not isinstance(item, dict):
            raise ValueError("Cada ruta debe ser un objeto JSON.")
        path, method = item.get("path"), item.get("method", "GET")
        if not isinstance(path, str) or not path.startswith("/") or len(path) > 300:
            raise ValueError("path debe ser una ruta local que comience con /.")
        if not isinstance(method, str) or method.upper() not in {"GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS", "HEAD"}:
            raise ValueError("method HTTP no reconocido.")
        method = method.upper(); identity = (method, path)
        if identity in seen: findings.append({"severity": "medium", "code": "duplicate_route", "path": path, "method": method})
        seen.add(identity)
        auth = item.get("auth", False); csrf = item.get("csrf", False); rate = item.get("rate_limit", False)
        if any(type(flag) is not bool for flag in (auth, csrf, rate)):
            raise ValueError("auth, csrf y rate_limit deben ser booleanos estrictos.")
        sensitive = any(word in path.lower() for word in sensitive_words) or method in {"POST", "PUT", "PATCH", "DELETE"}
        if sensitive and not auth:
            findings.append({"severity": "high", "code": "sensitive_route_without_auth", "path": path, "method": method})
        if method in {"POST", "PUT", "PATCH", "DELETE"} and not csrf:
            findings.append({"severity": "medium", "code": "csrf_not_declared", "path": path, "method": method})
        if sensitive and not rate:
            findings.append({"severity": "low", "code": "rate_limit_not_declared", "path": path, "method": method})
        rows.append({"path": path, "method": method, "auth": auth, "csrf": csrf, "rate_limit": rate})
    weights = {"high": 22, "medium": 10, "low": 4}
    return {"route_count": len(rows), "routes": rows, "findings": findings,
            "score": max(0, 100 - sum(weights[x["severity"]] for x in findings)),
            "executed": False, "note": "Matriz declarativa; confirma autenticación, autorización y CSRF en ejecución."}


def environment_config_audit(args: dict[str, Any]) -> dict[str, Any]:
    required = args.get("required_keys", [])
    present = args.get("provided_keys", [])
    env_text = args.get("env_text", "")
    if not isinstance(required, list) or len(required) > 300 or any(not isinstance(x, str) or not re.fullmatch(r"[A-Z][A-Z0-9_]{0,79}", x) for x in required):
        raise ValueError("required_keys debe ser una lista de nombres ENV en mayúsculas.")
    if not isinstance(present, list) or len(present) > 300 or any(not isinstance(x, str) for x in present):
        raise ValueError("provided_keys debe ser una lista de nombres de variables.")
    if not isinstance(env_text, str) or len(env_text) > 100_000:
        raise ValueError("env_text debe ser texto de hasta 100 KB.")
    names = set(present)
    for line in env_text.splitlines():
        match = re.match(r"\s*(?:export\s+)?([A-Z][A-Z0-9_]*)\s*=", line)
        if match:
            names.add(match.group(1))
    missing = sorted(set(required) - names)
    placeholders = []
    for line_no, line in enumerate(env_text.splitlines(), 1):
        if "=" not in line: continue
        key, value = line.split("=", 1); value = value.strip().strip("\"'")
        if re.search(r"CHANGE_ME|REPLACE_ME|TODO|YOUR[_ -]?|EXAMPLE|CHANGEME|<.*>\s*$", value, re.I):
            placeholders.append({"line": line_no, "key": key.strip()[:80], "code": "placeholder_value"})
    secret_scan = configuration_secret_audit({"content": env_text}) if env_text.strip() else {"findings": [], "secret_count": 0}
    # Never return raw values or the full secret scanner payload.
    return {"required_count": len(set(required)), "present_count": len(names), "missing_keys": missing,
            "placeholder_findings": placeholders, "secret_findings": [{"line": x.get("line"), "type": x.get("type"), "severity": x.get("severity")} for x in secret_scan.get("findings", [])],
            "score": max(0, 100 - 16 * len(missing) - 8 * len(placeholders) - 20 * int(secret_scan.get("finding_count", 0))),
            "values_disclosed": False, "executed": False}


def json_schema_diff_audit(args: dict[str, Any]) -> dict[str, Any]:
    old = args.get("old_schema"); new = args.get("new_schema")
    if not isinstance(old, dict) or not isinstance(new, dict) or len(old) > 500 or len(new) > 500:
        raise ValueError("old_schema y new_schema deben ser objetos de hasta 500 campos.")
    def normalize(value: Any) -> tuple[str, bool]:
        if isinstance(value, str): return value, False
        if isinstance(value, dict):
            field_type = value.get("type", "any")
            optional = value.get("optional", False)
            if not isinstance(field_type, str) or type(optional) is not bool: raise ValueError("Especificación de campo no válida.")
            return field_type, optional
        raise ValueError("Cada campo debe ser un tipo de texto o un objeto type/optional.")
    prev = {str(k): normalize(v) for k,v in old.items()}; curr = {str(k): normalize(v) for k,v in new.items()}
    findings = []
    for key in sorted(set(prev) - set(curr)):
        findings.append({"severity":"high","code":"field_removed","field":key})
    for key in sorted(set(prev) & set(curr)):
        if prev[key][0] != curr[key][0]:
            findings.append({"severity":"high","code":"field_type_changed","field":key,"from":prev[key][0],"to":curr[key][0]})
        if prev[key][1] and not curr[key][1]:
            findings.append({"severity":"medium","code":"optional_became_required","field":key})
    for key in sorted(set(curr) - set(prev)):
        severity = "medium" if not curr[key][1] else "info"
        findings.append({"severity":severity,"code":"field_added","field":key})
    return {"old_field_count":len(prev),"new_field_count":len(curr),"findings":findings,
            "breaking_change_count":sum(x["severity"]=="high" for x in findings),"executed":False}


def test_case_matrix_builder(args: dict[str, Any]) -> dict[str, Any]:
    features = _list(args, "features", maximum=100)
    cases = []
    for index, feature in enumerate(features, 1):
        if isinstance(feature, str):
            name = feature.strip(); rules = []
        elif isinstance(feature, dict):
            name = feature.get("name", f"Característica {index}"); rules = feature.get("rules", [])
        else: raise ValueError("Cada feature debe ser texto u objeto JSON.")
        if not isinstance(name, str) or not name.strip() or len(name) > 180:
            raise ValueError("El nombre de cada característica es obligatorio y limitado.")
        if not isinstance(rules, list) or len(rules) > 50 or any(not isinstance(x,str) for x in rules):
            raise ValueError("rules debe ser una lista de hasta 50 reglas.")
        normalized = [str(x)[:180] for x in rules]
        templates = [
            ("happy_path", "Flujo válido", "La operación termina correctamente con datos válidos.", "high"),
            ("invalid_input", "Entrada inválida", "Rechaza datos mal formados sin corromper el estado.", "high"),
            ("boundary", "Valores límite", "Prueba mínimo, máximo, vacío y límites cercanos.", "medium"),
            ("recovery", "Recuperación", "Interrumpe o repite la operación y comprueba que puede recuperarse.", "high"),
            ("permission", "Permisos", "Un usuario sin autorización no puede completar la acción.", "high"),
        ]
        for suffix, title, expected, priority in templates:
            cases.append({"id":f"F{index:02d}-{suffix}","feature":name,"title":title,"priority":priority,
                          "steps":[f"Preparar {name.lower()}", f"Ejecutar escenario: {title.lower()}"],
                          "expected":expected,"source_rules":normalized})
    return {"feature_count":len(features),"test_case_count":len(cases),"cases":cases[:500],
            "coverage_categories":["positive","negative","boundary","recovery","authorization"],"executed":False}


def video_timeline_audit(args: dict[str, Any]) -> dict[str, Any]:
    clips = _list(args, "clips", maximum=500)
    parsed=[]; findings=[]
    for index, item in enumerate(clips,1):
        if not isinstance(item,dict): raise ValueError("Cada clip debe ser un objeto.")
        clip_id=item.get("id",f"clip-{index}"); track=item.get("track","V1")
        start=item.get("start"); duration=item.get("duration")
        if not isinstance(clip_id,str) or not isinstance(track,str) or len(clip_id)>100 or len(track)>40: raise ValueError("id o track inválido.")
        if any(type(v) not in (int,float) or not math.isfinite(float(v)) or abs(float(v))>1e7 for v in (start,duration)) or duration<=0:
            raise ValueError("start y duration deben ser números finitos y duration positiva.")
        parsed.append({"id":clip_id,"track":track,"start":float(start),"duration":float(duration),"end":float(start)+float(duration)})
        if start < 0: findings.append({"severity":"high","code":"negative_start","clip":clip_id})
    for track in sorted({x["track"] for x in parsed}):
        rows=sorted((x for x in parsed if x["track"]==track),key=lambda x:x["start"])
        for left,right in zip(rows,rows[1:]):
            delta=right["start"]-left["end"]
            if delta < -0.001: findings.append({"severity":"high","code":"clip_overlap","track":track,"clips":[left["id"],right["id"]],"overlap_seconds":round(-delta,3)})
            elif delta > 1.0: findings.append({"severity":"low","code":"timeline_gap","track":track,"between":[left["id"],right["id"]],"gap_seconds":round(delta,3)})
    end=max((x["end"] for x in parsed),default=0.0)
    return {"clip_count":len(parsed),"track_count":len({x["track"] for x in parsed}),"duration_seconds":round(end,3),
            "clips":parsed,"findings":findings,"executed":False}


def audio_mix_loudness_audit(args: dict[str, Any]) -> dict[str, Any]:
    values = {"integrated_lufs":args.get("integrated_lufs"),"true_peak_dbtp":args.get("true_peak_dbtp"),
              "target_lufs":args.get("target_lufs",-16),"max_true_peak_dbtp":args.get("max_true_peak_dbtp",-1)}
    if any(type(v) not in (int,float) or not math.isfinite(float(v)) for v in values.values()):
        raise ValueError("Las mediciones deben ser números finitos.")
    lufs=float(values["integrated_lufs"]); peak=float(values["true_peak_dbtp"]); target=float(values["target_lufs"]); max_peak=float(values["max_true_peak_dbtp"])
    if not (-100<=lufs<=0 and -100<=peak<=20 and -40<=target<=0 and -20<=max_peak<=10):
        raise ValueError("Las mediciones están fuera de límites de audio razonables.")
    gain=target-lufs
    findings=[]
    if peak>max_peak: findings.append({"severity":"high","code":"true_peak_exceeded","excess_db":round(peak-max_peak,2)})
    if abs(gain)>6: findings.append({"severity":"medium","code":"large_loudness_correction","gain_db":round(gain,2)})
    if lufs>-8: findings.append({"severity":"medium","code":"very_loud_mix","message":"La mezcla parece extremadamente alta; confirma dinámica y clipping."})
    return {"measured_lufs":lufs,"target_lufs":target,"suggested_gain_db":round(gain,2),"true_peak_dbtp":peak,
            "max_true_peak_dbtp":max_peak,"findings":findings,"executed":False,
            "note":"Estimación sobre mediciones aportadas; la herramienta no analiza directamente la forma de onda."}


def media_delivery_audit(args: dict[str, Any]) -> dict[str, Any]:
    target=args.get("target"); actual=args.get("actual")
    if not isinstance(target,dict) or not isinstance(actual,dict): raise ValueError("target y actual deben ser objetos JSON.")
    fields=("width","height","fps","video_codec","audio_codec","container")
    findings=[]; comparison={}
    for key in fields:
        expected=target.get(key); got=actual.get(key)
        if expected is None: continue
        comparison[key]={"target":expected,"actual":got,"match":expected==got}
        if expected!=got: findings.append({"severity":"high" if key in {"width","height","video_codec","container"} else "medium","code":"delivery_mismatch","field":key,"target":expected,"actual":got})
    for data,label in ((target,"target"),(actual,"actual")):
        if "width" in data and (type(data["width"]) is not int or not 1<=data["width"]<=16384): raise ValueError(f"{label}.width inválido.")
        if "height" in data and (type(data["height"]) is not int or not 1<=data["height"]<=16384): raise ValueError(f"{label}.height inválido.")
        if "fps" in data and (type(data["fps"]) not in (int,float) or not math.isfinite(float(data["fps"])) or not 0<float(data["fps"])<=240): raise ValueError(f"{label}.fps inválido.")
    return {"comparison":comparison,"findings":findings,"matches":sum(x["match"] for x in comparison.values()),
            "fields_checked":len(comparison),"ready":not findings,"executed":False}


def creative_rights_manifest_audit(args: dict[str, Any]) -> dict[str, Any]:
    assets=_list(args,"assets",maximum=1000); findings=[]
    required=("source","license","attribution","commercial_use","modification_allowed")
    for index,item in enumerate(assets,1):
        if not isinstance(item,dict): raise ValueError("Cada recurso debe ser un objeto JSON.")
        name=item.get("name",f"recurso-{index}")
        if not isinstance(name,str) or len(name)>240: raise ValueError("name debe ser texto limitado.")
        for key in required:
            if key not in item or item[key] in (None,""):
                findings.append({"asset":name,"severity":"high" if key in {"source","license"} else "medium","code":"rights_metadata_missing","field":key})
        for key in ("commercial_use","modification_allowed"):
            if key in item and type(item[key]) is not bool: raise ValueError(f"{key} debe ser booleano.")
    return {"asset_count":len(assets),"findings":findings,"score":max(0,100-sum(20 if x["severity"]=="high" else 8 for x in findings)),
            "verified_legal_status":False,"executed":False,
            "note":"Comprueba que exista documentación; no determina derechos legales ni sustituye una revisión de licencia."}


def data_quality_audit(args: dict[str, Any]) -> dict[str, Any]:
    rows=_list(args,"rows",maximum=5000); key=args.get("key"); required=args.get("required_fields",[])
    if key is not None and (not isinstance(key,str) or len(key)>100): raise ValueError("key debe ser texto limitado.")
    if not isinstance(required,list) or len(required)>100 or any(not isinstance(x,str) for x in required): raise ValueError("required_fields debe ser una lista de nombres.")
    findings=[]; seen=set(); fields=set(); missing_count=0
    for index,row in enumerate(rows,1):
        if not isinstance(row,dict) or len(row)>200: raise ValueError("Cada fila debe ser un objeto de hasta 200 campos.")
        fields.update(str(x) for x in row)
        missing=[field for field in required if field not in row or row[field] is None or row[field]==""]
        if missing:
            missing_count+=len(missing); findings.append({"row":index,"severity":"medium","code":"required_values_missing","fields":missing[:50]})
        if key:
            value=row.get(key)
            if value is None: findings.append({"row":index,"severity":"high","code":"primary_key_missing","field":key})
            else:
                marker=json.dumps(value,ensure_ascii=False,sort_keys=True,default=str)
                if marker in seen: findings.append({"row":index,"severity":"high","code":"duplicate_key","field":key})
                seen.add(marker)
    return {"row_count":len(rows),"field_count":len(fields),"fields":sorted(fields)[:200],"missing_value_count":missing_count,
            "findings":findings[:500],"finding_count":len(findings),"executed":False}
