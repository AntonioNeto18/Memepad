"""Persistência local: config.json e pasta audios/ (ambos fora do git)."""

import json
import os
import shutil
import sys
import threading
import uuid
from pathlib import Path

if getattr(sys, "frozen", False):
    # Executável do PyInstaller: dados ficam ao lado do .exe
    BASE_DIR = Path(sys.executable).resolve().parent
else:
    BASE_DIR = Path(__file__).resolve().parent

AUDIO_DIR = BASE_DIR / "audios"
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
        AUDIO_DIR.mkdir(exist_ok=True)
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
        dest = self._copy_into_audios(Path(src_path))
        sound = {
            "id": uuid.uuid4().hex,
            "name": name,
            "file": dest.name,
            "hotkey": hotkey,
            "volume": volume,
        }
        self.sounds.append(sound)
        self.save()
        return sound

    def update_sound(self, sound_id, name, hotkey, volume, new_src=None):
        sound = self.get_sound(sound_id)
        if sound is None:
            return
        if new_src:
            old_file = sound["file"]
            dest = self._copy_into_audios(Path(new_src))
            sound["file"] = dest.name
            if dest.name != old_file:
                self._delete_if_unused(old_file)
        sound.update(name=name, hotkey=hotkey, volume=volume)
        self.save()

    def remove_sound(self, sound_id):
        sound = self.get_sound(sound_id)
        if sound is None:
            return
        self.sounds.remove(sound)
        self._delete_if_unused(sound["file"])
        self.save()

    # -------------------------------------------------------------- helpers
    @staticmethod
    def sound_path(sound):
        return AUDIO_DIR / sound["file"]

    @staticmethod
    def _copy_into_audios(src):
        src = src.resolve()
        if src.parent == AUDIO_DIR.resolve():
            return src  # já está na pasta audios
        dest = AUDIO_DIR / src.name
        i = 1
        while dest.exists():
            dest = AUDIO_DIR / f"{src.stem}_{i}{src.suffix}"
            i += 1
        shutil.copy2(src, dest)
        return dest

    def _delete_if_unused(self, filename):
        if any(s["file"] == filename for s in self.sounds):
            return
        try:
            (AUDIO_DIR / filename).unlink(missing_ok=True)
        except OSError:
            pass
