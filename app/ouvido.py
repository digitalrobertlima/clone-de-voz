"""Escuta: transcreve a gravação de referência e confere se o clone falou o texto certo."""
import difflib
import re
import threading
import unicodedata

import numpy as np

from . import modelos
from .audio import TAXA, reamostrar
from .base import nucleos

_modelo, _trava = None, threading.Lock()


def ouvir(x, palavras=False):
    """Transcreve. Devolve [(início, fim, texto)] por frase, ou por palavra."""
    global _modelo
    with _trava:
        if _modelo is None:
            from faster_whisper import WhisperModel  # demora a carregar: só quando precisa

            casa = modelos.arquivo("ouvido").parent
            _modelo = WhisperModel(str(casa), device="cpu", compute_type="int8", cpu_threads=nucleos())
        partes, _ = _modelo.transcribe(reamostrar(x, TAXA, 16000), language="pt", beam_size=3, word_timestamps=palavras,
                                       condition_on_previous_text=False)
        if palavras:
            return [(p.start, p.end, p.word) for f in partes for p in f.words or []]
        return [(f.start, f.end, f.text.strip()) for f in partes]


def simples(t):
    t = unicodedata.normalize("NFD", t.lower())
    return re.sub(r"[^a-z0-9 ]+", " ", "".join(c for c in t if not unicodedata.combining(c))).split()


def parecido(pedido, ouvido):
    """De 0 a 1: quanto do texto pedido foi ouvido. Compara letras, porque o ouvido também erra a grafia."""
    a, b = "".join(simples(pedido)), "".join(simples(ouvido))
    return round(difflib.SequenceMatcher(None, a, b, autojunk=False).ratio(), 2) if a else 1.0


def conferir(x, falado):
    from .texto import por_extenso

    texto = " ".join(p[2] for p in ouvir(np.asarray(x, np.float32)))
    # O ouvido escreve "32" quando ouve "trinta e dois"; volta para palavras antes de comparar.
    return max(parecido(falado, texto), parecido(por_extenso(falado), por_extenso(texto))), texto


def soltar():
    global _modelo
    with _trava:
        _modelo = None
