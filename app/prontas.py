"""Vozes prontas e leves: não clonam ninguém e respondem quase na hora."""
import json
import threading
import unicodedata

import numpy as np

from . import modelos
from .base import nucleos
from .texto import frases

VOZES = {
    "santa": {"nome": "Santa", "item": "kokoro", "numero": "pm_santa", "sobre": "Homem, voz de locutor"},
    "alex": {"nome": "Alex", "item": "kokoro", "numero": "pm_alex", "sobre": "Homem, tom neutro"},
    "dora": {"nome": "Dora", "item": "kokoro", "numero": "pf_dora", "sobre": "Mulher, tom claro"},
    "cadu": {"nome": "Cadu", "item": "piper-cadu", "sobre": "Homem, narração natural"},
    "jeff": {"nome": "Jeff", "item": "piper-jeff", "sobre": "Homem jovem"},
}
_abertas, _trava = {}, threading.Lock()


def _abrir(item):
    if item not in _abertas:
        _abertas.clear()  # uma por vez na memória
        modelo = modelos.arquivo(item)
        if item == "kokoro":
            from kokoro_onnx import Kokoro

            _abertas[item] = Kokoro(str(modelo), str(modelo.with_name("voices-v1.0.bin")))
        else:
            _abertas[item] = Piper(modelo)
    return _abertas[item]


class Piper:
    """Voz do Piper direto no onnxruntime: texto, fonemas, números, som."""

    def __init__(self, modelo):
        import espeakng_loader
        import onnxruntime
        from phonemizer.backend.espeak.wrapper import EspeakWrapper

        EspeakWrapper.set_library(espeakng_loader.get_library_path())
        EspeakWrapper.set_data_path(espeakng_loader.get_data_path())
        o = onnxruntime.SessionOptions()
        o.intra_op_num_threads = nucleos()
        self.rede = onnxruntime.InferenceSession(str(modelo), o, providers=["CPUExecutionProvider"])
        c = json.loads(modelo.with_name(modelo.name + ".json").read_text("utf-8"))
        self.mapa, self.taxa, i = c["phoneme_id_map"], c["audio"]["sample_rate"], c["inference"]
        self.escalas = np.array([i["noise_scale"], i["length_scale"], i["noise_w"]], np.float32)

    def falar(self, texto):
        from phonemizer import phonemize

        partes = []
        for f in frases(texto):
            fonemas = phonemize(f, language="pt-br", backend="espeak", with_stress=True, preserve_punctuation=True, strip=True)
            nums = [*self.mapa["^"], *self.mapa["_"]]
            for c in unicodedata.normalize("NFD", fonemas):
                if c in self.mapa:
                    nums += [*self.mapa[c], *self.mapa["_"]]
            nums += self.mapa["$"]
            som = self.rede.run(None, {"input": np.array([nums], np.int64), "input_lengths": np.array([len(nums)], np.int64),
                                       "scales": self.escalas})[0]
            partes += [som.squeeze().astype(np.float32), np.zeros(self.taxa // 4, np.float32)]
        return np.concatenate(partes[:-1]) if partes else np.zeros(0, np.float32), self.taxa


def falar(texto, voz):
    v = VOZES[voz]
    with _trava:
        fala = _abrir(v["item"])
        return fala.create(texto, voice=v["numero"], speed=1.0, lang="pt-br") if v["item"] == "kokoro" else fala.falar(texto)
