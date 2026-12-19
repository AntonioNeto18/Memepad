"""Persistência local: config.json (fora do git).

Os áudios não são copiados: o cadastro guarda o caminho absoluto do arquivo
escolhido e ele é tocado direto de onde estiver."""

import json
import os
import sys
import threading
import uuid
from pathlib import Path

if getattr(sys, "frozen", False):
    # Executável do PyInstaller: dados ficam ao lado do .exe
    BASE_DIR = Path(sys.executable).resolve().parent
else:
    # Rodando pelo código: dados ficam na raiz do projeto (fora do pacote)
    BASE_DIR = Path(__file__).resolve().parent.parent

# Pasta usada por versões antigas, que copiavam os áudios para cá. Só serve
# para resolver cadastros antigos que guardavam apenas o nome do arquivo.
LEGACY_AUDIO_DIR = BASE_DIR / "audios"
CONFIG_FILE = BASE_DIR / "config.json"

DEFAULTS = {
    "output_device": None,
    "monitor_device": None,
    "mic_device": None,
    "stop_hotkey": "alt+0",
    "sounds": [],
}


class Config:
    def __init__(self):
        self._lock = threading.Lock()
        self.data = {k: (list(v) if isinstance(v, list) else v) for k, v in DEFAULTS.items()}
        self.load()

    # ------------------------------------------------------------------ I/O
    def load(self):
        if not CONFIG_FILE.exists():
            return
        try:
            loaded = json.loads(CONFIG_FILE.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            return
        for key in DEFAULTS:
            if key in loaded:
                self.data[key] = loaded[key]

        sounds = []
        for s in self.data.get("sounds") or []:
            if not isinstance(s, dict) or "file" not in s:
                continue
            sounds.append({
                "id": s.get("id") or uuid.uuid4().hex,
                "name": s.get("name") or Path(s["file"]).stem,
                "file": s["file"],
                "hotkey": s.get("hotkey") or "",
                "volume": float(s.get("volume", 1.0)),
            })
        self.data["sounds"] = sounds

    def save(self):
        with self._lock:
            tmp = CONFIG_FILE.with_suffix(".json.tmp")
            tmp.write_text(json.dumps(self.data, indent=2, ensure_ascii=False), encoding="utf-8")
            os.replace(tmp, CONFIG_FILE)

    # --------------------------------------------------------------- sounds
    @property
    def sounds(self):
        return self.data["sounds"]

    def get_sound(self, sound_id):
        for s in self.sounds:
            if s["id"] == sound_id:
                return s
        return None

    def add_sound(self, name, src_path, hotkey, volume):
        sound = {
            "id": uuid.uuid4().hex,
            "name": name,
            "file": self._absolute(src_path),
            "hotkey": hotkey,
            "volume": volume,
        }
        self.sounds.append(sound)
        self.save()
        return sound

    def add_sounds(self, src_paths, volume):
        """Cadastra vários arquivos de uma vez: nome = nome do arquivo, sem atalho."""
        added = []
        for src in src_paths:
            sound = {
                "id": uuid.uuid4().hex,
                "name": Path(src).stem,
                "file": self._absolute(src),
                "hotkey": "",
                "volume": volume,
            }
            self.sounds.append(sound)
            added.append(sound)
        self.save()
        return added

    def update_sound(self, sound_id, name, hotkey, volume, new_src=None):
        sound = self.get_sound(sound_id)
        if sound is None:
            return
        if new_src:
            sound["file"] = self._absolute(new_src)
        sound.update(name=name, hotkey=hotkey, volume=volume)
        self.save()

    def remove_sound(self, sound_id):
        """Remove só o cadastro; o arquivo de áudio original não é tocado."""
        sound = self.get_sound(sound_id)
        if sound is None:
            return
        self.sounds.remove(sound)
        self.save()

    # -------------------------------------------------------------- helpers
    @staticmethod
    def sound_path(sound):
        path = Path(sound["file"])
        if not path.is_absolute():
            path = LEGACY_AUDIO_DIR / path  # cadastro antigo (só o nome do arquivo)
        return path

    @staticmethod
    def _absolute(path):
        return str(Path(path).expanduser().resolve())
