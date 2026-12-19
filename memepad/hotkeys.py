"""Atalhos globais de teclado (funcionam mesmo com o app em segundo plano)."""

import keyboard


def normalize(hotkey):
    parts = [p.strip() for p in (hotkey or "").strip().lower().split("+")]
    return "+".join(p for p in parts if p)


def is_valid(hotkey):
    try:
        keyboard.parse_hotkey(hotkey)
        return True
    except (ValueError, KeyError):
        return False


def read_hotkey():
    """Bloqueia até o usuário pressionar e soltar uma combinação."""
    return normalize(keyboard.read_hotkey(suppress=False))


class HotkeyManager:
    def __init__(self):
        self._handles = []

    def set_hotkeys(self, mapping):
        """mapping: {"alt+1": callback}. Retorna lista de erros."""
        self.clear()
        errors = []
        for hotkey, callback in mapping.items():
            try:
                self._handles.append(keyboard.add_hotkey(hotkey, callback, suppress=False))
            except Exception as exc:  # noqa: BLE001
                errors.append(f"{hotkey} ({exc})")
        return errors

    def clear(self):
        for handle in self._handles:
            try:
                keyboard.remove_hotkey(handle)
            except (KeyError, ValueError):
                pass
        self._handles.clear()

    def shutdown(self):
        self.clear()
        try:
            keyboard.unhook_all()
        except Exception:  # noqa: BLE001
            pass
