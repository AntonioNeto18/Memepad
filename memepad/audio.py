"""Reprodução de áudio em um ou mais dispositivos de saída."""

import os
import sys
import threading
import time
from pathlib import Path

import numpy as np
import sounddevice as sd
import soundfile as sf


# ------------------------------------------------------------------ devices
def _preferred_hostapi():
    """No Windows usa só o MME (mais compatível e evita nomes duplicados)."""
    if sys.platform != "win32":
        return None
    for i, h in enumerate(sd.query_hostapis()):
        if h["name"] == "MME":
            return i
    return None


def list_output_devices():
    """Retorna lista de (nome_exibido, indice) dos dispositivos de saída."""
    hostapis = sd.query_hostapis()
    preferred = _preferred_hostapi()
    result, seen = [], {}
    for idx, dev in enumerate(sd.query_devices()):
        if dev["max_output_channels"] <= 0:
            continue
        if preferred is not None and dev["hostapi"] != preferred:
            continue
        if preferred is not None:
            label = dev["name"]
        else:
            label = f'{dev["name"]} [{hostapis[dev["hostapi"]]["name"]}]'
        if label in seen:
            seen[label] += 1
            label = f"{label} ({seen[label]})"
        else:
            seen[label] = 1
        result.append((label, idx))
    return result


def list_input_devices():
    """Retorna lista de (nome_exibido, indice) dos dispositivos de entrada (microfones)."""
    hostapis = sd.query_hostapis()
    preferred = _preferred_hostapi()
    result, seen = [], {}
    for idx, dev in enumerate(sd.query_devices()):
        if dev["max_input_channels"] <= 0:
            continue
        if preferred is not None and dev["hostapi"] != preferred:
            continue
        if "Sound Mapper" in dev["name"]:
            continue
        if preferred is not None:
            label = dev["name"]
        else:
            label = f'{dev["name"]} [{hostapis[dev["hostapi"]]["name"]}]'
        if label in seen:
            seen[label] += 1
            label = f"{label} ({seen[label]})"
        else:
            seen[label] = 1
        result.append((label, idx))
    return result


def default_output_index():
    preferred = _preferred_hostapi()
    if preferred is not None:
        return sd.query_hostapis(preferred)["default_output_device"]
    try:
        return sd.default.device[1]
    except (TypeError, IndexError):
        return -1


def reinit():
    """Recarrega a lista de dispositivos do PortAudio (ex.: plugou um fone)."""
    sd._terminate()
    sd._initialize()


def check_file(path):
    """Lança exceção se o arquivo não puder ser lido."""
    sf.info(str(path))


# ------------------------------------------------------------ processamento
def _resample(data, sr_from, sr_to):
    if sr_from == sr_to or len(data) == 0:
        return data
    n_out = max(1, int(round(len(data) * sr_to / sr_from)))
    x_old = np.arange(len(data))
    x_new = np.linspace(0, len(data) - 1, n_out)
    return np.stack(
        [np.interp(x_new, x_old, data[:, c]) for c in range(data.shape[1])], axis=1
    ).astype(np.float32)


def _match_channels(data, channels):
    current = data.shape[1]
    if current == channels:
        return data
    if current == 1:
        return np.repeat(data, channels, axis=1)
    if channels == 1:
        return data.mean(axis=1, keepdims=True)
    if current > channels:
        return data[:, :channels]
    out = np.zeros((len(data), channels), dtype=np.float32)
    out[:, :current] = data
    return out


# -------------------------------------------------------------------- player
class Player:
    COOLDOWN = 1.0  # segundos sem aceitar novo "tocar" após tocar/parar (anti-spam)

    def __init__(self):
        self._lock = threading.Lock()
        self._gate = threading.Lock()  # serializa os pedidos de tocar
        self._streams = []
        self._cache = {}
        self._last_action = float("-inf")
        self._stop_gen = 0
        self._current = None  # (pos, total_frames, samplerate) do som atual

    def _prepare(self, path, device):
        info = sd.query_devices(device)
        samplerate = int(info["default_samplerate"])
        channels = max(1, min(2, info["max_output_channels"]))
        key = (str(path), os.path.getmtime(path), samplerate, channels)
        data = self._cache.get(key)
        if data is None:
            raw, file_sr = sf.read(str(path), dtype="float32", always_2d=True)
            data = _match_channels(_resample(raw, file_sr, samplerate), channels)
            data = np.ascontiguousarray(data, dtype=np.float32)
            if len(self._cache) > 32:
                self._cache.clear()
            self._cache[key] = data
        return data, samplerate, channels, info["name"]

    def _play_on(self, path, device, volume):
        data, samplerate, channels, _ = self._prepare(path, device)
        pos = [0]

        def callback(outdata, frames, time_info, status):
            start = pos[0]
            chunk = data[start:start + frames]
            n = len(chunk)
            pos[0] = start + n
            if n:
                np.clip(chunk * volume, -1.0, 1.0, out=outdata[:n])
            if n < frames:
                outdata[n:] = 0
                raise sd.CallbackStop

        stream = sd.OutputStream(
            device=device,
            samplerate=samplerate,
            channels=channels,
            dtype="float32",
            callback=callback,
        )
        with self._lock:
            self._streams.append(stream)
        stream.start()
        return pos, len(data), samplerate

    def play(self, path, devices, volume):
        """Toca o arquivo em todos os dispositivos da lista (índices).

        Interrompe o que estiver tocando antes. Se ainda estiver dentro do
        cooldown (1 s desde o último tocar/parar), o pedido é ignorado e
        retorna False."""
        if not self._gate.acquire(blocking=False):
            return False  # outro pedido de tocar ainda está sendo preparado
        try:
            now = time.monotonic()
            if now - self._last_action < self.COOLDOWN:
                return False
            self._last_action = now
            self._stop_streams()
            gen = self._stop_gen
            path = Path(path)
            errors = []
            for dev in devices:
                try:
                    tracked = self._play_on(path, dev, volume)
                    if self._current is None:
                        self._current = tracked  # acompanha o 1º dispositivo que abriu
                except Exception as exc:  # noqa: BLE001 - mostra qualquer erro na GUI
                    try:
                        name = sd.query_devices(dev)["name"]
                    except Exception:  # noqa: BLE001
                        name = str(dev)
                    errors.append(f"{name}: {exc}")
            if gen != self._stop_gen:
                # "parar" chegou enquanto preparava: não deixa tocar
                self._stop_streams()
            if errors:
                raise RuntimeError("; ".join(errors))
            return True
        finally:
            self._gate.release()

    def stop_all(self):
        """Para tudo na hora e inicia o cooldown de 1 s para tocar de novo."""
        self._last_action = time.monotonic()
        self._stop_gen += 1
        self._stop_streams()

    def progress(self):
        """Retorna (segundos_tocados, duracao_total) do som atual, ou None
        se nada estiver tocando."""
        cur = self._current
        if cur is None:
            return None
        pos, total, samplerate = cur
        done = pos[0]
        if done >= total:
            return None
        return done / samplerate, total / samplerate

    def _stop_streams(self):
        self._current = None
        with self._lock:
            streams, self._streams = self._streams, []
        for s in streams:
            try:
                s.abort()
                s.close()
            except sd.PortAudioError:
                pass


# ------------------------------------------------------------ mic → saída
class MicPassthrough:
    """Captura o microfone e repassa continuamente para um dispositivo de saída
    (ex.: CABLE Input). O Windows mistura esse fluxo com os áudios tocados,
    então quem escuta o CABLE Output ouve sua voz + os sons ao mesmo tempo."""

    MAX_BUFFER = 0.12  # segundos; acima disso descarta para não acumular atraso

    def __init__(self):
        self._in = None
        self._out = None
        self._buf = np.zeros((0, 1), dtype=np.float32)
        self._lock = threading.Lock()
        self.gain = 1.0

    @property
    def running(self):
        return self._in is not None

    def start(self, mic_device, out_device, gain=1.0):
        self.stop()
        self.gain = gain
        out_info = sd.query_devices(out_device)
        in_info = sd.query_devices(mic_device)
        sr = int(out_info["default_samplerate"])
        out_ch = max(1, min(2, out_info["max_output_channels"]))
        in_ch = max(1, min(2, in_info["max_input_channels"]))
        max_frames = int(sr * self.MAX_BUFFER)
        self._buf = np.zeros((0, out_ch), dtype=np.float32)

        def in_cb(indata, frames, time_info, status):
            chunk = _match_channels(indata.astype(np.float32, copy=True), out_ch)
            with self._lock:
                buf = np.concatenate((self._buf, chunk))
                if len(buf) > max_frames:
                    buf = buf[-max_frames:]
                self._buf = buf

        def out_cb(outdata, frames, time_info, status):
            with self._lock:
                n = min(frames, len(self._buf))
                chunk = self._buf[:n]
                self._buf = self._buf[n:]
            if n:
                np.clip(chunk * self.gain, -1.0, 1.0, out=outdata[:n])
            if n < frames:
                outdata[n:] = 0

        try:
            self._in = sd.InputStream(device=mic_device, samplerate=sr, channels=in_ch,
                                      dtype="float32", callback=in_cb, latency="low")
            self._out = sd.OutputStream(device=out_device, samplerate=sr, channels=out_ch,
                                        dtype="float32", callback=out_cb, latency="low")
            self._in.start()
            self._out.start()
        except Exception:
            self.stop()
            raise

    def stop(self):
        for attr in ("_in", "_out"):
            s = getattr(self, attr)
            setattr(self, attr, None)
            if s is not None:
                try:
                    s.abort()
                    s.close()
                except sd.PortAudioError:
                    pass
