"""Interface gráfica (Tkinter) do Memepad."""

import queue
import sys
import threading
import tkinter as tk
from pathlib import Path
from tkinter import filedialog, messagebox, ttk

from . import hotkeys
from . import audio
from .config import Config

NO_DEVICE = "(nenhum)"
AUDIO_FILETYPES = [
    ("Arquivos de áudio", "*.wav *.mp3 *.ogg *.flac *.aif *.aiff"),
    ("Todos os arquivos", "*.*"),
]


# =========================================================== diálogo de áudio
class SoundDialog(tk.Toplevel):
    def __init__(self, app, sound=None):
        super().__init__(app.root)
        self.app = app
        self.sound = sound
        self.result = None
        self.new_file = None
        self.new_files = []  # cadastro em lote: vários arquivos de uma vez

        self.title("Editar áudio" if sound else "Cadastrar áudio")
        self.transient(app.root)
        self.resizable(False, False)

        self.name_var = tk.StringVar(value=sound["name"] if sound else "")
        self.file_var = tk.StringVar(value=str(Config.sound_path(sound)) if sound else "")
        self.hotkey_var = tk.StringVar(value=sound["hotkey"] if sound else "")
        self.volume_var = tk.IntVar(value=round((sound["volume"] if sound else 1.0) * 100))

        frm = ttk.Frame(self, padding=12)
        frm.grid(row=0, column=0, sticky="nsew")
        frm.columnconfigure(1, weight=1)

        ttk.Label(frm, text="Nome:").grid(row=0, column=0, sticky="w", pady=4)
        self.name_entry = name_entry = ttk.Entry(frm, textvariable=self.name_var, width=42)
        name_entry.grid(row=0, column=1, columnspan=2, sticky="ew", pady=4)

        ttk.Label(frm, text="Arquivo:").grid(row=1, column=0, sticky="w", pady=4)
        ttk.Entry(frm, textvariable=self.file_var, state="readonly").grid(
            row=1, column=1, sticky="ew", pady=4)
        ttk.Button(frm, text="Procurar...", command=self._browse).grid(
            row=1, column=2, padx=(6, 0), pady=4)

        ttk.Label(frm, text="Atalho:").grid(row=2, column=0, sticky="w", pady=4)
        self.hotkey_entry = ttk.Entry(frm, textvariable=self.hotkey_var)
        self.hotkey_entry.grid(row=2, column=1, sticky="ew", pady=4)
        self.capture_btn = ttk.Button(frm, text="Capturar", command=self._capture)
        self.capture_btn.grid(row=2, column=2, padx=(6, 0), pady=4)
    
        ttk.Label(frm, text="Volume (%):").grid(row=4, column=0, sticky="w", pady=(10, 4))
        tk.Scale(
            frm, from_=0, to=200, resolution=5, orient="horizontal", variable=self.volume_var
        ).grid(row=4, column=1, columnspan=2, sticky="ew", pady=(10, 4))

        btns = ttk.Frame(frm)
        btns.grid(row=5, column=0, columnspan=3, sticky="e", pady=(12, 0))
        ttk.Button(btns, text="Testar", command=self._test).pack(side="left", padx=3)
        ttk.Button(btns, text="Parar", command=app.stop_all).pack(side="left", padx=3)
        ttk.Button(btns, text="Salvar", command=self._save).pack(side="left", padx=3)
        ttk.Button(btns, text="Cancelar", command=self.destroy).pack(side="left", padx=3)

        self.bind("<Escape>", lambda _e: self.destroy())
        self.bind("<Return>", lambda _e: self._save())
        self.grab_set()
        name_entry.focus_set()

    def _file_path(self):
        if self.new_files:
            return Path(self.new_files[0])
        if self.new_file:
            return Path(self.new_file)
        if self.sound:
            return Config.sound_path(self.sound)
        return None

    def _browse(self):
        if self.sound:
            # Editando: troca o arquivo de um único áudio
            path = filedialog.askopenfilename(
                parent=self, title="Escolha um arquivo de áudio", filetypes=AUDIO_FILETYPES)
            paths = [path] if path else []
        else:
            # Cadastrando: permite selecionar vários (Ctrl/Shift + clique)
            paths = list(filedialog.askopenfilenames(
                parent=self, title="Escolha um ou mais arquivos de áudio", filetypes=AUDIO_FILETYPES))
        if not paths:
            return

        valid, invalid = [], []
        for path in paths:
            try:
                audio.check_file(path)
                valid.append(path)
            except Exception as exc:  # noqa: BLE001
                invalid.append(f"{Path(path).name}: {exc}")
        if invalid:
            msg = "Não consegui ler:\n" + "\n".join(invalid)
            if valid:
                msg += "\n\nEsses arquivos serão ignorados."
            messagebox.showerror("Arquivo inválido", msg, parent=self)
        if not valid:
            return

        if len(valid) == 1:
            self._set_batch_mode(False)
            self.new_file = valid[0]
            self.file_var.set(valid[0])
            if not self.name_var.get().strip():
                self.name_var.set(Path(valid[0]).stem)
        else:
            self.new_file = None
            self.new_files = valid
            self.file_var.set(f"{len(valid)} arquivos selecionados")
            self._set_batch_mode(True)

    def _set_batch_mode(self, on):
        """Em lote cada áudio usa o nome do próprio arquivo e fica sem atalho."""
        if on:
            self.name_var.set("(nome de cada arquivo)")
            self.hotkey_var.set("(sem atalho)")
            state = "disabled"
        else:
            if self.new_files:  # saindo do modo lote: limpa os textos fixos
                self.new_files = []
                self.name_var.set("")
                self.hotkey_var.set("")
            state = "normal"
        self.name_entry.config(state=state)
        self.hotkey_entry.config(state=state)
        self.capture_btn.config(state=state)

    def _capture(self):
        self.capture_btn.config(text="Pressione...", state="disabled")
        self.app.hotkeys.clear()  # evita disparar sons durante a captura

        def worker():
            try:
                hk = hotkeys.read_hotkey()
            except Exception:  # noqa: BLE001
                hk = ""
            self.app.post(lambda: self._captured(hk))

        threading.Thread(target=worker, daemon=True).start()

    def _captured(self, hotkey):
        self.app.register_hotkeys()
        try:
            if not self.winfo_exists():
                return
        except tk.TclError:
            return
        if hotkey and hotkey != "esc":
            self.hotkey_var.set(hotkey)
        self.capture_btn.config(text="Capturar", state="normal")

    def _test(self):
        path = self._file_path()
        if path is None:
            messagebox.showinfo("Testar", "Escolha um arquivo primeiro.", parent=self)
            return
        self.app.play_file(path, self.volume_var.get() / 100, self.name_var.get() or path.name)

    def _save(self):
        if self.new_files:
            self.result = {
                "files": list(self.new_files),
                "volume": self.volume_var.get() / 100,
            }
            self.destroy()
            return
        path = self._file_path()
        if path is None:
            messagebox.showerror("Cadastrar áudio", "Escolha um arquivo de áudio.", parent=self)
            return
        name = self.name_var.get().strip() or path.stem
        hotkey = hotkeys.normalize(self.hotkey_var.get())
        if hotkey:
            if not hotkeys.is_valid(hotkey):
                messagebox.showerror("Atalho inválido", f"'{hotkey}' não é um atalho válido.", parent=self)
                return
            owner = self.app.hotkey_owner(hotkey, exclude_id=self.sound["id"] if self.sound else None)
            if owner:
                messagebox.showerror("Atalho em uso", f"'{hotkey}' já está sendo usado por: {owner}", parent=self)
                return
        self.result = {
            "name": name,
            "hotkey": hotkey,
            "volume": self.volume_var.get() / 100,
            "new_src": self.new_file,
        }
        self.destroy()


# ============================================================== janela principal
class App:
    def __init__(self, root):
        self.root = root
        self.config = Config()
        self.player = audio.Player()
        self.mic = audio.MicPassthrough()
        self._mic_map = {}
        self.hotkeys = hotkeys.HotkeyManager()
        self._queue = queue.Queue()
        self._device_map = {}
        self._devices = []

        root.title("Memepad")
        root.geometry("780x500")
        root.minsize(640, 380)

        self.status_var = tk.StringVar()
        self.stop_var = tk.StringVar(value=self.config.data.get("stop_hotkey") or "")

        self._build_ui()
        self.refresh_devices()
        self.refresh_list()
        self.register_hotkeys()
        self.set_status(f"{len(self.config.sounds)} áudio(s) cadastrado(s).")

        root.protocol("WM_DELETE_WINDOW", self.on_close)
        self._poll_queue()
        self._update_progress()

    # ---------------------------------------------------------------- UI
    def _build_ui(self):
        root = self.root
        root.columnconfigure(0, weight=1)
        root.rowconfigure(1, weight=1)

        dev = ttk.LabelFrame(root, text="Dispositivos de saída", padding=8)
        dev.grid(row=0, column=0, sticky="ew", padx=8, pady=(8, 4))
        dev.columnconfigure(1, weight=1)

        ttk.Label(dev, text="Saída principal:").grid(row=0, column=0, sticky="w")
        self.output_cb = ttk.Combobox(dev, state="readonly")
        self.output_cb.grid(row=0, column=1, sticky="ew", padx=6, pady=2)
        self.output_cb.bind("<<ComboboxSelected>>", self._on_device_change)

        ttk.Label(dev, text="Monitor (ouvir junto):").grid(row=1, column=0, sticky="w")
        self.monitor_cb = ttk.Combobox(dev, state="readonly")
        self.monitor_cb.grid(row=1, column=1, sticky="ew", padx=6, pady=2)
        self.monitor_cb.bind("<<ComboboxSelected>>", self._on_device_change)

        ttk.Label(dev, text="Microfone (mixar na saída):").grid(row=2, column=0, sticky="w")
        self.mic_cb = ttk.Combobox(dev, state="readonly")
        self.mic_cb.grid(row=2, column=1, sticky="ew", padx=6, pady=2)
        self.mic_cb.bind("<<ComboboxSelected>>", self._on_device_change)

        ttk.Button(dev, text="Atualizar lista", padding=(10, 4),
                   command=lambda: self.refresh_devices(reinit=True)).grid(
            row=0, column=2, rowspan=3, sticky="ns", padx=(6, 0), pady=2)

        list_frame = ttk.Frame(root)
        list_frame.grid(row=1, column=0, sticky="nsew", padx=8, pady=4)
        list_frame.columnconfigure(0, weight=1)
        list_frame.rowconfigure(0, weight=1)

        cols = ("name", "hotkey", "volume", "file")
        self.tree = ttk.Treeview(list_frame, columns=cols, show="headings", selectmode="browse")
        for col, text, width, anchor in (
            ("name", "Nome", 220, "w"),
            ("hotkey", "Atalho", 130, "center"),
            ("volume", "Volume", 70, "center"),
            ("file", "Arquivo", 260, "w"),
        ):
            self.tree.heading(col, text=text)
            self.tree.column(col, width=width, anchor=anchor, stretch=(col in ("name", "file")))
        self.tree.grid(row=0, column=0, sticky="nsew")
        sb = ttk.Scrollbar(list_frame, orient="vertical", command=self.tree.yview)
        sb.grid(row=0, column=1, sticky="ns")
        self.tree.configure(yscrollcommand=sb.set)
        self.tree.bind("<Double-1>", lambda _e: self.play_selected())
        self.tree.bind("<Return>", lambda _e: self.play_selected())
        self.tree.bind("<Delete>", lambda _e: self.remove_sound())

        actions = ttk.Frame(root, padding=(8, 4))
        actions.grid(row=2, column=0, sticky="ew")
        for text, cmd in (
            ("Cadastrar áudio", self.add_sound),
            ("Editar", self.edit_sound),
            ("Remover", self.remove_sound),
            ("▶ Tocar", self.play_selected),
            ("■ Parar tudo", self.stop_all),
        ):
            ttk.Button(actions, text=text, command=cmd).pack(side="left", padx=(0, 6))

        ttk.Button(actions, text="Aplicar", command=self._apply_stop_hotkey).pack(side="right")
        ttk.Entry(actions, textvariable=self.stop_var, width=12).pack(side="right", padx=4)
        ttk.Label(actions, text="Atalho p/ parar:").pack(side="right")

        footer = ttk.Frame(root, relief="sunken")
        footer.grid(row=3, column=0, sticky="ew")
        footer.columnconfigure(0, weight=1)
        ttk.Label(footer, textvariable=self.status_var, anchor="w", padding=(6, 2)).grid(
            row=0, column=0, sticky="ew")
        self.time_var = tk.StringVar()
        ttk.Label(footer, textvariable=self.time_var, anchor="e", width=11).grid(
            row=0, column=1, sticky="e")
        self.progress = ttk.Progressbar(footer, orient="horizontal", length=180,
                                        mode="determinate", maximum=1000)
        self.progress.grid(row=0, column=2, sticky="e", padx=(4, 8), pady=2)

    # ------------------------------------------------------- thread-safety
    def post(self, fn):
        """Agenda fn para rodar na thread da interface."""
        self._queue.put(fn)

    def _poll_queue(self):
        try:
            while True:
                self._queue.get_nowait()()
        except queue.Empty:
            pass
        self.root.after(20, self._poll_queue)

    @staticmethod
    def _fmt_time(seconds):
        seconds = int(seconds)
        return f"{seconds // 60}:{seconds % 60:02d}"

    def _update_progress(self):
        """Atualiza a barra de progresso do rodapé com o som que está tocando."""
        prog = self.player.progress()
        if prog is None:
            self.progress["value"] = 0
            self.time_var.set("")
        else:
            elapsed, total = prog
            self.progress["value"] = 1000 * elapsed / total if total else 0
            self.time_var.set(f"{self._fmt_time(elapsed)} / {self._fmt_time(total)}")
        self.root.after(100, self._update_progress)

    def set_status(self, msg):
        self.post(lambda: self.status_var.set(msg))

    # ------------------------------------------------------------ devices
    def refresh_devices(self, reinit=False):
        if reinit:
            self.player.stop_all()
            self.mic.stop()
            try:
                audio.reinit()
            except Exception as exc:  # noqa: BLE001
                self.set_status(f"Erro ao recarregar dispositivos: {exc}")
        try:
            devices = audio.list_output_devices()
            default_idx = audio.default_output_index()
        except Exception as exc:  # noqa: BLE001
            devices, default_idx = [], -1
            self.set_status(f"Erro ao listar dispositivos: {exc}")
        try:
            mics = audio.list_input_devices()
        except Exception:  # noqa: BLE001
            mics = []
        self._mic_map = dict(mics)
        self.mic_cb["values"] = [NO_DEVICE] + [label for label, _ in mics]
        mic = self.config.data.get("mic_device")
        if mic not in self._mic_map:
            mic = None
        self.mic_cb.set(mic or NO_DEVICE)
        self.config.data["mic_device"] = mic

        self._device_map = dict(devices)
        labels = [label for label, _ in devices]
        self.output_cb["values"] = labels
        self.monitor_cb["values"] = [NO_DEVICE] + labels

        out = self.config.data.get("output_device")
        if out not in self._device_map:
            if out:
                self.set_status(f'Dispositivo "{out}" não encontrado; usando o padrão.')
            out = next((label for label, idx in devices if idx == default_idx), labels[0] if labels else "")
        mon = self.config.data.get("monitor_device")
        if mon not in self._device_map:
            mon = None

        self.output_cb.set(out)
        self.monitor_cb.set(mon or NO_DEVICE)
        self.config.data["output_device"] = out or None
        self.config.data["monitor_device"] = mon
        self.config.save()
        self._update_device_cache()
        if reinit:
            self.set_status(f"{len(labels)} dispositivo(s) de saída encontrado(s).")

    def _on_device_change(self, _event=None):
        mon = self.monitor_cb.get()
        self.config.data["output_device"] = self.output_cb.get() or None
        self.config.data["monitor_device"] = None if mon == NO_DEVICE else mon
        mic = self.mic_cb.get()
        self.config.data["mic_device"] = None if mic == NO_DEVICE else mic
        self.config.save()
        self._update_device_cache()

    def _update_mic(self):
        """Liga/desliga o repasse do microfone para a saída principal."""
        self.mic.stop()
        mic_idx = self._mic_map.get(self.config.data.get("mic_device"))
        out_idx = self._device_map.get(self.config.data.get("output_device"))
        if mic_idx is None or out_idx is None:
            return
        try:
            self.mic.start(mic_idx, out_idx)
            self.set_status(f'Microfone "{self.config.data["mic_device"]}" → '
                            f'"{self.config.data["output_device"]}"')
        except Exception as exc:  # noqa: BLE001
            self.set_status(f"Erro ao abrir o microfone: {exc}")

    def _update_device_cache(self):
        idxs = []
        for label in (self.config.data.get("output_device"), self.config.data.get("monitor_device")):
            idx = self._device_map.get(label)
            if idx is not None and idx not in idxs:
                idxs.append(idx)
        self._devices = idxs
        self._update_mic()

    # ------------------------------------------------------------ hotkeys
    def hotkey_owner(self, hotkey, exclude_id=None, check_stop=True):
        if check_stop and hotkey == hotkeys.normalize(self.config.data.get("stop_hotkey")):
            return "Parar tudo"
        for s in self.config.sounds:
            if s["id"] != exclude_id and s.get("hotkey") == hotkey:
                return s["name"]
        return None

    def register_hotkeys(self):
        mapping = {}
        for s in self.config.sounds:
            if s.get("hotkey"):
                mapping[s["hotkey"]] = (lambda sid=s["id"]: self.post(lambda: self.play_sound(sid)))
        stop = self.config.data.get("stop_hotkey")
        if stop:
            mapping[stop] = self.player.stop_all
        errors = self.hotkeys.set_hotkeys(mapping)
        if errors:
            self.set_status("Não consegui registrar: " + ", ".join(errors))

    def _apply_stop_hotkey(self):
        hk = hotkeys.normalize(self.stop_var.get())
        if hk:
            if not hotkeys.is_valid(hk):
                messagebox.showerror("Atalho inválido", f"'{hk}' não é um atalho válido.")
                return
            owner = self.hotkey_owner(hk, check_stop=False)
            if owner:
                messagebox.showerror("Atalho em uso", f"'{hk}' já está sendo usado por: {owner}")
                return
        self.config.data["stop_hotkey"] = hk
        self.config.save()
        self.stop_var.set(hk)
        self.register_hotkeys()
        self.set_status(f"Atalho para parar: {hk or '(nenhum)'}")

    # ----------------------------------------------------------- playback
    def play_file(self, path, volume, name=None):
        devices = list(self._devices)
        if not devices:
            self.set_status("Nenhum dispositivo de saída selecionado.")
            return
        label = name or Path(path).name

        def worker():
            try:
                if self.player.play(path, devices, volume):
                    self.set_status(f"Tocando: {label}")
            except Exception as exc:  # noqa: BLE001
                self.set_status(f"Erro ao tocar {label}: {exc}")

        threading.Thread(target=worker, daemon=True).start()

    def play_sound(self, sound_id):
        sound = self.config.get_sound(sound_id)
        if sound is None:
            return
        path = Config.sound_path(sound)
        if not path.exists():
            self.set_status(f"Arquivo não encontrado: {path}")
            return
        self.play_file(path, sound["volume"], sound["name"])

    def play_selected(self):
        sel = self.tree.selection()
        if sel:
            self.play_sound(sel[0])

    def stop_all(self):
        self.player.stop_all()
        self.set_status("Parado.")

    # ------------------------------------------------------------- CRUD
    def refresh_list(self):
        selected = self.tree.selection()
        self.tree.delete(*self.tree.get_children())
        for s in self.config.sounds:
            path = Config.sound_path(s)
            self.tree.insert("", "end", iid=s["id"], values=(
                s["name"],
                s.get("hotkey") or "—",
                f'{round(s["volume"] * 100)}%',
                str(path) if path.exists() else f'{path} (não encontrado)',
            ))
        if selected and self.tree.exists(selected[0]):
            self.tree.selection_set(selected[0])

    def _selected_sound(self):
        sel = self.tree.selection()
        if not sel:
            messagebox.showinfo("Memepad", "Selecione um áudio na lista.")
            return None
        return self.config.get_sound(sel[0])

    def add_sound(self):
        dlg = SoundDialog(self)
        self.root.wait_window(dlg)
        if not dlg.result:
            return
        r = dlg.result
        if "files" in r:
            sounds = self.config.add_sounds(r["files"], r["volume"])
            self.refresh_list()
            if sounds:
                self.tree.selection_set(sounds[-1]["id"])
                self.tree.see(sounds[-1]["id"])
            self.set_status(f"{len(sounds)} áudio(s) cadastrado(s).")
            return
        try:
            sound = self.config.add_sound(r["name"], r["new_src"], r["hotkey"], r["volume"])
        except OSError as exc:
            messagebox.showerror("Erro", f"Não consegui cadastrar o arquivo:\n{exc}")
            return
        self.refresh_list()
        self.tree.selection_set(sound["id"])
        self.register_hotkeys()
        self.set_status(f'"{sound["name"]}" cadastrado.')

    def edit_sound(self):
        sound = self._selected_sound()
        if not sound:
            return
        dlg = SoundDialog(self, sound)
        self.root.wait_window(dlg)
        if not dlg.result:
            return
        r = dlg.result
        try:
            self.config.update_sound(sound["id"], r["name"], r["hotkey"], r["volume"], r["new_src"])
        except OSError as exc:
            messagebox.showerror("Erro", f"Não consegui copiar o arquivo:\n{exc}")
            return
        self.refresh_list()
        self.register_hotkeys()
        self.set_status(f'"{r["name"]}" atualizado.')

    def remove_sound(self):
        sound = self._selected_sound()
        if not sound:
            return
        if not messagebox.askyesno(
            "Remover", f'Remover "{sound["name"]}" da lista?\nO arquivo de áudio original não será apagado.'):
            return
        self.config.remove_sound(sound["id"])
        self.refresh_list()
        self.register_hotkeys()
        self.set_status(f'"{sound["name"]}" removido.')

    # ------------------------------------------------------------ fechar
    def on_close(self):
        self.hotkeys.shutdown()
        self.player.stop_all()
        self.mic.stop()
        self.root.destroy()


def main():
    try:  # deixa a interface nítida em telas com escala no Windows
        from ctypes import windll
        windll.shcore.SetProcessDpiAwareness(1)
    except Exception:  # noqa: BLE001
        pass
    root = tk.Tk()
    root_dir = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parent.parent))
    icon = root_dir / "assets" / "icon.ico"
    if icon.exists():
        try:
            root.iconbitmap(default=str(icon))
        except tk.TclError:
            pass
    App(root)
    root.mainloop()
