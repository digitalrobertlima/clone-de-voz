"""Cadastro de vozes: da gravação crua às duas referências que o clone usa.

timbre.wav  até 25 s, para a narração (copia só o timbre)
fala.wav    5 a 13 s com a transcrição exata, para perguntas (copia também o jeito de falar)
"""
import re
import secrets
import shutil
import time

from . import audio, modelos, ouvido, prontas
from .audio import TAXA
from .base import Recusa, gravar, ler, pasta

IDENT = re.compile(r"[a-z0-9]{8}")


def casa(ident):
    p = pasta("vozes") / str(ident)
    if not IDENT.fullmatch(str(ident)) or not (p / "voz.json").exists():
        raise Recusa("Não achei essa voz.", 404)
    return p


def minhas():
    v = [ler(p) for p in pasta("vozes").glob("*/voz.json")]
    return sorted((x for x in v if x), key=lambda x: x["criada"])


def todas():
    p = [{"id": i, "nome": x["nome"], "tipo": "pronta", "sobre": x["sobre"], "item": x["item"], "pode": modelos.pronto(x["item"])}
         for i, x in prontas.VOZES.items()]
    return minhas() + p


def achar(nome_ou_id):
    alvo = str(nome_ou_id or "").strip().lower()
    for v in todas():
        if alvo in (v["id"], v["nome"].lower()):
            return v
    raise Recusa(f"Não achei a voz “{nome_ou_id}”. Confira o nome na tela Vozes.", 404)


def _nome(nome, fora=None):
    nome = re.sub(r"[\[\]\s]+", " ", str(nome or "")).strip()[:40]
    if not nome:
        raise Recusa("Dê um nome para a voz.")
    if any(v["nome"].lower() == nome.lower() and v["id"] != fora for v in todas()):
        raise Recusa(f"Já existe uma voz chamada {nome}. Escolha outro nome.")
    return nome


def escolher(frases, total):
    """A melhor janela de 5 a 13 s para copiar o jeito de falar. Prefere a que termina em pergunta."""
    melhor = None
    for i in range(len(frases)):
        for j in range(i, len(frases)):
            a, b = frases[i][0], frases[j][1]
            if b - a > 13:
                break
            if b - a < 5:
                continue
            fim = frases[j][2].rstrip()
            nota = (3 if fim.endswith("?") else 1 if fim.endswith((".", "!")) else 0) - abs(b - a - 10) / 10
            if melhor is None or nota > melhor[0]:
                melhor = (nota, max(0, a - 0.05), min(total, b + 0.15), " ".join(f[2] for f in frases[i : j + 1]))
    if melhor:
        return melhor[1:]
    fim = min(total, 12.0)
    return 0.0, fim, " ".join(f[2] for f in frases if f[1] <= fim + 0.5)


def receber(arquivo, canal):
    """Primeiro passo: lê o arquivo enviado, transcreve e sugere os recortes. Nada vira voz ainda."""
    if canal not in audio.CANAIS:
        raise Recusa("Canal desconhecido.")
    x = audio.abrir(arquivo, canal)
    total = len(x) / TAXA
    if total < 3:
        raise Recusa("A gravação tem menos de 3 segundos. Grave pelo menos 10.")
    ident = secrets.token_hex(4)
    audio.gravar_wav(pasta("rascunhos") / f"{ident}.wav", x)
    frases = ouvido.ouvir(x) if modelos.pronto("ouvido") else []
    a, b, texto = escolher(frases, total)
    return {"rascunho": ident, "duracao": round(total, 2), "onda": audio.desenho(x, 400), "recados": audio.avaliar(x),
            "fala": [round(a, 2), round(b, 2)], "texto": texto, "timbre": [0, round(min(total, 25), 2)], "ouvido": bool(frases)}


def rascunho(ident):
    p = pasta("rascunhos") / f"{ident}.wav"
    if not IDENT.fullmatch(str(ident)) or not p.exists():
        raise Recusa("Essa gravação não está mais aqui. Envie de novo.", 404)
    return p


def _recorte(x, faixa, menor, maior, nome):
    try:
        a, b = (float(n) for n in faixa)
    except (TypeError, ValueError):
        raise Recusa(f"O recorte de {nome} está incompleto.") from None
    a, b = max(0.0, a), min(len(x) / TAXA, b)
    if not menor <= b - a <= maior:
        raise Recusa(f"O recorte de {nome} precisa ter de {menor} a {maior} segundos. Está com {max(0, b - a):.1f}.")
    return x[int(a * TAXA) : int(b * TAXA)]


def criar(rasc, nome, fala, timbre, texto, autorizo, tipo="clone", descricao=""):
    if autorizo is not True:
        raise Recusa("Confirme que a voz é sua ou que a pessoa autorizou.")
    origem, nome, texto = rascunho(rasc), _nome(nome), re.sub(r"\s+", " ", str(texto or "")).strip()[:600]
    x, _ = audio.ler_wav(origem)
    r_timbre = _recorte(x, timbre, 3, 30, "timbre")
    r_fala = _recorte(x, fala, 3, 15, "jeito de falar") if texto else None
    ident = secrets.token_hex(4)
    p = pasta("vozes", ident)
    audio.gravar_wav(p / "timbre.wav", audio.aparar(r_timbre))
    if r_fala is not None:
        audio.gravar_wav(p / "fala.wav", audio.aparar(r_fala, folga=0.08))
    gravar(p / "voz.json", {"id": ident, "nome": nome, "tipo": tipo, "texto": texto, "sobre": str(descricao)[:300], "criada": time.time(),
                            "modo": "texto" if tipo == "inventada" else "auto", "pode": True})
    origem.unlink()
    return ident


def mudar(ident, nome=None, texto=None, modo=None):
    p = casa(ident)
    v = ler(p / "voz.json")
    if nome is not None:
        v["nome"] = _nome(nome, ident)
    if texto is not None and (p / "fala.wav").exists():
        v["texto"] = re.sub(r"\s+", " ", str(texto)).strip()[:600]
    if modo is not None:
        if modo not in ("auto", "timbre", "texto"):
            raise Recusa("Jeito de clonar desconhecido.")
        v["modo"] = modo
    gravar(p / "voz.json", v)


def apagar(ident):
    shutil.rmtree(casa(ident))


def referencia(voz, pergunta, modo=None):
    """(arquivo, transcrição) para este trecho. Narração: só timbre. Pergunta: com o jeito de falar."""
    p, modo = casa(voz["id"]), modo or voz.get("modo", "auto")
    com_texto = modo == "texto" or modo == "auto" and pergunta
    if com_texto and voz.get("texto") and (p / "fala.wav").exists():
        return p / "fala.wav", voz["texto"]
    return p / "timbre.wav", ""


def limpar_rascunhos():
    for a in pasta("rascunhos").iterdir():
        if time.time() - a.stat().st_mtime > 86400:
            a.unlink(missing_ok=True)
