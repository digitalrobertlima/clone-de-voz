"""Pastas, ajustes e pequenas ajudas usadas por todo o app."""
import json
import os
import sys
import threading
from pathlib import Path

import psutil

VERSAO = "1.0.0"
RAIZ = Path(__file__).resolve().parent.parent
# Fora do repositório de propósito: assim nenhum áudio vai parar no GitHub por engano.
DADOS = Path(os.environ.get("CLONE_DADOS") or Path.home() / "clone-de-voz-dados")
WINDOWS = sys.platform == "win32"
SEM_JANELA = 0x08000000 if WINDOWS else 0  # CREATE_NO_WINDOW
CALMO = 0x00004000 if WINDOWS else 0  # BELOW_NORMAL_PRIORITY_CLASS

_trava = threading.RLock()

PADRAO = {
    "forca": "normal",
    "conferir": True,
    "tentativas_frase": 1,
    "tentativas_pergunta": 2,
    "numeros": True,
    "dicionario": [],
    "ritmo_medido": {},
    "boas_vindas": False,
}


class Recusa(Exception):
    """Um erro para mostrar à pessoa, já em português claro."""

    def __init__(self, texto, codigo=400):
        super().__init__(texto)
        self.codigo = codigo


def pasta(*partes):
    p = DADOS.joinpath(*partes)
    p.mkdir(parents=True, exist_ok=True)
    return p


def ler(arquivo, padrao=None):
    try:
        return json.loads(Path(arquivo).read_text("utf-8"))
    except (OSError, ValueError):
        return padrao


def gravar(arquivo, dado):
    """Grava num arquivo ao lado e troca no fim: se faltar luz, o antigo continua inteiro."""
    arquivo = Path(arquivo)
    with _trava:
        lado = arquivo.with_name(arquivo.name + ".novo")
        lado.write_text(json.dumps(dado, ensure_ascii=False, indent=1), "utf-8")
        os.replace(lado, arquivo)


def ajustes():
    return PADRAO | (ler(pasta() / "ajustes.json") or {})


def mudar_ajustes(**novos):
    with _trava:
        a = ajustes() | novos
        gravar(pasta() / "ajustes.json", a)
        return a


def nucleos():
    """Linhas de trabalho do motor. Um núcleo real rende mais que dois virtuais."""
    reais = psutil.cpu_count(logical=False) or max(1, (os.cpu_count() or 2) // 2)
    return {"leve": max(1, reais // 2), "normal": max(1, reais - 1), "forte": reais}.get(ajustes()["forca"], reais)
