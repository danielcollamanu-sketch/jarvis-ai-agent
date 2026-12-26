from __future__ import annotations

import hashlib
import json
import os
import re
import struct
import tempfile
from pathlib import Path
from typing import Any


class FaceAssetError(ValueError):
    pass


# Keys correspond to the avatar's acting states and familiar Mr. Puzzles face-pack names.
# This module imports user-authorized sprites. A separate fan-made fallback pack is bundled in frontend/static/facepacks/.
AVATAR_STATES = frozenset({
    "neutral", "thinking", "curious", "playful", "smug", "happy", "surprised", "concerned",
    "confident", "triumphant", "skeptical", "laughing", "irritated", "scheming", "wink",
    "disappointed", "maniacal", "narcissistic", "sadistic", "shocked", "clenched", "insane",
    "blushing", "proud",
})
EXPRESSION_KEYS = frozenset({
    "normal", "happy_normal", "maniacal", "annoyed", "narcissistic", "sadistic",
    "shocked", "clenched", "insane", "confused", "sad", "really_sad", "angry",
    "disturbed", "worried", "laughing", "impressed", "disrespected", "feral",
    "pure_evil", "deranged", "skull", "evil_smile", "what", "disappointed", "injured",
    "blushing", "proud", "wink", "curious", "neutral",
})
# Names used by the community Mr. Puzzles face packs (the image data is not bundled).
# Unknown mp-* texture names remain importable and can be mapped manually in the UI.
PACK_ALIASES = {
    "mp-wahwahwah": "sad", "mp-warning": "worried", "mp-watching": "annoyed",
    "mp-weee": "happy_normal", "mp-wha": "surprised", "mp-what": "what",
    "mp-wideeye": "shocked", "mp-wink": "wink", "mp-winkanimated": "wink",
    "mp-winksmirk": "evil_smile", "mp-worried": "worried",
}

ALIASES = {
    "regular": "normal", "happy": "happy_normal", "happy-normal": "happy_normal",
    "maniac": "maniacal", "mania": "maniacal", "irritated": "annoyed",
    "angry_annoyed": "annoyed", "narcissistic_smile": "narcissistic",
    "shock": "shocked", "surprised": "shocked", "clench": "clenched",
    "teeth_clenched": "clenched", "very_sad": "really_sad", "evil": "pure_evil",
    "evil_smile_face": "evil_smile", "what_face": "what", "distressing": "disturbed",
}

STATE_TO_ASSET = {
    "neutral": "normal", "thinking": "confused", "curious": "curious", "playful": "maniacal",
    "smug": "narcissistic", "happy": "happy_normal", "surprised": "shocked",
    "concerned": "worried", "confident": "happy_normal", "triumphant": "happy_normal",
    "skeptical": "annoyed", "laughing": "laughing", "irritated": "annoyed",
    "scheming": "evil_smile", "wink": "wink", "disappointed": "disappointed",
    "maniacal": "maniacal", "narcissistic": "narcissistic", "sadistic": "sadistic",
    "shocked": "shocked", "clenched": "clenched", "insane": "insane",
    "blushing": "blushing", "proud": "happy_normal",
}

MIME_EXTENSIONS = {"image/png": ".png", "image/jpeg": ".jpg", "image/webp": ".webp"}
MAX_IMAGE_BYTES = 5 * 1024 * 1024
MAX_DIMENSION = 4096


def _canonical_key(value: str, *, allow_pack_asset: bool = False) -> str:
    key = re.sub(r"[^a-z0-9_-]", "", str(value or "").strip().lower())
    key = ALIASES.get(key, key)
    if key in PACK_ALIASES:
        key = PACK_ALIASES[key]
    if key in EXPRESSION_KEYS:
        return key
    if allow_pack_asset and re.fullmatch(r"mp-[a-z0-9_-]{1,64}", str(value or "").strip().lower()):
        return str(value).strip().lower().replace("-", "_")
    raise FaceAssetError("Expresión o nombre de textura no reconocido. Usa normal, happy, worried, mp-wink u otro archivo mp-* del pack.")


def _validate_image(raw: bytes, content_type: str) -> tuple[str, int, int]:
    if not isinstance(raw, bytes) or not raw or len(raw) > MAX_IMAGE_BYTES:
        raise FaceAssetError("La imagen está vacía o supera el límite de 5 MB.")
    mime = str(content_type or "").split(";", 1)[0].strip().lower()
    if mime not in MIME_EXTENSIONS:
        raise FaceAssetError("Formato no permitido. Usa PNG, JPEG o WebP; no se aceptan SVG ni HTML.")
    width = height = 0
    if mime == "image/png":
        if len(raw) < 24 or raw[:8] != b"\x89PNG\r\n\x1a\n" or raw[12:16] != b"IHDR":
            raise FaceAssetError("El archivo no tiene una cabecera PNG válida.")
        width, height = struct.unpack(">II", raw[16:24])
    elif mime == "image/jpeg":
        if len(raw) < 4 or raw[:2] != b"\xff\xd8" or raw[-2:] != b"\xff\xd9":
            raise FaceAssetError("El archivo no tiene una estructura JPEG válida.")
        offset = 2
        while offset + 4 <= len(raw):
            if raw[offset] != 0xFF:
                offset += 1
                continue
            marker = raw[offset + 1]
            offset += 2
            if marker in {0xD8, 0xD9} or 0xD0 <= marker <= 0xD7 or marker == 0x01:
                continue
            if offset + 2 > len(raw): break
            segment_length = int.from_bytes(raw[offset:offset + 2], "big")
            if segment_length < 2 or offset + segment_length > len(raw): break
            if marker in {0xC0, 0xC1, 0xC2, 0xC3, 0xC5, 0xC6, 0xC7, 0xC9, 0xCA, 0xCB, 0xCD, 0xCE, 0xCF} and segment_length >= 7:
                height = int.from_bytes(raw[offset + 3:offset + 5], "big")
                width = int.from_bytes(raw[offset + 5:offset + 7], "big")
                break
            offset += segment_length
        if not width or not height:
            raise FaceAssetError("No se pudieron verificar las dimensiones JPEG.")
    else:
        if len(raw) < 25 or raw[:4] != b"RIFF" or raw[8:12] != b"WEBP":
            raise FaceAssetError("El archivo no tiene una cabecera WebP válida.")
        kind = raw[12:16]
        if kind == b"VP8X" and len(raw) >= 30:
            width = 1 + int.from_bytes(raw[24:27], "little")
            height = 1 + int.from_bytes(raw[27:30], "little")
        elif kind == b"VP8L" and len(raw) >= 25 and raw[20] == 0x2F:
            b1, b2, b3, b4 = raw[21:25]
            width = 1 + (((b2 & 0x3F) << 8) | b1)
            height = 1 + (((b4 & 0x0F) << 10) | (b3 << 2) | ((b2 & 0xC0) >> 6))
        elif kind == b"VP8 " and len(raw) >= 30 and raw[23:26] == b"\x9d\x01\x2a":
            width = int.from_bytes(raw[26:28], "little") & 0x3FFF
            height = int.from_bytes(raw[28:30], "little") & 0x3FFF
        if not width or not height:
            raise FaceAssetError("No se pudieron verificar las dimensiones WebP.")
    if not width or not height:
        raise FaceAssetError("La imagen declara dimensiones vacías o inválidas.")
    if width > MAX_DIMENSION or height > MAX_DIMENSION or width * height > 16_000_000:
        raise FaceAssetError("La imagen supera las dimensiones máximas permitidas (4096 px por lado / 16 MP).")
    return mime, width, height


class FaceAssetStore:
    """Stores explicitly supplied face sprites under a private local data directory."""

    def __init__(self, root: str | Path) -> None:
        self.root = Path(root)
        self.root.mkdir(parents=True, exist_ok=True)
        if self.root.is_symlink():
            raise FaceAssetError("El directorio de expresiones no puede ser un enlace simbólico.")
        self.manifest_path = self.root / "manifest.json"

    def _load(self) -> dict[str, Any]:
        if not self.manifest_path.exists():
            return {"version": 2, "assets": {}, "state_map": {}}
        try:
            data = json.loads(self.manifest_path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            return {"version": 2, "assets": {}, "state_map": {}}
        if not isinstance(data, dict) or not isinstance(data.get("assets", {}), dict):
            return {"version": 2, "assets": {}, "state_map": {}}
        assets = {key: value for key, value in data["assets"].items()
                  if isinstance(key, str) and (key in EXPRESSION_KEYS or re.fullmatch(r"mp_[a-z0-9_]{1,64}", key))
                  and isinstance(value, dict) and isinstance(value.get("filename"), str)}
        raw_mapping = data.get("state_map", {})
        mapping = {state: asset for state, asset in raw_mapping.items()
                   if state in AVATAR_STATES and isinstance(asset, str) and asset in assets} if isinstance(raw_mapping, dict) else {}
        return {"version": 2, "assets": assets, "state_map": mapping}

    def _save(self, data: dict[str, Any]) -> None:
        self.root.mkdir(parents=True, exist_ok=True)
        fd, temp_name = tempfile.mkstemp(prefix=".manifest-", suffix=".tmp", dir=self.root)
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as handle:
                json.dump(data, handle, ensure_ascii=False, indent=2)
                handle.flush(); os.fsync(handle.fileno())
            os.replace(temp_name, self.manifest_path)
        except Exception:
            try: os.unlink(temp_name)
            except OSError: pass
            raise

    def import_image(self, expression: str, raw: bytes, content_type: str) -> dict[str, Any]:
        key = _canonical_key(expression, allow_pack_asset=True)
        mime, width, height = _validate_image(raw, content_type)
        extension = MIME_EXTENSIONS[mime]
        filename = f"{key}{extension}"
        target = self.root / filename
        if target.is_symlink():
            raise FaceAssetError("La ruta de destino no puede ser un enlace simbólico.")
        fd, temp_name = tempfile.mkstemp(prefix=f".{key}-", suffix=extension, dir=self.root)
        try:
            with os.fdopen(fd, "wb") as handle:
                handle.write(raw); handle.flush(); os.fsync(handle.fileno())
            os.replace(temp_name, target)
        except Exception:
            try: os.unlink(temp_name)
            except OSError: pass
            raise
        manifest = self._load()
        # Remove stale extensions from a previous import of the same expression.
        old = manifest["assets"].get(key, {}).get("filename", "")
        if old and old != filename:
            old_path = self.root / old
            if old_path.parent == self.root and not old_path.is_symlink():
                try: old_path.unlink()
                except OSError: pass
        metadata = {"filename": filename, "content_type": mime, "size_bytes": len(raw),
                    "width": width or None, "height": height or None,
                    "sha256": hashlib.sha256(raw).hexdigest(), "imported_at": datetime_utc()}
        manifest["assets"][key] = metadata
        self._save(manifest)
        return {"expression": key, **metadata, "url": f"/api/face-assets/{key}"}

    def delete(self, expression: str) -> bool:
        key = _canonical_key(expression, allow_pack_asset=True)
        manifest = self._load()
        metadata = manifest["assets"].pop(key, None)
        if not metadata:
            return False
        filename = metadata.get("filename", "")
        if isinstance(filename, str) and Path(filename).name == filename:
            path = self.root / filename
            if not path.is_symlink():
                try: path.unlink()
                except OSError: pass
        self._save(manifest)
        return True

    def path_for(self, expression: str) -> tuple[Path, str] | None:
        key = _canonical_key(expression, allow_pack_asset=True)
        metadata = self._load()["assets"].get(key)
        if not metadata:
            return None
        filename = metadata.get("filename", "")
        if not isinstance(filename, str) or Path(filename).name != filename:
            return None
        path = self.root / filename
        if path.is_symlink() or not path.is_file():
            return None
        content_type = metadata.get("content_type")
        if content_type not in MIME_EXTENSIONS:
            return None
        return path, content_type

    def map_expression(self, state: str, asset_key: str) -> dict[str, Any]:
        if state not in AVATAR_STATES:
            raise FaceAssetError("Estado facial no reconocido.")
        asset = _canonical_key(asset_key, allow_pack_asset=True)
        manifest = self._load()
        if asset not in manifest["assets"] or not self.path_for(asset):
            raise FaceAssetError("El recurso seleccionado no está importado o ya no existe.")
        manifest.setdefault("state_map", {})[state] = asset
        self._save(manifest)
        return {"state": state, "asset": asset}

    def manifest(self) -> dict[str, Any]:
        raw = self._load()
        assets = {}
        for key, metadata in raw["assets"].items():
            resolved = self.path_for(key)
            if resolved:
                path, content_type = resolved
                assets[key] = {"url": f"/api/face-assets/{key}", "content_type": content_type,
                               "size_bytes": path.stat().st_size, "sha256": metadata.get("sha256", "")}
        state_map = dict(raw.get("state_map", {}))
        for state, asset in STATE_TO_ASSET.items():
            if state in AVATAR_STATES and state not in state_map and asset in assets:
                state_map[state] = asset
        for texture_name, target in PACK_ALIASES.items():
            pack_key = texture_name.replace("-", "_")
            if pack_key in assets:
                for state in AVATAR_STATES:
                    if STATE_TO_ASSET.get(state) == target and state not in state_map:
                        state_map[state] = pack_key
        return {"version": 2, "available": bool(assets), "count": len(assets), "assets": assets,
                "state_map": state_map, "supported_expressions": sorted(EXPRESSION_KEYS),
                "supported_avatar_states": sorted(AVATAR_STATES),
                "pack_aliases": dict(PACK_ALIASES),
                "note": "Los sprites se importan desde archivos aportados por el usuario; el sistema no afirma que sean oficiales ni verifica licencias."}


def datetime_utc() -> str:
    from datetime import datetime, timezone
    return datetime.now(timezone.utc).isoformat()
