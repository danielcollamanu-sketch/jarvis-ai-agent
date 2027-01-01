from __future__ import annotations

import re
import sqlite3
import math
import unicodedata
import struct
import time
from contextlib import contextmanager
from typing import Iterator, Optional

from core.settings import resolve_project_path

_SECRET_ASSIGNMENT = re.compile(
    r"(?i)\b(password|passwd|pwd|passphrase|contraseña|clave de acceso|api[_ -]?key|"
    r"access[_ -]?token|refresh[_ -]?token|bearer[_ -]?token|secret|client[_ -]?secret|credential)"
    r"\b\s*[:=]\s*(?:\"[^\"]*\"|'[^']*'|[^\s,;]+)"
)
_SECRET_PHRASE = re.compile(
    r"(?i)\b(password|passwd|pwd|passphrase|contraseña|clave de acceso|api[_ -]?key|"
    r"token de acceso|credencial|credential|secret)\b"
    r"\s+(?:es|son|is|are)\s+(?:\"[^\"]*\"|'[^']*'|[^\s,;]+)"
)
_BEARER_SECRET = re.compile(r"(?i)\bBearer\s+[A-Za-z0-9._~+/-]{12,}")
_SENSITIVE_VALUE = re.compile(
    r"(?i)\b(password|passwd|pwd|passphrase|contraseña|contraseñas|clave de acceso|"
    r"api[_ -]?key|access[_ -]?token|refresh[_ -]?token|bearer[_ -]?token|token de acceso|"
    r"clave privada|private[_ -]?key|client[_ -]?secret|secret|credencial|credential)\b"
)
_PRIVATE_KEY = re.compile(
    r"-----BEGIN [A-Z ]*PRIVATE KEY-----[\s\S]*?-----END [A-Z ]*PRIVATE KEY-----"
)
_SENSITIVE_TERM = _SENSITIVE_VALUE


_STOPWORDS = frozenset({  # v47: una sola lista para toda la búsqueda local
    "para", "como", "desde", "sobre", "esto", "esta", "este", "quiero", "puedes",
    "hacer", "tengo", "tiene", "donde", "cuando", "porque", "sabes", "dime",
    "the", "and", "with", "that", "this", "have", "from", "your", "you",
})


def _fold_text(value: str) -> str:
    """v68: minúsculas sin acentos para comparar justo (música ≡ musica)."""
    decomposed = unicodedata.normalize("NFKD", str(value or ""))
    return "".join(ch for ch in decomposed if not unicodedata.combining(ch)).lower()


_STEM_CACHE: dict[str, str] = {}


def _memory_stem(word: str) -> str:
    """Mismo stemming ligero que el ranking v67 (import perezoso, sin ciclo)."""
    cached = _STEM_CACHE.get(word)
    if cached is None:
        try:
            from core.skills.registry import _stem_token
            cached = _stem_token(word)
        except Exception:
            cached = word
        _STEM_CACHE[word] = cached
    return cached


def _memory_terms(query: str) -> list[str]:
    """Términos de búsqueda: plegados, sin stopwords plegadas, únicos."""
    folded = _fold_text(query)
    terms: list[str] = []
    for tok in re.findall(r"[\w]{3,}", folded):
        if tok not in _STOPWORDS and tok not in terms:
            terms.append(tok)
    return terms


def _memory_body_index(body: str) -> tuple[str, set[str]]:
    folded = _fold_text(body)
    stems = {_memory_stem(w) for w in re.findall(r"[\w]{3,}", folded)}
    return folded, stems


def _memory_match(folded_body: str, body_stems: set[str], term: str) -> float:
    """1.0 si el stem casa exacto; 0.5 si solo substring plegado; 0 si nada."""
    if _memory_stem(term) in body_stems:
        return 1.0
    if term in folded_body:
        return 0.5
    return 0.0


# v70: sinónimos frecuentes del español hablado que el léxico no igualaba
# («carro» no encontraba «automóvil», «cobra su sueldo» no encontraba
# «le pagan», «guarda plata» no encontraba «ahorra dinero»). Grupos cerrados
# y cortos sobre palabras plegadas: un sinónimo casa al 0.55× del factor
# exacto, así que nunca desplaza a una coincidencia literal ni rescata ruido.
_SYNONYM_GROUPS: tuple[tuple[str, ...], ...] = (
    ("carro", "auto", "automovil", "coche", "vehiculo", "camioneta"),
    ("computadora", "ordenador", "computador", "portatil", "laptop"),
    ("dinero", "plata", "efectivo", "sueldo", "salario", "pago", "paga",
     "pagan", "pagar", "cobrar", "cobra", "cobran", "ingreso", "ingresos"),
    ("ahorrar", "ahorra", "ahorro", "ahorros", "guardar", "guarda", "guardando"),
    ("trabajo", "empleo", "chamba"),
    ("casa", "hogar", "vivienda", "domicilio", "residencia"),
    ("viaje", "viajar", "viajando", "paseo"),
    ("celular", "movil", "telefono"),
    ("internet", "conexion", "wifi"),
    ("gusta", "gustan", "encanta", "encantan", "prefiere", "prefieren",
     "favorito", "favorita"),
)
_SYNONYMS: dict[str, tuple[str, ...]] = {}
for _group in _SYNONYM_GROUPS:
    for _word in _group:
        _SYNONYMS[_word] = tuple(other for other in _group if other != _word)


def _memory_match_expanded(folded_body: str, body_stems: set[str], term: str) -> float:
    """Como _memory_match, pero un sinónimo del grupo vale 0.55× su factor."""
    factor = _memory_match(folded_body, body_stems, term)
    if factor >= 1.0:
        return factor
    for synonym in _SYNONYMS.get(term, ()):
        syn_factor = _memory_match(folded_body, body_stems, synonym)
        if syn_factor:
            factor = max(factor, 0.55 * syn_factor)
    return factor


def _memory_synonym_stems(terms: list[str]) -> set[str]:
    """Stems de los sinónimos de los términos, para el prefiltro de recall."""
    stems: set[str] = set()
    for term in terms:
        for synonym in _SYNONYMS.get(term, ()):
            stems.add(_memory_stem(synonym))
    return stems


class MemoryEngine:
    """Memoria SQLite thread-safe: conversaciones, preferencias, hechos y aprendizaje."""

    def __init__(self, db_path: str = "data/memory.db") -> None:
        self.db_path = resolve_project_path(db_path)
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._wal_initialized = False
        self._init_tables()

    @contextmanager
    def _connection(self) -> Iterator[sqlite3.Connection]:
        conn = sqlite3.connect(str(self.db_path), timeout=15)
        conn.row_factory = sqlite3.Row
        if not self._wal_initialized:
            conn.execute("PRAGMA journal_mode=WAL")
            self._wal_initialized = True
        conn.execute("PRAGMA busy_timeout=15000")
        conn.execute("PRAGMA foreign_keys=ON")
        try:
            yield conn
            conn.commit()
        except Exception:
            conn.rollback()
            raise
        finally:
            conn.close()

    def _init_tables(self) -> None:
        with self._connection() as conn:
            conn.executescript("""
                CREATE TABLE IF NOT EXISTS conversation_context (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    session_id TEXT NOT NULL,
                    role TEXT NOT NULL CHECK(role IN ('user','assistant','system')),
                    content TEXT NOT NULL,
                    timestamp TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ','now'))
                );
                CREATE INDEX IF NOT EXISTS idx_context_session
                    ON conversation_context(session_id, id DESC);
                CREATE TABLE IF NOT EXISTS user_preferences (
                    key TEXT PRIMARY KEY,
                    value TEXT NOT NULL,
                    updated_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ','now'))
                );
                CREATE TABLE IF NOT EXISTS error_corrections (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    contexto TEXT NOT NULL,
                    error TEXT NOT NULL,
                    correccion TEXT NOT NULL,
                    timestamp TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ','now'))
                );
                CREATE TABLE IF NOT EXISTS task_experiences (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    task TEXT NOT NULL,
                    tool TEXT NOT NULL,
                    result TEXT NOT NULL,
                    success INTEGER NOT NULL,
                    duration_ms INTEGER NOT NULL DEFAULT 0,
                    timestamp TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ','now'))
                );
                CREATE TABLE IF NOT EXISTS long_term_facts (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    fact TEXT NOT NULL,
                    source TEXT NOT NULL DEFAULT 'usuario',
                    confidence REAL NOT NULL DEFAULT 1.0,
                    created_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ','now'))
                );
                CREATE INDEX IF NOT EXISTS idx_facts_created ON long_term_facts(created_at DESC);
                CREATE TABLE IF NOT EXISTS memory_embeddings (
                    kind TEXT NOT NULL CHECK(kind IN ('fact','experience')),
                    ref_id INTEGER NOT NULL,
                    text_hash TEXT NOT NULL,
                    vector BLOB NOT NULL,
                    dim INTEGER NOT NULL,
                    created_at REAL NOT NULL,
                    PRIMARY KEY(kind,ref_id)
                );
                CREATE TABLE IF NOT EXISTS pinned_sessions (
                    profile_id TEXT NOT NULL,
                    session_id TEXT NOT NULL,
                    pinned_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ','now')),
                    PRIMARY KEY(profile_id, session_id)
                );
            """)
            columns = {row[1] for row in conn.execute("PRAGMA table_info(conversation_context)")}
            if "profile_id" not in columns:
                conn.execute("ALTER TABLE conversation_context ADD COLUMN profile_id TEXT NOT NULL DEFAULT 'default'")
            conn.execute("CREATE INDEX IF NOT EXISTS idx_context_profile_session ON conversation_context(profile_id,session_id,id DESC)")
        self.embeddings = None

    def attach_embeddings(self, service) -> None:
        """Enable optional local semantic retrieval; lexical search remains available."""
        self.embeddings = service

    def _store_embedding(self, kind: str, ref_id: int, text: str) -> None:
        service = self.embeddings
        if service is None:
            return
        try:
            vector = service.embed(text)
            if vector is None:
                return
            blob = struct.pack(f"<{len(vector)}f", *vector)
            with self._connection() as conn:
                conn.execute("""INSERT OR REPLACE INTO memory_embeddings
                    (kind,ref_id,text_hash,vector,dim,created_at) VALUES(?,?,?,?,?,?)""",
                    (kind, int(ref_id), service.hash_text(text), blob, len(vector), time.time()))
        except Exception:
            # An unavailable vector service must never break normal memory writes.
            return

    def semantic_search(self, query: str, limit: int = 8, profile_id: str = "default") -> list[dict]:
        """Hybrid lexical/vector retrieval with hash validation and bounded ranking.

        Candidate vectors are ranked in memory, then their source rows are fetched in
        batches. This avoids one SQLite query per vector candidate and refuses stale
        vectors whose source text has changed since the embedding was generated.
        """
        limit = max(1, min(int(limit), 20))
        lexical = self.search_relevant_memories(query, limit, profile_id=profile_id)
        service = self.embeddings
        if service is None or not getattr(service, "enabled", False):
            return lexical
        q_vector = service.embed(query)
        if q_vector is None:
            return lexical
        try:
            with self._connection() as conn:
                rows = conn.execute(
                    "SELECT kind,ref_id,text_hash,vector,dim FROM memory_embeddings ORDER BY created_at DESC LIMIT 1500"
                ).fetchall()
        except sqlite3.Error:
            return lexical
        ranked: list[tuple[float, str, int, str]] = []
        for row in rows:
            dim = int(row["dim"])
            blob = row["vector"]
            if dim != len(q_vector) or dim <= 0 or len(blob) != dim * 4:
                continue
            try:
                vector = list(struct.unpack(f"<{dim}f", blob))
                score = service.cosine(q_vector, vector)
            except (ValueError, struct.error, TypeError):
                continue
            if score > 0.12:
                ranked.append((score, str(row["kind"]), int(row["ref_id"]), str(row["text_hash"])))
        ranked.sort(key=lambda item: item[0], reverse=True)
        ranked = ranked[:max(24, limit * 6)]
        fact_ids = list(dict.fromkeys(ref_id for _, kind, ref_id, _ in ranked if kind == "fact"))
        experience_ids = list(dict.fromkeys(ref_id for _, kind, ref_id, _ in ranked if kind == "experience"))
        fact_rows: dict[int, sqlite3.Row] = {}
        experience_rows: dict[int, sqlite3.Row] = {}
        try:
            with self._connection() as conn:
                if fact_ids:
                    marks = ",".join("?" for _ in fact_ids)
                    fact_rows = {int(r["id"]): r for r in conn.execute(
                        f"SELECT id,fact AS text,source,confidence,created_at AS timestamp FROM long_term_facts WHERE id IN ({marks})",
                        fact_ids,
                    ).fetchall()}
                if experience_ids:
                    marks = ",".join("?" for _ in experience_ids)
                    experience_rows = {int(r["id"]): r for r in conn.execute(
                        f"SELECT id,task || ' | ' || result AS text,tool,success,timestamp FROM task_experiences WHERE id IN ({marks})",
                        experience_ids,
                    ).fetchall()}
        except sqlite3.Error:
            return lexical

        merged = list(lexical)
        seen = {(item.get("kind"), str(item.get("id", ""))) for item in lexical}
        for score, kind, ref_id, expected_hash in ranked:
            key = (kind, str(ref_id))
            if key in seen:
                continue
            row = fact_rows.get(ref_id) if kind == "fact" else experience_rows.get(ref_id)
            if row is None:
                continue
            body = str(row["text"])
            # A stale vector must never outrank the current memory content.
            if service.hash_text(body) != expected_hash:
                continue
            adjusted = float(score)
            if kind == "fact":  # v46: la similitud vectorial también envejece con el hecho
                adjusted *= 1.0 - self._age_decay(row["timestamp"])
            merged.append({"kind": kind, "id": ref_id, "text": body[:1200],
                           "score": round(adjusted, 3), "timestamp": row["timestamp"]})
            seen.add(key)
            if len(merged) >= limit * 2:
                break
        merged.sort(key=lambda item: (float(item.get("score", 0)), str(item.get("timestamp", ""))), reverse=True)
        return merged[:limit]

    @staticmethod
    def _redact_secrets(value: str) -> str:
        value = _PRIVATE_KEY.sub("[BLOQUE DE CLAVE PRIVADA OMITIDO]", value)
        value = _SECRET_ASSIGNMENT.sub(lambda match: f"{match.group(1)}=[REDACTADO]", value)
        value = _SECRET_PHRASE.sub(lambda match: f"{match.group(1)} [REDACTADO]", value)
        value = _BEARER_SECRET.sub("Bearer [REDACTADO]", value)
        return value

    @staticmethod
    def _contains_secret_reference(value: str) -> bool:
        return bool(_SENSITIVE_TERM.search(value) or _PRIVATE_KEY.search(value))

    @staticmethod
    def _validate_text(value: str, field: str, max_length: int = 12000) -> str:
        if not isinstance(value, str) or not value.strip():
            raise ValueError(f"{field} no puede estar vacío.")
        value = value.strip()
        if len(value) > max_length:
            raise ValueError(f"{field} supera el límite de {max_length} caracteres.")
        return value

    def add_message(self, session_id: str, role: str, content: str, profile_id: str = "default") -> None:
        session = self._validate_text(session_id, "session_id", 128)
        profile = self._validate_text(profile_id, "profile_id", 80)
        if role not in {"user", "assistant", "system"}:
            raise ValueError("Rol de conversación no válido.")
        text = self._redact_secrets(self._validate_text(content, "content", 12000))
        with self._connection() as conn:
            conn.execute("INSERT INTO conversation_context(session_id,role,content,profile_id) VALUES(?,?,?,?)",
                         (session, role, text, profile))

    def get_recent_context(self, session_id: str, limit: int = 12, profile_id: str = "default") -> str:
        limit = max(1, min(int(limit), 40))
        with self._connection() as conn:
            rows = conn.execute("""SELECT role,content FROM conversation_context
                WHERE session_id=? AND profile_id=? ORDER BY id DESC LIMIT ?""",
                (session_id, profile_id, limit)).fetchall()
        return "\n".join(f"{row['role'].upper()}: {row['content']}" for row in reversed(rows))

    def list_recent_messages(self, session_id: str = "default", limit: int = 20,
                             profile_id: str = "default") -> list[dict]:
        limit = max(1, min(int(limit), 100))
        with self._connection() as conn:
            rows = conn.execute("""SELECT role,content,timestamp FROM conversation_context
                WHERE session_id=? AND profile_id=? ORDER BY id DESC LIMIT ?""",
                (session_id, profile_id, limit)).fetchall()
        return [dict(row) for row in reversed(rows)]

    def list_sessions(self, limit: int = 50, profile_id: str | None = None) -> list[dict]:
        limit = max(1, min(int(limit), 100))
        with self._connection() as conn:
            if profile_id is None:
                rows = conn.execute("""SELECT session_id,profile_id,COUNT(*) AS message_count,
                    MIN(timestamp) AS started_at,MAX(timestamp) AS last_activity,
                    (SELECT content FROM conversation_context c2 WHERE c2.session_id=c1.session_id
                     AND c2.profile_id=c1.profile_id ORDER BY id DESC LIMIT 1) AS last_message,
                    EXISTS(SELECT 1 FROM pinned_sessions p WHERE p.session_id=c1.session_id
                           AND p.profile_id=c1.profile_id) AS pinned
                    FROM conversation_context c1 GROUP BY session_id,profile_id ORDER BY MAX(id) DESC LIMIT ?""",
                    (limit,)).fetchall()
            else:
                rows = conn.execute("""SELECT session_id,profile_id,COUNT(*) AS message_count,
                    MIN(timestamp) AS started_at,MAX(timestamp) AS last_activity,
                    (SELECT content FROM conversation_context c2 WHERE c2.session_id=c1.session_id
                     AND c2.profile_id=c1.profile_id ORDER BY id DESC LIMIT 1) AS last_message,
                    EXISTS(SELECT 1 FROM pinned_sessions p WHERE p.session_id=c1.session_id
                           AND p.profile_id=c1.profile_id) AS pinned
                    FROM conversation_context c1 WHERE profile_id=? GROUP BY session_id,profile_id
                    ORDER BY MAX(id) DESC LIMIT ?""", (profile_id, limit)).fetchall()
        return [{"session_id": row["session_id"], "profile_id": row["profile_id"],
                 "message_count": int(row["message_count"]), "started_at": row["started_at"],
                 "last_activity": row["last_activity"], "last_message": (row["last_message"] or "")[:240],
                 "pinned": bool(row["pinned"])}
                for row in rows]

    def delete_session(self, session_id: str, profile_id: str = "default") -> int:
        session = self._validate_text(session_id, "session_id", 128)
        with self._connection() as conn:
            cursor = conn.execute("DELETE FROM conversation_context WHERE session_id=? AND profile_id=?",
                                  (session, profile_id))
            conn.execute("DELETE FROM pinned_sessions WHERE session_id=? AND profile_id=?", (session, profile_id))
        return int(cursor.rowcount)

    def delete_profile_messages(self, profile_id: str) -> int:
        with self._connection() as conn:
            cursor = conn.execute("DELETE FROM conversation_context WHERE profile_id=?", (profile_id,))
            conn.execute("DELETE FROM pinned_sessions WHERE profile_id=?", (profile_id,))
        return int(cursor.rowcount)

    def pin_session(self, session_id: str, profile_id: str = "default", pinned: bool = True) -> bool:
        session = self._validate_text(session_id, "session_id", 128)
        profile = self._validate_text(profile_id, "profile_id", 80)
        with self._connection() as conn:
            exists = conn.execute(
                "SELECT 1 FROM conversation_context WHERE session_id=? AND profile_id=? LIMIT 1",
                (session, profile),
            ).fetchone()
            if not exists:
                return False
            if pinned:
                conn.execute("INSERT OR IGNORE INTO pinned_sessions(profile_id,session_id) VALUES(?,?)",
                             (profile, session))
            else:
                conn.execute("DELETE FROM pinned_sessions WHERE profile_id=? AND session_id=?",
                             (profile, session))
        return True

    def cleanup_sessions(self, older_than_days: int = 90) -> dict[str, int]:
        """Delete inactive sessions older than N days, preserving pinned sessions."""
        days = int(older_than_days)
        if not 1 <= days <= 3650:
            raise ValueError("La retención debe estar entre 1 y 3650 días.")
        from datetime import datetime, timedelta, timezone
        cutoff = (datetime.now(timezone.utc) - timedelta(days=days)).strftime("%Y-%m-%dT%H:%M:%fZ")
        with self._connection() as conn:
            stale = conn.execute("""SELECT session_id,profile_id,COUNT(*) AS n
                FROM conversation_context c
                GROUP BY session_id,profile_id
                HAVING MAX(timestamp) < ? AND NOT EXISTS(
                    SELECT 1 FROM pinned_sessions p WHERE p.session_id=c.session_id
                    AND p.profile_id=c.profile_id)""", (cutoff,)).fetchall()
            deleted_messages = 0
            for row in stale:
                cursor = conn.execute("DELETE FROM conversation_context WHERE session_id=? AND profile_id=?",
                                      (row["session_id"], row["profile_id"]))
                deleted_messages += int(cursor.rowcount)
        return {"deleted_sessions": len(stale), "deleted_messages": deleted_messages,
                "pinned_sessions_preserved": self._count_pinned_sessions()}

    def _count_pinned_sessions(self) -> int:
        with self._connection() as conn:
            row = conn.execute("SELECT COUNT(*) FROM pinned_sessions").fetchone()
        return int(row[0])

    def export_session(self, session_id: str, limit: int = 500, profile_id: str = "default") -> dict:
        session = self._validate_text(session_id, "session_id", 128)
        limit = max(1, min(int(limit), 1000))
        with self._connection() as conn:
            rows = conn.execute("""SELECT role,content,timestamp FROM conversation_context
                WHERE session_id=? AND profile_id=? ORDER BY id ASC LIMIT ?""",
                (session, profile_id, limit)).fetchall()
        return {"session_id": session, "profile_id": profile_id,
                "message_count": len(rows), "messages": [dict(row) for row in rows]}

    def set_preference(self, key: str, value: str) -> None:
        key = self._validate_text(key, "key", 100)
        value = self._validate_text(value, "value", 2000)
        if self._contains_secret_reference(key) or self._contains_secret_reference(value):
            raise ValueError("No guardo secretos ni credenciales como preferencias.")
        if self._redact_secrets(value) != value:
            raise ValueError("No guardo contraseñas, tokens ni claves privadas como preferencias.")
        with self._connection() as conn:
            conn.execute(
                "INSERT INTO user_preferences(key,value) VALUES(?,?) "
                "ON CONFLICT(key) DO UPDATE SET value=excluded.value, "
                "updated_at=strftime('%Y-%m-%dT%H:%M:%fZ','now')",
                (key, value),
            )

    def get_preference(self, key: str) -> Optional[str]:
        with self._connection() as conn:
            row = conn.execute("SELECT value FROM user_preferences WHERE key=?", (key,)).fetchone()
        return row["value"] if row else None

    def list_preferences(self) -> list[dict]:
        with self._connection() as conn:
            rows = conn.execute("SELECT key,value,updated_at FROM user_preferences ORDER BY key").fetchall()
        return [dict(row) for row in rows]

    @staticmethod
    def _fact_key(text: str) -> str:
        """Clave normalizada para deduplicar hechos (v46/v47)."""
        return re.sub(r"\s+", " ", text.strip().lower()).rstrip(".!?")

    def add_fact(self, fact: str, source: str = "usuario", confidence: float = 1.0) -> None:
        fact = self._validate_text(fact, "fact", 2000)
        if self._contains_secret_reference(fact) or self._redact_secrets(fact) != fact:
            raise ValueError("No guardo contraseñas, tokens ni claves privadas como recuerdos.")
        source = self._validate_text(source, "source", 80)
        try:
            confidence = float(confidence)
        except (OverflowError, TypeError, ValueError) as exc:
            raise ValueError("confidence debe ser un número finito.") from exc
        if not math.isfinite(confidence):
            raise ValueError("confidence debe ser un número finito.")
        confidence = max(0.0, min(confidence, 1.0))
        with self._connection() as conn:
            # v46/v47: deduplicación al guardar — la misma idea con otra capitalización
            # o puntuación final refuerza el hecho existente (confianza máxima y
            # recencia renovada) en vez de acumular filas repetidas.
            existing = conn.execute(
                "SELECT id, fact, confidence FROM long_term_facts "
                "WHERE LOWER(TRIM(fact)) = ? OR LOWER(RTRIM(TRIM(fact), '.!?')) = ?",
                (fact.strip().lower(), self._fact_key(fact)),
            ).fetchall()
            match = next((row for row in existing
                          if self._fact_key(str(row["fact"])) == self._fact_key(fact)), None)
            if match is not None:
                conn.execute(
                    "UPDATE long_term_facts SET confidence=?, "
                    "created_at=strftime('%Y-%m-%dT%H:%M:%fZ','now') WHERE id=?",
                    (max(float(match["confidence"]), confidence), int(match["id"])),
                )
                fact_id = int(match["id"])
            else:
                cursor = conn.execute(
                    "INSERT INTO long_term_facts(fact,source,confidence) VALUES(?,?,?)",
                    (fact, source, confidence),
                )
                fact_id = int(cursor.lastrowid)
        self._store_embedding("fact", fact_id, fact)


    def remember_explicit_message(self, message: str) -> Optional[str]:
        """Retiene solo datos cuando el usuario pide expresamente recordarlos.

        No intenta inferir datos personales de cualquier conversación. Los secretos
        detectados se rechazan y los duplicados no generan nuevas filas.
        """
        text = self._validate_text(message, "message", 12000)
        patterns = (
            r"(?is)^\s*(?:jarvis[, ]*)?(?:recuerda(?:me)?|acuérdate|acuerdate)\s+que\s+(.+?)\s*[.!?]*$",
            r"(?is)^\s*(?:jarvis[, ]*)?(?:guarda(?:lo)?|memoriza|aprende)\s+(?:en\s+memoria\s+)?(?:que\s+)?(.+?)\s*[.!?]*$",
            r"(?is)^\s*(?:please\s+)?remember\s+that\s+(.+?)\s*[.!?]*$",
            r"(?is)^\s*(?:de\s+ahora\s+en\s+adelante|a\s+partir\s+de\s+ahora)\s+(.+?)\s*[.!?]*$",
            r"(?is)^\s*(?:yo\s+)?(prefiero\s+.+?|me\s+gusta\s+que\s+.+?|quiero\s+que\s+siempre\s+.+?|me\s+resulta\s+mejor\s+.+?)\s*[.!?]*$",
        )
        captured = None
        for pattern in patterns:
            match = re.match(pattern, text)
            if match:
                captured = match.group(1).strip()
                break
        if not captured:
            return None
        fact = self._validate_text(re.sub(r"\s+", " ", captured).strip(" \t\r\n.!?;"), "recuerdo", 1800)
        if len(re.findall(r"[a-záéíóúñü]", fact, flags=re.I)) < 3:
            return None
        if re.match(r"(?i)^(prefiero|me gusta que|quiero que siempre|me resulta mejor)\b", fact):
            fact = "Preferencia del usuario: " + fact
        # Se rechaza incluso la mera referencia a credenciales: una memoria debe
        # ser útil, no almacenar fragmentos de secretos por una redacción ambigua.
        if self._contains_secret_reference(fact) or self._redact_secrets(fact) != fact:
            return None
        with self._connection() as conn:
            candidates = conn.execute(
                "SELECT id, fact FROM long_term_facts "
                "WHERE LOWER(TRIM(fact)) = ? OR LOWER(RTRIM(TRIM(fact), '.!?')) = ?",
                (fact.strip().lower(), self._fact_key(fact)),
            ).fetchall()
            if any(self._fact_key(str(row["fact"])) == self._fact_key(fact) for row in candidates):
                return fact  # v47: misma clave normalizada que add_fact
            cursor = conn.execute(
                "INSERT INTO long_term_facts(fact,source,confidence) VALUES(?,?,?)",
                (fact, "instruccion_explicita", 1.0),
            )
            fact_id = int(cursor.lastrowid)
        self._store_embedding("fact", fact_id, fact)
        return fact

    def learn_from_message(self, message: str) -> list[str]:
        """v65: aprende datos declarados en primera persona (nombre, edad, ciudad…).

        Complemento gradual de remember_explicit_message: solo patrones
        declarativos estrictos, confianza 0.6 (los hechos explícitos valen
        1.0) y con la misma red anti-secretos de add_fact. Repetir un dato
        lo refuerza vía la deduplicación por clave ya existente.
        Devuelve los hechos aprendidos (sin duplicar en la lista).
        """
        try:
            text = self._validate_text(message, "message", 12000)
        except ValueError:
            return []

        def _clean(value: str) -> str:
            value = re.sub(r"\s+", " ", value).strip(" \t\r\n.!?;:,\"'«»")
            # v69: «soy de Arequipa pero vivo en Lima» cortaba mal en «pero vivo…».
            value = re.split(r"\s+pero\b.*$", value, flags=re.I)[0]
            value = re.split(r"\s+y\s+(?:tengo|soy|vivo|trabajo|me|estudio|quiero)\b", value, flags=re.I)[0]
            return value.strip(" \t\r\n.!?;:,\"'«»")

        patterns = [
            (r"(?i)\b(?:me llamo|mi nombre es)\s+([A-ZÁÉÍÓÚÑ][\wáéíóúñü'’\- ]{1,40})", "name"),
            (r"(?i)\btengo\s+(\d{1,3})\s+años\b", "age"),
            (r"(?i)\bvivo\s+(en|cerca de)\s+([A-ZÁÉÍÓÚÑ][^.!?\n]{1,60})", "city"),
            (r"(?i)\bsoy de\s+([A-ZÁÉÍÓÚÑ][^.!?\n]{1,60})", "origin"),
            (r"(?i)\btrabajo\s+((?:como|de)\s+[^.!?\n]{1,60})", "job"),
            (r"(?i)\bmi\s+(\w+)\s+(favorit[oa])\s+es\s+([^.!?\n]{1,60})", "favorite"),
            # v69: segunda oleada declarativa acotada (mascotas, estudios,
            # gustos, familia, datos físicos…). Mismos guardas que v65:
            # primera persona, valor corto y red anti-secretos de add_fact.
            (r"(?i)\bmi\s+(perro|gato|mascota|caballo|pájaro|pez|loro)\s+se\s+llama\s+([A-ZÁÉÍÓÚÑ][\wáéíóúñü'’\-]{0,30})", "pet"),
            (r"(?i)\bmi\s+(hermano|hermana|hijo|hija|madre|padre|esposo|esposa|novio|novia|amigo|amiga|abuelo|abuela)\s+se\s+llama\s+([A-ZÁÉÍÓÚÑ][\wáéíóúñü'’\-]{0,30})", "relative_name"),
            (r"(?i)\btrabajo\s+en\s+((?:un|una|el|la|mi)\s+)?([^.!?\n]{2,60})", "job_place"),
            (r"(?i)\bestudio\s+([^.!?\n]{2,60})", "studies"),
            (r"(?i)\bsoy\s+estudiante\s+de\s+([^.!?\n]{2,60})", "student"),
            (r"(?i)\bmi\s+cumpleaños\s+es\s+(?:el\s+)?(\d{1,2}\s+de\s+[a-záéíóúñ]+)", "birthday"),
            (r"(?i)\bme\s+(gustan?|encanta|encantan)\s+(?:mucho\s+)?([^.!?\n]{2,60})", "likes"),
            (r"(?i)\bodio\s+((?:las|los|la|el|a)\s+)?([^.!?\n]{2,50})", "dislikes"),
            (r"(?i)\bmi\s+correo(?:\s+electr[oó]nico)?\s+es\s+([\w.+\-]+@[\w\-]+\.[\w.\-]+)", "email"),
            (r"(?i)\bmido\s+(\d+(?:[.,]\d{1,2})?)\s*(cent[ií]metros|cm|metros|m)?\b", "height"),
            (r"(?i)\b(?:mi peso es|peso)\s+(\d+(?:[.,]\d{1,2})?)\s*(kilos?|kg|gramos|g)?\b", "weight"),
            (r"(?i)\btengo\s+(un|una)\s+(hijo|hija|hermano|hermana|nieto|nieta|sobrino|sobrina)\s+de\s+(\d{1,3})\s+años\b", "family_age"),
            (r"(?i)\bestoy\s+(casad[oa]|solter[oa]|divorciad[oa]|viud[oa])\b", "marital"),
            (r"(?i)\bquiero\s+aprender\s+([^.!?\n]{2,50})", "learn_goal"),
        ]
        learned: list[str] = []
        for pattern, kind in patterns:
            match = re.search(pattern, text)
            if not match:
                continue
            fact = None
            try:
                if kind == "age":
                    years = int(match.group(1))
                    if 1 <= years <= 119:
                        fact = f"El usuario tiene {years} años"
                elif kind == "favorite":
                    thing, fav, value = _clean(match.group(1)), match.group(2).lower(), _clean(match.group(3))
                    if len(thing) >= 3 and len(value) >= 2:
                        fact = f"Preferencia del usuario: su {thing} {fav} es {value}"
                elif kind == "name":
                    _words = []
                    for _word in _clean(match.group(1)).split()[:3]:
                        if _word.lower().strip(".,") in {"y", "e", "con", "mi", "tengo", "soy", "vivo", "trabajo"}:
                            break
                        _words.append(_word)
                    name = " ".join(_words)
                    if len(name) >= 2 and not any(ch.isdigit() for ch in name):
                        fact = f"El usuario se llama {name}"
                elif kind == "city":
                    value = _clean(match.group(2))
                    if len(value) >= 2:
                        fact = f"El usuario vive {match.group(1).lower()} {value}"
                elif kind == "origin":
                    value = _clean(match.group(1))
                    if len(value) >= 2:
                        fact = f"El usuario es de {value}"
                elif kind == "job":
                    value = _clean(match.group(1))
                    if len(value) >= 4:
                        fact = f"El usuario trabaja {value}"
                elif kind == "pet":
                    animal, pet_name = match.group(1).lower(), _clean(match.group(2))
                    if len(pet_name) >= 2 and not any(ch.isdigit() for ch in pet_name):
                        fact = f"La mascota del usuario ({animal}) se llama {pet_name}"
                elif kind == "relative_name":
                    relative = match.group(1).lower()
                    rel_name = _clean(match.group(2))
                    article = "La" if relative.endswith("a") else "El"
                    if len(rel_name) >= 2 and not any(ch.isdigit() for ch in rel_name):
                        fact = f"{article} {relative} del usuario se llama {rel_name}"
                elif kind == "job_place":
                    value = _clean(((match.group(1) or "") + match.group(2)).strip())
                    if len(value) >= 3 and not value[0].isdigit():
                        fact = f"El usuario trabaja en {value}"
                elif kind == "studies":
                    value = _clean(match.group(1))
                    if len(value) >= 3 and not value[0].isdigit():
                        fact = f"El usuario estudia {value}"
                elif kind == "student":
                    value = _clean(match.group(1))
                    if len(value) >= 3 and not value[0].isdigit():
                        fact = f"El usuario es estudiante de {value}"
                elif kind == "birthday":
                    fact = f"El cumpleaños del usuario es el {match.group(1).lower()}"
                elif kind == "likes":
                    if text[:match.start()].rstrip().lower().endswith("no"):
                        continue  # «no me gusta…» no es un gusto declarado
                    value = _clean(match.group(2))
                    verb = match.group(1).lower()
                    if len(value) >= 3 and not value.lower().startswith("que "):
                        gusta = "gustan" if verb in {"gustan", "encantan"} else "gusta"
                        encanta = verb.startswith("encanta")
                        fact = (f"Al usuario le {gusta} mucho {value}" if encanta
                                else f"Al usuario le {gusta} {value}")
                elif kind == "dislikes":
                    article = (match.group(1) or "").strip()
                    value = _clean(match.group(2))
                    if len(value) >= 2:
                        fact = f"El usuario detesta {article + ' ' if article else ''}{value}"
                elif kind == "email":
                    value = _clean(match.group(1))
                    if "@" in value and len(value) >= 5:
                        fact = f"El correo del usuario es {value}"
                elif kind == "height":
                    metres = float(match.group(1).replace(",", "."))
                    unit = (match.group(2) or "").lower()
                    if unit in {"cm", "centímetros", "centimetros"} or (not unit and metres > 3):
                        metres = metres / 100.0
                        shown = f"{metres:.2f} m"
                    else:
                        shown = f"{metres:.2f} m"
                    if 0.4 <= metres <= 2.8:
                        fact = f"El usuario mide {shown}"
                elif kind == "weight":
                    kilos = float(match.group(1).replace(",", "."))
                    unit = (match.group(2) or "kilos").lower()
                    if unit in {"g", "gramos"}:
                        kilos = kilos / 1000.0
                        unit = "kilos"
                    if 20.0 <= kilos <= 600.0:
                        shown = f"{kilos:g}".replace(".", ",")
                        fact = f"El usuario pesa {shown} {unit}"
                elif kind == "family_age":
                    age_years = int(match.group(3))
                    if 0 <= age_years <= 119:
                        fact = (f"El usuario tiene {match.group(1)} {match.group(2).lower()} "
                                f"de {age_years} años")
                elif kind == "marital":
                    fact = f"El usuario está {match.group(1).lower()}"
                elif kind == "learn_goal":
                    value = _clean(match.group(1))
                    if len(value) >= 3 and not value[0].isdigit():
                        fact = f"El usuario quiere aprender {value}"
                if fact:
                    self.add_fact(fact, "conversacion_declarada", 0.6)
                    if fact not in learned:
                        learned.append(fact)
            except ValueError:
                continue
        return learned

    def get_facts(self, query: str = "", limit: int = 5) -> list[str]:
        limit = max(1, min(int(limit), 20))
        terms = _memory_terms(query)[:8]  # v68: plegado (antes LIKE con acentos)
        with self._connection() as conn:
            if not terms:
                rows = conn.execute(
                    "SELECT fact FROM long_term_facts ORDER BY (confidence - MIN(0.3, MAX(0.0, (julianday('now') - julianday(created_at)) * 0.001))) DESC, id DESC LIMIT ?",
                    (limit,),
                ).fetchall()
                return [row["fact"] for row in rows]
            # v68: relevancia real en Python (densidad IDF); antes mandaba solo
            # la confianza y un acierto de 1 término ganaba a uno de 5.
            rows = conn.execute(
                "SELECT id, fact, confidence, created_at FROM long_term_facts "
                "ORDER BY id DESC"
            ).fetchall()
        # v68: prefiltro por stem plegado (recall completo, como el LIKE de
        # antes, pero ciego a acentos no: «musica» encuentra «música»).
        stems = {_memory_stem(term) for term in terms} | _memory_synonym_stems(terms)
        rows = [row for row in rows
                if any(stem in _fold_text(str(row["fact"])) for stem in stems)]
        df: dict[str, int] = {term: 0 for term in terms}
        indexed = []
        for row in rows:
            folded_body, body_stems = _memory_body_index(str(row["fact"]))
            factors = {term: _memory_match_expanded(folded_body, body_stems, term) for term in terms}
            indexed.append((row, factors))
            for term, factor in factors.items():
                if factor > 0:
                    df[term] += 1
        total_rows = max(1, len(rows))
        idf = {term: math.log((total_rows + 1) / (count + 1)) + 1.0
               for term, count in df.items()}
        query_total = sum(idf[term] for term in terms) or 1.0
        scored: list[tuple[float, float, int, str]] = []
        for row, factors in indexed:
            matched = sum(idf[term] * factor for term, factor in factors.items())
            if matched <= 0:
                continue
            density = matched / query_total
            if density < 0.18:
                continue
            decayed_confidence = float(row["confidence"]) - self._age_decay(row["created_at"])
            scored.append((density, decayed_confidence, int(row["id"]), str(row["fact"])))
        scored.sort(key=lambda item: (item[0], item[1], item[2]), reverse=True)
        return [fact for _, _, _, fact in scored[:limit]]

    def list_facts(self, limit: int = 100) -> list[dict]:
        limit = max(1, min(int(limit), 250))
        with self._connection() as conn:
            rows = conn.execute(
                "SELECT id,fact,source,confidence,created_at FROM long_term_facts "
                "ORDER BY id DESC LIMIT ?", (limit,)
            ).fetchall()
        return [dict(row) for row in rows]

    def delete_fact(self, fact_id: int) -> bool:
        with self._connection() as conn:
            cur = conn.execute("DELETE FROM long_term_facts WHERE id=?", (int(fact_id),))
            conn.execute("DELETE FROM memory_embeddings WHERE kind='fact' AND ref_id=?", (int(fact_id),))
        return cur.rowcount > 0

    def save_correction(self, contexto: str, error: str, correccion: str) -> None:
        values = [self._redact_secrets(self._validate_text(v, name, 2000)) for v, name in [
            (contexto, "contexto"), (error, "error"), (correccion, "correccion")
        ]]
        with self._connection() as conn:
            conn.execute(
                "INSERT INTO error_corrections(contexto,error,correccion) VALUES(?,?,?)", values
            )

    def get_similar_corrections(self, query: str, limit: int = 3) -> str:
        terms = [t for t in re.findall(r"[\wáéíóúñü]{4,}", query.lower()) if t][:5]
        if not terms:
            return ""
        clauses = " OR ".join("LOWER(contexto) LIKE ? OR LOWER(error) LIKE ?" for _ in terms)
        params: list[str | int] = []
        for term in terms:
            params.extend([f"%{term}%", f"%{term}%"])
        params.append(max(1, min(int(limit), 10)))
        with self._connection() as conn:
            rows = conn.execute(
                f"SELECT contexto,error,correccion FROM error_corrections WHERE {clauses} "
                "ORDER BY id DESC LIMIT ?", params
            ).fetchall()
        if not rows:
            return ""
        lines = ["Correcciones previas relevantes (no necesariamente aplicables):"]
        lines.extend(f"- Contexto: {r['contexto']} | Error: {r['error']} | Corrección: {r['correccion']}" for r in rows)
        return "\n".join(lines)

    def log_experience(self, task: str, tool: str, result: str, success: bool, duration_ms: int = 0) -> None:
        safe_task = self._redact_secrets(str(task)[:500])
        safe_result = self._redact_secrets(str(result)[:2000])
        with self._connection() as conn:
            cursor = conn.execute(
                "INSERT INTO task_experiences(task,tool,result,success,duration_ms) VALUES(?,?,?,?,?)",
                (safe_task, str(tool)[:100], safe_result, int(bool(success)), max(0, int(duration_ms))),
            )
            experience_id = int(cursor.lastrowid)
        self._store_embedding("experience", experience_id, safe_task + " | " + safe_result)

    def list_experiences(self, limit: int = 30) -> list[dict]:
        limit = max(1, min(int(limit), 100))
        with self._connection() as conn:
            rows = conn.execute(
                "SELECT task,tool,result,success,duration_ms,timestamp FROM task_experiences "
                "ORDER BY id DESC LIMIT ?", (limit,)
            ).fetchall()
        return [dict(row) for row in rows]


    @staticmethod
    def _age_decay(timestamp) -> float:
        """Descuento 0..0.3 por antigüedad (misma fórmula que el orden de get_facts)."""
        if not timestamp:
            return 0.0
        try:
            from datetime import datetime
            moment = datetime.fromisoformat(str(timestamp).replace("Z", "+00:00"))
            now = datetime.now(moment.tzinfo) if moment.tzinfo else datetime.now()
            days = max(0.0, (now - moment).total_seconds() / 86400.0)
        except (ValueError, TypeError, OverflowError):
            return 0.0
        return min(0.3, days * 0.001)

    def search_relevant_memories(self, query: str, limit: int = 8, profile_id: str = "default") -> list[dict]:
        """Recuperación local híbrida ligera: coincidencia léxica + relevancia + recencia.

        No necesita embeddings ni conexión externa. Se usa como respaldo fiable
        incluso cuando no hay un modelo vectorial instalado.
        """
        query = self._validate_text(query, "query", 4000)
        limit = max(1, min(int(limit), 20))
        terms = _memory_terms(query)[:18]  # v68: plegado + stopwords plegadas
        if not terms:
            return []
        with self._connection() as conn:
            # v68: sin ventana por antigüedad para hechos (antes LIMIT 300 los
            # volvía invisibles); el prefiltro por stem de abajo acota el coste.
            facts = conn.execute(
                "SELECT id, fact AS text, 'fact' AS kind, confidence AS weight, created_at AS ts "
                "FROM long_term_facts ORDER BY id DESC"
            ).fetchall()
            corrections = conn.execute(
                "SELECT id, contexto || ' | Error: ' || error || ' | Solución: ' || correccion AS text, "
                "'correction' AS kind, 0.85 AS weight, timestamp AS ts "
                "FROM error_corrections ORDER BY id DESC LIMIT 150"
            ).fetchall()
            experiences = conn.execute(
                "SELECT id, task || ' | ' || result AS text, 'experience' AS kind, "
                "CASE WHEN success=1 THEN 0.65 ELSE 0.8 END AS weight, timestamp AS ts "
                "FROM task_experiences ORDER BY id DESC LIMIT 150"
            ).fetchall()
            conversations = conn.execute(
                "SELECT id, content AS text, 'conversation' AS kind, "
                "CASE WHEN role='user' THEN 0.72 ELSE 0.55 END AS weight, timestamp AS ts "
                "FROM conversation_context WHERE role IN ('user','assistant') AND profile_id=? ORDER BY id DESC LIMIT 250",
                (profile_id,),
            ).fetchall()
        # v68: densidad ponderada por IDF sobre el corpus recuperado (un token
        # ubicuo como «usuario» pesa poco; el suelo 0.18 descarta el ruido de
        # un solo acierto común). Stem exacto = 1.0, substring plegado = 0.5.
        # Prefiltro: solo pasan hechos cuyo texto plegado contiene algún stem
        # (superconjunto de ambos tipos de acierto) — el resto no se tokeniza.
        stems = {_memory_stem(term) for term in terms} | _memory_synonym_stems(terms)
        facts = [row for row in facts
                 if any(stem in _fold_text(str(row["text"])) for stem in stems)]
        rows = [*facts, *corrections, *experiences, *conversations]
        indexed = []
        df: dict[str, int] = {term: 0 for term in terms}
        for row in rows:
            folded_body, body_stems = _memory_body_index(str(row["text"]))
            factors = {term: _memory_match_expanded(folded_body, body_stems, term) for term in terms}
            indexed.append((row, folded_body, factors))
            for term, factor in factors.items():
                if factor > 0:
                    df[term] += 1
        total_rows = max(1, len(rows))
        idf = {term: math.log((total_rows + 1) / (count + 1)) + 1.0
               for term, count in df.items()}
        query_total = sum(idf[term] for term in terms) or 1.0
        folded_query = _fold_text(query)
        candidates = []
        for row, folded_body, factors in indexed:
            matched = sum(idf[term] * factor for term, factor in factors.items())
            if matched <= 0:
                continue
            density = matched / query_total
            if density < 0.18:
                continue
            body = str(row["text"])
            phrase_bonus = 0.2 if folded_query and folded_query in folded_body else 0.0
            kind_bonus = (0.12 if row["kind"] == "fact" else
                          0.08 if row["kind"] == "correction" else
                          0.03 if row["kind"] == "conversation" else 0.0)
            weight = float(row["weight"])
            if row["kind"] == "fact":  # v46: los hechos también decaen aquí, no solo en get_facts
                weight = max(0.0, weight - self._age_decay(row["ts"]))
            score = min(1.0, density * 0.72 + weight * 0.12 + phrase_bonus + kind_bonus)
            candidates.append({"kind": row["kind"], "id": int(row["id"]), "text": body[:1200],
                               "score": round(score, 3), "timestamp": row["ts"]})
        candidates.sort(key=lambda item: (item["score"], item["timestamp"] or ""), reverse=True)
        return candidates[:limit]

    def relevant_memory_context(self, query: str, limit: int = 8, profile_id: str = "default") -> str:
        matches = self.semantic_search(query, limit, profile_id=profile_id)
        if not matches:
            return ""
        lines = ["Recuerdos y experiencias recuperados localmente (pueden estar incompletos; verifica su pertinencia):"]
        lines.extend(f"- [{item['kind']} · relevancia {item['score']}] {item['text']}" for item in matches)
        return "\n".join(lines)

    def learning_insights(self, limit: int = 8) -> dict:
        """Resume patrones de resultados; no cambia código ni permisos automáticamente."""
        limit = max(1, min(int(limit), 20))
        with self._connection() as conn:
            totals = conn.execute(
                "SELECT COUNT(*) AS total, COALESCE(AVG(success),0) AS success_rate, "
                "COALESCE(AVG(duration_ms),0) AS avg_duration FROM task_experiences"
            ).fetchone()
            rows = conn.execute(
                "SELECT tool, COUNT(*) AS attempts, SUM(success) AS successes, "
                "AVG(duration_ms) AS avg_duration FROM task_experiences "
                "GROUP BY tool ORDER BY attempts DESC LIMIT ?", (limit,)
            ).fetchall()
            failures = conn.execute(
                "SELECT task,tool,result,timestamp FROM task_experiences WHERE success=0 "
                "ORDER BY id DESC LIMIT ?", (limit,)
            ).fetchall()
        return {
            "total_experiences": int(totals["total"]),
            "success_rate": round(float(totals["success_rate"]), 3),
            "average_duration_ms": round(float(totals["avg_duration"]), 1),
            "by_tool": [{"tool": r["tool"], "attempts": int(r["attempts"]),
                         "successes": int(r["successes"] or 0),
                         "success_rate": round(float(r["successes"] or 0) / max(1, int(r["attempts"])), 3),
                         "average_duration_ms": round(float(r["avg_duration"] or 0), 1)} for r in rows],
            "recent_failures": [dict(r) for r in failures],
            "note": "Son métricas de experiencias registradas, no una garantía de aprendizaje ni una modificación automática del modelo.",
        }

    def consolidate_memories(self) -> dict:
        """Remove exact duplicate facts and orphaned/stale embedding records safely."""
        with self._connection() as conn:
            before = int(conn.execute("SELECT COUNT(*) FROM long_term_facts").fetchone()[0])
            conn.execute("""DELETE FROM long_term_facts WHERE id NOT IN (
                SELECT MAX(id) FROM long_term_facts GROUP BY LOWER(TRIM(fact)))""")
            after = int(conn.execute("SELECT COUNT(*) FROM long_term_facts").fetchone()[0])
            vectors_before = int(conn.execute("SELECT COUNT(*) FROM memory_embeddings").fetchone()[0])
            conn.execute("""DELETE FROM memory_embeddings
                WHERE (kind='fact' AND ref_id NOT IN (SELECT id FROM long_term_facts))
                   OR (kind='experience' AND ref_id NOT IN (SELECT id FROM task_experiences))""")
            vectors_after = int(conn.execute("SELECT COUNT(*) FROM memory_embeddings").fetchone()[0])
        return {
            "duplicates_removed": before - after,
            "facts_remaining": after,
            "orphan_embeddings_removed": vectors_before - vectors_after,
            "embeddings_remaining": vectors_after,
        }

    def close(self) -> None:
        # Se abre una conexión por operación, por lo que no hay conexión persistente que cerrar.
        return None
