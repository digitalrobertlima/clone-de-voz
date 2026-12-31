"""Conversa com o motor de clonagem (tts-server, do qwentts.cpp), que roda só neste computador."""
import base64
import http.client
import io
import json
import os
import socket
import subprocess
import threading
import time
import wave

import numpy as np

from . import modelos
from .base import CALMO, SEM_JANELA, WINDOWS, Recusa, nucleos, pasta

DESCANSO = 600  # segundos parado até devolver a memória


def _amarrar(processo):
    """No Windows, liga o motor à vida deste programa: fechou a janela preta, o motor fecha junto."""
    if not WINDOWS:
        return None
    import ctypes
    from ctypes import wintypes

    class Basico(ctypes.Structure):
        _fields_ = [("a", ctypes.c_int64), ("b", ctypes.c_int64), ("LimitFlags", wintypes.DWORD), ("c", ctypes.c_size_t), ("d", ctypes.c_size_t),
                    ("e", wintypes.DWORD), ("f", ctypes.c_size_t), ("g", wintypes.DWORD), ("h", wintypes.DWORD)]

    class Completo(ctypes.Structure):
        _fields_ = [("Basico", Basico), ("Contas", ctypes.c_uint64 * 6), ("i", ctypes.c_size_t), ("j", ctypes.c_size_t), ("k", ctypes.c_size_t), ("l", ctypes.c_size_t)]

    k = ctypes.WinDLL("kernel32", use_last_error=True)
    k.CreateJobObjectW.restype = wintypes.HANDLE
    k.CreateJobObjectW.argtypes = [ctypes.c_void_p, wintypes.LPCWSTR]
    k.SetInformationJobObject.argtypes = [wintypes.HANDLE, ctypes.c_int, ctypes.c_void_p, wintypes.DWORD]
    k.AssignProcessToJobObject.argtypes = [wintypes.HANDLE, wintypes.HANDLE]
    grupo = k.CreateJobObjectW(None, None)
    regra = Completo()
    regra.Basico.LimitFlags = 0x2000  # JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE
    certo = k.SetInformationJobObject(grupo, 9, ctypes.byref(regra), ctypes.sizeof(regra)) and k.AssignProcessToJobObject(grupo, int(processo._handle))
    if not certo:
        print("Aviso: se fechar esta janela no meio de um áudio, o motor pode continuar aberto.")
    return grupo


class Cancelado(Exception):
    pass


class Motor:
    """Um modelo de cada vez na memória. Trocar de modelo é fechar um processo e abrir outro."""

    def __init__(self):
        self.trava = threading.RLock()
        self.processo = self.modelo = self.porta = self.linhas = None
        self.vozes = set()
        self.cancelar = threading.Event()
        self.uso = time.time()
        threading.Thread(target=self._vigiar, daemon=True).start()

    def _vigiar(self):
        while True:
            time.sleep(20)
            if self.processo and time.time() - self.uso > DESCANSO and self.trava.acquire(blocking=False):
                try:
                    self.fechar()
                finally:
                    self.trava.release()

    def fechar(self):
        p, self.processo, self.modelo = self.processo, None, None
        self.vozes = set()
        if p and p.poll() is None:
            p.kill()
            p.wait(10)

    def parar(self):
        """Interrompe o que está sendo falado agora."""
        self.cancelar.set()
        p = self.processo
        if p and p.poll() is None:
            p.kill()

    def _abrir(self, modelo):
        linhas = nucleos()
        if self.processo and self.processo.poll() is None and (self.modelo, self.linhas) == (modelo, linhas):
            return
        self.fechar()
        modelos.arquivo("motor")
        programa = modelos.lugar("motor") / ("tts-server.exe" if WINDOWS else "tts-server")
        with socket.socket() as s:
            s.bind(("127.0.0.1", 0))
            self.porta = s.getsockname()[1]
        diario = pasta("diario") / "motor.txt"
        with open(diario, "wb") as saida:
            self.processo = subprocess.Popen(
                [str(programa), "--model", str(modelos.arquivo(modelo)), "--codec", str(modelos.arquivo("decodificador")),
                 "--host", "127.0.0.1", "--port", str(self.porta), "--lang", "portuguese"],
                stdin=subprocess.DEVNULL, stdout=saida, stderr=saida, creationflags=SEM_JANELA | CALMO,
                env=os.environ | {"QWEN_THREADS": str(linhas), "QWEN_REF_SEED": "25"},
            )
        self.grupo = _amarrar(self.processo)
        self.modelo, self.linhas = modelo, linhas
        limite = time.time() + 180
        while time.time() < limite:
            if self.cancelar.is_set():
                self.fechar()
                raise Cancelado
            if self.processo.poll() is not None:
                break
            try:
                if self._pedir("GET", "/health", espera=2)[0] == 200:
                    return
            except OSError:
                time.sleep(0.25)
        self.fechar()
        fim = diario.read_text("utf-8", "replace").strip().splitlines()[-1:] or ["sem detalhes"]
        raise Recusa(f"O motor não abriu: {fim[0][:200]}")

    def _pedir(self, metodo, caminho, corpo=None, espera=1800):
        c = http.client.HTTPConnection("127.0.0.1", self.porta, timeout=espera)
        try:
            c.request(metodo, caminho, json.dumps(corpo).encode() if corpo is not None else None, {"Content-Type": "application/json"})
            r = c.getresponse()
            return r.status, r.read()
        except http.client.HTTPException as e:
            raise OSError(str(e)) from None
        finally:
            c.close()

    def falar(self, texto, modelo, referencia=None, transcricao="", descricao="", semente=1, emocao=0.9, limite=600):
        """Devolve (áudio, taxa). referencia é um WAV; com transcricao, o clone também copia o jeito de falar."""
        with self.trava:
            if self.cancelar.is_set():
                raise Cancelado
            self.uso = time.time()
            corpo = {"input": texto, "language": "portuguese", "response_format": "wav", "seed": int(semente),
                     "temperature": float(emocao), "subtalker_temperature": float(emocao), "max_new_tokens": int(limite)}
            try:
                self._abrir(modelo)
                if referencia:
                    ficha = f"{referencia.parent.name}-{referencia.stem}-{referencia.stat().st_mtime_ns}-{'texto' if transcricao else 'timbre'}-{hash(transcricao) & 0xffffff:x}"
                    if ficha not in self.vozes:
                        voz = {"name": ficha, "ref_text": transcricao, "wav_b64": base64.b64encode(referencia.read_bytes()).decode()}
                        self._conferir(*self._pedir("POST", "/v1/audio/voices", voz))
                        self.vozes.add(ficha)
                    corpo["voice"] = ficha
                if descricao:
                    corpo["instructions"] = descricao
                dado = self._conferir(*self._pedir("POST", "/v1/audio/speech", corpo))
            except OSError:
                if self.cancelar.is_set():
                    raise Cancelado from None
                self.fechar()
                raise Recusa("O motor fechou no meio da fala. Pode ser falta de memória: feche outros programas e tente de novo.") from None
            finally:
                self.uso = time.time()
        with wave.open(io.BytesIO(dado)) as w:
            taxa = w.getframerate()
            # Lê até o fim: em resposta contínua o cabeçalho pode não saber o tamanho.
            x = np.frombuffer(w.readframes(w.getnframes()), np.int16).astype(np.float32) / 32768
        return x, taxa

    @staticmethod
    def _conferir(codigo, dado):
        if codigo != 200:
            try:
                motivo = json.loads(dado)["error"]["message"]
            except (ValueError, KeyError, TypeError):
                motivo = f"erro {codigo}"
            raise Recusa(f"O motor recusou: {motivo}")
        return dado


motor = Motor()
