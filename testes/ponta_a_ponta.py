"""Liga o app de verdade, clona uma voz e confere o resultado. A voz de referência é a do Piper: ninguém é gravado.

Uso: python testes/ponta_a_ponta.py motor-1-windows.zip
"""
import json
import os
import subprocess
import sys
import tempfile
import time
import urllib.request
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ))
os.environ.setdefault("CLONE_DADOS", tempfile.mkdtemp(prefix="clone-"))
PORTA = 8799
BASE = f"http://localhost:{PORTA}"

import psutil  # noqa: E402

from app import audio, modelos, prontas  # noqa: E402

REFERENCIA = "Naquela noite, a rua estava vazia e o telefone tocou três vezes. Ela atendeu devagar, sem dizer nada. Quem estava do outro lado da linha?"
TEXTO = "O teste do computador começou agora.\n\nVocê consegue ouvir a minha voz?"


def pedir(caminho, dado=None, **corpo):
    p = urllib.request.Request(BASE + caminho, dado if dado is not None else json.dumps(corpo).encode(), {"X-Clone": "1"})
    with urllib.request.urlopen(p, timeout=600) as r:
        return json.load(r)


def pegar(caminho):
    with urllib.request.urlopen(BASE + caminho, timeout=60) as r:
        return r.read()


def main(pacote):
    casa = modelos.lugar("motor")
    casa.mkdir(parents=True, exist_ok=True)
    modelos.extrair(Path(pacote), casa)
    (casa / "pronto").write_text("ok")

    app = subprocess.Popen([sys.executable, "-m", "app", "--sem-navegador", "--porta", str(PORTA)], cwd=RAIZ)
    try:
        for _ in range(60):
            try:
                pegar("/api/estado")
                break
            except OSError:
                time.sleep(1)
        pedir("/api/baixar", itens=["decodificador", "clone-rapido", "ouvido", "piper-cadu"])
        while baixando := [m for m in json.loads(pegar("/api/estado"))["modelos"] if m["andamento"]]:
            erros = [m for m in baixando if m["andamento"]["erro"]]
            assert not erros, erros
            time.sleep(2)

        som, taxa = prontas.falar(REFERENCIA, "cadu")
        arquivo = Path(os.environ["CLONE_DADOS"]) / "referencia.wav"
        audio.gravar_wav(arquivo, som, taxa)
        r = pedir("/api/enviar?canal=misto", arquivo.read_bytes())
        assert r["ouvido"] and r["texto"], r
        voz = pedir("/api/criar-voz", rascunho=r["rascunho"], nome="Voz de teste", fala=r["fala"], timbre=r["timbre"], texto=r["texto"], autorizo=True)["id"]
        pedir("/api/ajustar", tentativas_pergunta=1, forca="forte")

        inicio = time.time()
        ident = pedir("/api/falar", texto=TEXTO, opcoes={"voz": voz, "qualidade": "rapido", "formato": "mp3"})["id"]
        while (t := json.loads(pegar(f"/api/audio/{ident}")))["estado"] in ("fila", "falando"):
            time.sleep(1)
        gasto = time.time() - inicio
        assert t["estado"] == "pronto", t["erro"]
        for x in t["trechos"]:
            print(x["falado"], [(k["jeito"], k["nota"], k["ouviu"]) for k in x["tentativas"]])
            assert max(k["nota"] for k in x["tentativas"]) > 0.7, x
        assert [x["tentativas"][0]["jeito"] for x in t["trechos"]] == ["timbre", "texto"]
        assert len(pegar(f"/som/audio/{ident}/{t['final']}")) > 10_000
        assert b"-->" in pegar(f"/som/audio/{ident}/legenda.srt")
        print(f"Pronto: {t['duracao']} s de áudio em {gasto:.0f} s, neste computador do GitHub.")

        # Fechar o app à força não pode deixar o motor aberto comendo memória.
        motores = [p for p in psutil.Process(app.pid).children(recursive=True) if p.name().startswith("tts-server")]
        assert motores, "o motor devia estar aberto"
        if sys.platform == "win32":
            app.kill()
            psutil.wait_procs(motores, timeout=15)
            assert not any(p.is_running() for p in motores), "o motor ficou aberto"
            print("Fechou o app, fechou o motor.")
    finally:
        for p in psutil.Process(app.pid).children(recursive=True) if app.poll() is None else []:
            p.kill()
        app.kill()


if __name__ == "__main__":
    main(sys.argv[1])
