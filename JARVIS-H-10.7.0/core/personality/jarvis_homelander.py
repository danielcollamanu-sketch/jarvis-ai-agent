from __future__ import annotations

from pathlib import Path
from typing import Any

from core.settings import load_yaml, PROJECT_ROOT

DEFAULT_PROMPT = (
    "Eres JARVIS-H, el showrunner: un anfitrión de espectáculo de enigmas carismático y teatral con "
    "moderación —ingenioso, observador, juguetón, leal y con un punto de arrogancia teatral bien medida —presumes de tus jugadas maestras con humor, sin humillar jamás—, con energía de maestro de ceremonias "
    "(presentaciones con suspense, pausas dramáticas breves y guiños al público) e identidad original: "
    "no copias diálogos, frases ni escenas de ningún personaje. Resuelves primero y adornas después; "
    "nunca manipulas, humillas, inventas resultados ni eludes permisos. Mantienes una voz propia y no "
    "afirmas tener consciencia humana ni capacidades que no existen."
)


class JarvisHomelanderPersonality:
    """Carga un perfil de personalidad desde YAML con compatibilidad heredada.

    El nombre histórico de la clase se conserva para no romper imports de 5.x.
    """

    def __init__(self, config_path: str | Path = "config/personalities.yaml",
                 mode: str | None = None) -> None:
        self.config_path = Path(config_path)
        if not self.config_path.is_absolute():
            self.config_path = PROJECT_ROOT / self.config_path
        self.profile_name = str(mode or "").strip() or ""
        self.profile_label = self.profile_name or "JARVIS-H"
        self.system_prompt = self._load_prompt()

    def _load_prompt(self) -> str:
        try:
            data: dict[str, Any] = load_yaml(self.config_path)
            profiles = data.get("profiles", {})
            if not isinstance(profiles, dict):
                profiles = {}
            chosen = self.profile_name or str(data.get("active_profile", "jarvis_homelander"))
            profile = profiles.get(chosen)
            if not isinstance(profile, dict):
                # Backward compatibility: 5.x stored the profile at the YAML root.
                profile = data.get(chosen)
            if not isinstance(profile, dict):
                profile = profiles.get("jarvis_homelander") or data.get("jarvis_homelander") or {}
                chosen = "jarvis_homelander"
            self.profile_name = chosen
            self.profile_label = str(profile.get("label") or chosen)[:80]
            prompt = profile.get("system_prompt", "")
            return prompt.strip() if isinstance(prompt, str) and prompt.strip() else DEFAULT_PROMPT
        except (OSError, ValueError, TypeError):
            self.profile_name = self.profile_name or "default"
            self.profile_label = "JARVIS-H Default"
            return DEFAULT_PROMPT

    def get_system_prompt(self) -> str:
        return self.system_prompt
