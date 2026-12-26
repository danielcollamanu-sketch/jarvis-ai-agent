from __future__ import annotations

import json
import re
import sqlite3
import threading
import time
from pathlib import Path
from typing import Any


class KnowledgeError(ValueError):
    pass


class KnowledgeVault:
    """Biblioteca personal local con búsqueda FTS5 y fallback LIKE."""

    def __init__(self, db_path: str | Path) -> None:
        self.path = Path(db_path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self._lock = threading.RLock()
        self._closed = False
        self._db = sqlite3.connect(str(self.path), check_same_thread=False, isolation_level=None, timeout=10)
        self._db.row_factory = sqlite3.Row
        self._db.execute("PRAGMA journal_mode=WAL")
        self._db.execute("PRAGMA synchronous=FULL")
        self._db.execute("PRAGMA busy_timeout=10000")
        self._db.executescript("""
            CREATE TABLE IF NOT EXISTS knowledge_notes (
                note_id INTEGER PRIMARY KEY AUTOINCREMENT,
                title TEXT NOT NULL,
                body TEXT NOT NULL,
                tags_json TEXT NOT NULL DEFAULT '[]',
                created_at REAL NOT NULL,
                updated_at REAL NOT NULL
            );
            CREATE INDEX IF NOT EXISTS idx_knowledge_updated ON knowledge_notes(updated_at DESC);
            CREATE TABLE IF NOT EXISTS ingested_documents (
                file_hash TEXT PRIMARY KEY,
                source_path TEXT NOT NULL,
                ingested_at REAL NOT NULL,
                chunk_count INTEGER NOT NULL
            );
            CREATE TABLE IF NOT EXISTS knowledge_document_notes (
                file_hash TEXT NOT NULL,
                note_id INTEGER NOT NULL,
                PRIMARY KEY(file_hash, note_id),
                FOREIGN KEY(file_hash) REFERENCES ingested_documents(file_hash) ON DELETE CASCADE,
                FOREIGN KEY(note_id) REFERENCES knowledge_notes(note_id) ON DELETE CASCADE
            );
            CREATE INDEX IF NOT EXISTS idx_knowledge_document_hash ON knowledge_document_notes(file_hash);
        """)
        self.fts_available = True
        try:
            existing = self._db.execute("SELECT sql FROM sqlite_master WHERE type='table' AND name='knowledge_fts'").fetchone()
            # Recover databases created by an early preview that incorrectly used
            # an external-content mapping whose column names did not match.
            needs_rebuild = existing is None
            if existing and "content='knowledge_notes'" in (existing["sql"] or ""):
                needs_rebuild = True
                self._db.executescript("""
                    DROP TRIGGER IF EXISTS knowledge_ai;
                    DROP TRIGGER IF EXISTS knowledge_ad;
                    DROP TRIGGER IF EXISTS knowledge_au;
                    DROP TABLE IF EXISTS knowledge_fts;
                """)
            self._db.execute("""CREATE VIRTUAL TABLE IF NOT EXISTS knowledge_fts USING fts5(
                title, body, tags, tokenize='unicode61'
            )""")
            self._db.executescript("""
                CREATE TRIGGER IF NOT EXISTS knowledge_ai AFTER INSERT ON knowledge_notes BEGIN
                    INSERT INTO knowledge_fts(rowid,title,body,tags)
                    VALUES(new.note_id,new.title,new.body,new.tags_json);
                END;
                CREATE TRIGGER IF NOT EXISTS knowledge_ad AFTER DELETE ON knowledge_notes BEGIN
                    DELETE FROM knowledge_fts WHERE rowid=old.note_id;
                END;
                CREATE TRIGGER IF NOT EXISTS knowledge_au AFTER UPDATE ON knowledge_notes BEGIN
                    DELETE FROM knowledge_fts WHERE rowid=old.note_id;
                    INSERT INTO knowledge_fts(rowid,title,body,tags)
                    VALUES(new.note_id,new.title,new.body,new.tags_json);
                END;
            """)
            # Build only on first creation/migration. Normal writes are kept in
            # sync transactionally by the SQLite triggers.
            if needs_rebuild:
                self._db.execute("DELETE FROM knowledge_fts")
                self._db.execute("""INSERT INTO knowledge_fts(rowid,title,body,tags)
                    SELECT note_id,title,body,tags_json FROM knowledge_notes""")
        except sqlite3.OperationalError:
            self.fts_available = False

    def _ensure_open(self) -> None:
        if self._closed:
            raise KnowledgeError("La biblioteca está cerrada.")

    @staticmethod
    def _clean_tags(tags: list[str] | None) -> list[str]:
        if tags is None:
            return []
        if not isinstance(tags, list) or len(tags) > 20:
            raise KnowledgeError("Las etiquetas deben ser una lista de hasta 20 elementos.")
        clean: list[str] = []
        for tag in tags:
            if not isinstance(tag, str):
                raise KnowledgeError("Cada etiqueta debe ser texto.")
            value = re.sub(r"\s+", " ", tag).strip().lower()
            if value and value not in clean:
                if len(value) > 40:
                    raise KnowledgeError("Cada etiqueta admite hasta 40 caracteres.")
                clean.append(value)
        return clean

    @staticmethod
    def _decode(row: sqlite3.Row) -> dict[str, Any]:
        return {"id": int(row["note_id"]), "title": row["title"], "body": row["body"],
                "tags": json.loads(row["tags_json"]), "created_at": row["created_at"],
                "updated_at": row["updated_at"]}

    def create(self, title: str, body: str, tags: list[str] | None = None) -> dict[str, Any]:
        title, body = str(title).strip(), str(body).strip()
        if not title or len(title) > 180:
            raise KnowledgeError("El título debe contener entre 1 y 180 caracteres.")
        if not body or len(body) > 100_000:
            raise KnowledgeError("El contenido debe contener entre 1 y 100 000 caracteres.")
        clean_tags = self._clean_tags(tags)
        now = time.time()
        with self._lock:
            self._ensure_open()
            cursor = self._db.execute("""INSERT INTO knowledge_notes
                (title,body,tags_json,created_at,updated_at) VALUES(?,?,?,?,?)""",
                (title, body, json.dumps(clean_tags, ensure_ascii=False), now, now))
            row = self._db.execute("SELECT * FROM knowledge_notes WHERE note_id=?", (cursor.lastrowid,)).fetchone()
        return self._decode(row)

    def get(self, note_id: int) -> dict[str, Any]:
        with self._lock:
            self._ensure_open()
            row = self._db.execute("SELECT * FROM knowledge_notes WHERE note_id=?", (int(note_id),)).fetchone()
        if row is None:
            raise KnowledgeError("Nota no encontrada.")
        return self._decode(row)

    def update(self, note_id: int, title: str, body: str, tags: list[str] | None = None) -> dict[str, Any]:
        title, body = str(title).strip(), str(body).strip()
        if not title or len(title) > 180 or not body or len(body) > 100_000:
            raise KnowledgeError("Título o contenido fuera de los límites permitidos.")
        clean_tags = self._clean_tags(tags)
        with self._lock:
            self._ensure_open()
            changed = self._db.execute("""UPDATE knowledge_notes SET title=?,body=?,tags_json=?,updated_at=?
                WHERE note_id=?""",
                (title, body, json.dumps(clean_tags, ensure_ascii=False), time.time(), int(note_id))).rowcount
        if changed != 1:
            raise KnowledgeError("Nota no encontrada.")
        return self.get(note_id)

    def document_status(self, file_hash: str) -> dict[str, Any] | None:
        with self._lock:
            self._ensure_open()
            row = self._db.execute("SELECT file_hash,source_path,ingested_at,chunk_count FROM ingested_documents WHERE file_hash=?", (file_hash,)).fetchone()
        return dict(row) if row else None

    def ingest_document(self, file_hash: str, source_path: str,
                        chunks: list[tuple[str, dict[str, Any]]], tags: list[str] | None = None) -> dict[str, Any]:
        if not isinstance(file_hash, str) or not re.fullmatch(r"[0-9a-f]{64}", file_hash):
            raise KnowledgeError("La huella SHA-256 del documento no es válida.")
        if not isinstance(chunks, list) or not chunks or len(chunks) > 1000:
            raise KnowledgeError("El documento no contiene fragmentos válidos o supera el límite.")
        title_prefix = Path(str(source_path)).name[:100] or "Documento"
        clean_tags = self._clean_tags(tags)
        now = time.time()
        with self._lock:
            self._ensure_open()
            self._db.execute("BEGIN IMMEDIATE")
            try:
                existing = self._db.execute("SELECT chunk_count FROM ingested_documents WHERE file_hash=?", (file_hash,)).fetchone()
                if existing:
                    self._db.execute("ROLLBACK")
                    return {"already_ingested": True, "chunks": int(existing["chunk_count"])}
                self._db.execute("INSERT INTO ingested_documents(file_hash,source_path,ingested_at,chunk_count) VALUES(?,?,?,?)",
                                 (file_hash, str(source_path)[:1000], now, len(chunks)))
                for index, chunk_data in enumerate(chunks):
                    if not isinstance(chunk_data, (tuple, list)) or len(chunk_data) != 2:
                        raise KnowledgeError("Un fragmento tiene un formato no válido.")
                    body, metadata = chunk_data
                    body = str(body).strip()
                    if not body or len(body) > 100_000 or not isinstance(metadata, dict):
                        raise KnowledgeError("Un fragmento supera los límites permitidos.")
                    tags_json = json.dumps(clean_tags, ensure_ascii=False)
                    cursor = self._db.execute("INSERT INTO knowledge_notes(title,body,tags_json,created_at,updated_at) VALUES(?,?,?,?,?)",
                                               (f"{title_prefix} · fragmento {index + 1}", body, tags_json, now, now))
                    self._db.execute("INSERT INTO knowledge_document_notes(file_hash,note_id) VALUES(?,?)",
                                     (file_hash, int(cursor.lastrowid)))
                self._db.execute("COMMIT")
            except Exception:
                self._db.execute("ROLLBACK")
                raise
        return {"already_ingested": False, "chunks": len(chunks)}

    def delete_document(self, file_hash: str) -> int:
        with self._lock:
            self._ensure_open()
            self._db.execute("BEGIN IMMEDIATE")
            try:
                rows = self._db.execute("SELECT note_id FROM knowledge_document_notes WHERE file_hash=?", (file_hash,)).fetchall()
                ids = [int(row["note_id"]) for row in rows]
                for note_id in ids:
                    self._db.execute("DELETE FROM knowledge_notes WHERE note_id=?", (note_id,))
                self._db.execute("DELETE FROM knowledge_document_notes WHERE file_hash=?", (file_hash,))
                deleted = self._db.execute("DELETE FROM ingested_documents WHERE file_hash=?", (file_hash,)).rowcount
                self._db.execute("COMMIT")
            except Exception:
                self._db.execute("ROLLBACK")
                raise
        return len(ids) if deleted else 0

    def delete(self, note_id: int) -> bool:
        with self._lock:
            self._ensure_open()
            return self._db.execute("DELETE FROM knowledge_notes WHERE note_id=?", (int(note_id),)).rowcount == 1

    def count(self) -> int:
        with self._lock:
            self._ensure_open()
            row = self._db.execute("SELECT COUNT(*) AS n FROM knowledge_notes").fetchone()
        return int(row["n"])

    def list(self, limit: int = 100) -> list[dict[str, Any]]:
        limit = max(1, min(int(limit), 200))
        with self._lock:
            self._ensure_open()
            rows = self._db.execute("SELECT * FROM knowledge_notes ORDER BY updated_at DESC LIMIT ?", (limit,)).fetchall()
        return [self._decode(row) for row in rows]

    def search(self, query: str, limit: int = 20) -> list[dict[str, Any]]:
        query = str(query).strip()
        if not query or len(query) > 1000:
            raise KnowledgeError("La búsqueda debe contener entre 1 y 1000 caracteres.")
        limit = max(1, min(int(limit), 100))
        with self._lock:
            self._ensure_open()
            rows = []
            if self.fts_available:
                tokens = re.findall(r"[\wáéíóúüñ]+", query, flags=re.IGNORECASE)
                if tokens:
                    expression = " AND ".join('"' + token.replace('"', '""') + '"' for token in tokens[:20])
                    try:
                        rows = self._db.execute("""SELECT n.* FROM knowledge_fts f
                            JOIN knowledge_notes n ON n.note_id=f.rowid
                            WHERE knowledge_fts MATCH ? ORDER BY rank,n.updated_at DESC LIMIT ?""",
                            (expression, limit)).fetchall()
                    except sqlite3.OperationalError:
                        rows = []
            if not rows:
                needle = f"%{query[:200]}%"
                rows = self._db.execute("""SELECT * FROM knowledge_notes
                    WHERE title LIKE ? COLLATE NOCASE OR body LIKE ? COLLATE NOCASE OR tags_json LIKE ? COLLATE NOCASE
                    ORDER BY updated_at DESC LIMIT ?""", (needle, needle, needle, limit)).fetchall()
        return [self._decode(row) for row in rows]

    def search_source(self, source_name: str, limit: int = 8) -> list[dict[str, Any]]:
        """Retrieve chunks from one explicitly attached document by its stored name."""
        source = Path(str(source_name).replace("\\", "/")).name.strip()
        if not source or len(source) > 240:
            raise KnowledgeError("El nombre del documento no es válido.")
        limit = max(1, min(int(limit), 20))
        with self._lock:
            self._ensure_open()
            rows = self._db.execute(
                """SELECT n.* FROM ingested_documents d
                   JOIN knowledge_document_notes m ON m.file_hash=d.file_hash
                   JOIN knowledge_notes n ON n.note_id=m.note_id
                   WHERE d.source_path=?
                   ORDER BY d.ingested_at DESC, n.note_id ASC LIMIT ?""",
                (source, limit),
            ).fetchall()
        return [self._decode(row) for row in rows]

    def close(self) -> None:
        with self._lock:
            if not self._closed:
                self._db.close()
                self._closed = True
