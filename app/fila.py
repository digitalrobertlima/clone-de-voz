"""Os trabalhos: um texto dividido em trechos, cada trecho com uma ou mais tentativas."""
import re
import secrets
import shutil
import textwrap
import threading
import time
import traceback

import numpy as np

from . import audio, modelos, ouvido, prontas, vozes
from .audio import TAXA
from .base import Recusa, ajustes, gravar, ler, mudar_ajustes, pasta
from .motor import Cancelado, motor
from .texto import por_extenso, trechos, trocar

IDENT = re.compile(r"[a-z0-9]{8}")
NOTA_BOA = 0.82  # abaixo disso o clone engoliu ou inventou palavra
PADRAO = {"voz": "", "qualidade": "equilibrado", "modo": "", "emocao": 0.9, "ritmo": 1.0, "tom": 0.0, "pausa_frase": 0.35,
          "pausa_paragrafo": 0.8, "formato": "mp3", "igualar": True, "semente": 0}
FAIXAS = {"emocao": (0.1, 1.5), "ritmo": (0.5, 2.0), "tom": (-6, 6), "pausa_frase": (0, 5), "pausa_paragrafo": (0, 10), "semente": (0, 2**31 - 1)}


def ajeitar(opcoes):
    """Confere as opções que vieram da tela. O que não vier usa o padrão."""
    o = PADRAO | {k: v for k, v in (opcoes or {}).items() if k in PADRAO and v is not None}
    try:
        for k, (a, b) in FAIXAS.items():
            n = float(o[k])
            if n != n:
                raise ValueError
            o[k] = min(max(n, a), b)
    except (TypeError, ValueError):
        raise Recusa(f"O valor de {k} não é um número.") from None
    o["semente"], o["igualar"] = int(o["semente"]), bool(o["igualar"])
    if o["qualidade"] not in modelos.CLONES or o["formato"] not in audio.FORMATOS or o["modo"] not in ("", "auto", "timbre", "texto"):
        raise Recusa("Alguma opção não existe.")
    o["voz"] = vozes.achar(o["voz"])["id"]
    return o


class Fila:
    def __init__(self):
        self.trava = threading.RLock()
        self.sinal = threading.Condition(self.trava)
        self.trabalhos, self.espera, self.agora, self.desligando = {}, [], None, False
        for p in pasta("trabalhos").glob("*/trabalho.json"):
            t = ler(p)
            if t:
                # Desligou no meio: volta para a fila e aproveita os trechos que já estavam prontos.
                if t["estado"] in ("fila", "falando"):
                    t["estado"] = "fila"
                    self.espera.append(t["id"])
                self.trabalhos[t["id"]] = t
        self.espera.sort(key=lambda i: self.trabalhos[i]["criado"])
        threading.Thread(target=self._trabalhar, daemon=True).start()

    # ---- o que a tela pede ----

    def achar(self, ident):
        t = self.trabalhos.get(str(ident))
        if not t:
            raise Recusa("Não achei esse áudio.", 404)
        return t

    def casa(self, t):
        return pasta("trabalhos", t["id"])

    def _guardar(self, t):
        # Ao desligar, o disco fica como está: assim o trabalho continua na próxima vez.
        if t["id"] in self.trabalhos and not self.desligando:
            gravar(self.casa(t) / "trabalho.json", t)

    def _enfileirar(self, t):
        t["estado"], t["erro"] = "fila", None
        self._guardar(t)
        if t["id"] not in self.espera:
            self.espera.append(t["id"])
        self.sinal.notify_all()

    def previa(self, texto, opcoes):
        """Como o texto vai ser dividido e quanto deve demorar, sem gerar nada."""
        o, a = ajeitar(opcoes), ajustes()
        ts = trechos(str(texto)[:200_000], o["pausa_frase"], o["pausa_paragrafo"], a["numeros"], a["dicionario"])
        ritmos, falta, segundos, medido = a["ritmo_medido"], set(), 0.0, True
        for t in ts:
            v = vozes.achar(t["voz"] or o["voz"])
            chave = o["qualidade"] if v["tipo"] != "pronta" else "pronta"
            falta |= {i for i in self._itens(v, o) if not modelos.pronto(i)}
            medido &= chave in ritmos
            vezes = 1 if chave == "pronta" else a["tentativas_pergunta" if t["pergunta"] else "tentativas_frase"]
            segundos += len(t["falado"]) * ritmos.get(chave, 0.45 if chave != "pronta" else 0.02) * vezes
        fala = sum(len(t["falado"]) for t in ts) / 14.5 / o["ritmo"] + sum(t["pausa"] for t in ts)
        return {"trechos": ts, "falta": sorted(falta), "espera": round(segundos), "medido": medido, "duracao": round(fala)}

    @staticmethod
    def _itens(voz, o):
        return [voz["item"]] if voz["tipo"] == "pronta" else ["motor", "decodificador", modelos.CLONES[o["qualidade"]]]

    def criar(self, texto, opcoes, titulo=""):
        p = self.previa(texto, opcoes)
        if p["falta"]:
            raise Recusa("Falta baixar: " + ", ".join(modelos.ITENS[i]["nome"] for i in p["falta"]) + ".", 409)
        o = ajeitar(opcoes)
        o["semente"] = o["semente"] or secrets.randbelow(10**6) + 1
        primeiro = re.sub(r"\s+", " ", p["trechos"][0]["texto"])
        t = {"id": secrets.token_hex(4), "titulo": str(titulo).strip()[:80] or textwrap.shorten(primeiro, 60, placeholder="…"), "texto": str(texto), "opcoes": o,
             "criado": time.time(), "estado": "fila", "erro": None, "versao": 0,
             "trechos": [x | {"id": i, "tentativas": [], "escolhida": None, "pedidas": 0} for i, x in enumerate(p["trechos"])]}
        with self.trava:
            self.trabalhos[t["id"]] = t
            self._enfileirar(t)
        return t["id"]

    def mudar(self, ident, titulo=None, **opcoes):
        """Muda o acabamento de um áudio pronto (formato, ritmo, tom, pausas) sem falar tudo de novo."""
        with self.trava:
            t = self.achar(ident)
            if titulo is not None:
                t["titulo"] = str(titulo).strip()[:80] or t["titulo"]
            novas = {k: v for k, v in opcoes.items() if k in ("formato", "ritmo", "tom", "igualar", "pausa_frase", "pausa_paragrafo")}
            if novas:
                antes, o = t["opcoes"], ajeitar(t["opcoes"] | novas)
                for x in t["trechos"]:
                    for k in ("pausa_frase", "pausa_paragrafo"):
                        if x["pausa"] == antes[k]:
                            x["pausa"] = o[k]
                            break
                t["opcoes"] = o
                self._enfileirar(t)
            self._guardar(t)

    def trecho(self, ident, numero, escolher=None, refazer=False, texto=None, pausa=None, ritmo=None):
        with self.trava:
            t = self.achar(ident)
            x = next((x for x in t["trechos"] if x["id"] == numero), None)
            if x is None:
                raise Recusa("Não achei esse trecho.", 404)
            if texto is not None and str(texto).strip() and str(texto).strip() != x["texto"]:
                a = ajustes()
                x["texto"] = re.sub(r"\s+", " ", str(texto)).strip()[:400]
                falado = trocar(x["texto"], a["dicionario"])
                x["falado"] = por_extenso(falado) if a["numeros"] else falado
                x["pergunta"] = x["texto"].rstrip("\"”»') ").endswith("?")
                for k in x["tentativas"]:
                    audio.apagar(self.casa(t) / k["arquivo"])
                x["tentativas"], x["escolhida"], x["pedidas"] = [], None, 0
            if escolher is not None:
                if escolher not in [k["arquivo"] for k in x["tentativas"]]:
                    raise Recusa("Não achei essa tentativa.", 404)
                x["escolhida"] = escolher
            if refazer:
                x["pedidas"] = len(x["tentativas"]) + 1
            try:
                x["pausa"] = min(max(float(pausa), 0), 30) if pausa is not None else x["pausa"]
                x["ritmo"] = min(max(float(ritmo), 0.5), 2) if ritmo is not None else x["ritmo"]
            except (TypeError, ValueError):
                raise Recusa("A pausa e o ritmo precisam ser números.") from None
            self._enfileirar(t)

    def cancelar(self, ident):
        with self.trava:
            t = self.achar(ident)
            if ident in self.espera:
                self.espera.remove(ident)
                t["estado"] = "parado"
                self._guardar(t)
            if self.agora == ident:
                motor.parar()

    def continuar(self, ident):
        with self.trava:
            self._enfileirar(self.achar(ident))

    def apagar(self, ident):
        with self.trava:
            t = self.achar(ident)
            self.cancelar(ident)
            del self.trabalhos[ident]
        shutil.rmtree(self.casa(t), ignore_errors=True)

    def lista(self):
        with self.trava:
            return [
                {k: t[k] for k in ("id", "titulo", "estado", "erro", "criado", "versao")}
                | {"feitos": sum(bool(x["tentativas"]) for x in t["trechos"]), "total": len(t["trechos"]), "duracao": t.get("duracao"),
                   "voz": t["opcoes"]["voz"], "formato": t["opcoes"]["formato"], "falta": self._falta(t)}
                for t in sorted(self.trabalhos.values(), key=lambda t: -t["criado"])
            ]

    @staticmethod
    def _falta(t):
        """Segundos que ainda faltam, pelo ritmo deste próprio trabalho."""
        gasto = [(k["demorou"], len(x["falado"])) for x in t["trechos"] for k in x["tentativas"][:1]]
        letras = sum(len(x["falado"]) for x in t["trechos"] if not x["tentativas"])
        if t["estado"] not in ("fila", "falando") or not gasto or not letras:
            return None
        return round(letras * sum(g for g, _ in gasto) / max(1, sum(n for _, n in gasto)))

    # ---- o que roda por trás ----

    def _trabalhar(self):
        while True:
            with self.trava:
                while not self.espera:
                    self.sinal.wait()
                t = self.trabalhos[self.espera.pop(0)]
                self.agora, t["estado"] = t["id"], "falando"
                motor.cancelar.clear()
            try:
                for x in t["trechos"]:
                    self._falar(t, x)
                self._montar(t)
                estado, erro = "pronto", None
            except Cancelado:
                estado, erro = "parado", None
            except Recusa as e:
                estado, erro = "erro", str(e)
            except Exception as e:  # noqa: BLE001 - a fila não pode morrer por causa de um trabalho
                traceback.print_exc()
                estado, erro = "erro", f"Algo falhou aqui dentro: {e}"
            with self.trava:
                self.agora = None
                # Se pediram outra mudança enquanto falava, ele já voltou para a fila.
                t["estado"], t["erro"] = ("fila", None) if t["id"] in self.espera else (estado, erro)
                self._guardar(t)

    def _falar(self, t, x):
        o, a = t["opcoes"], ajustes()
        v = vozes.achar(x["voz"] or o["voz"])
        pronta = v["tipo"] == "pronta"
        querer = 1 if pronta else a["tentativas_pergunta" if x["pergunta"] else "tentativas_frase"]
        querer = max(x["pedidas"], querer if not x["tentativas"] else 0)
        conferir = a["conferir"] and not pronta and modelos.pronto("ouvido")
        extras, novas = 2, []
        while len(x["tentativas"]) < querer:
            if motor.cancelar.is_set():
                raise Cancelado
            k = self._tentar(t, x, v, conferir)
            with self.trava:
                x["tentativas"].append(k)
                novas.append(k)
                self._guardar(t)
            if conferir and extras and len(x["tentativas"]) >= querer and max(n["nota"] for n in novas) < NOTA_BOA:
                extras -= 1
                querer += 1
        if novas:
            with self.trava:
                # Pediu para refazer: a nova entra no lugar. Na primeira vez, fica a melhor.
                x["escolhida"] = (novas[-1] if x["pedidas"] else melhor(novas, x["pergunta"]))["arquivo"]
                x["pedidas"] = 0
                self._guardar(t)

    def _tentar(self, t, x, v, conferir):
        o, n, inicio = t["opcoes"], len(x["tentativas"]), time.time()
        semente = o["semente"] + n * 101
        if v["tipo"] == "pronta":
            s, taxa = prontas.falar(x["falado"], v["id"])
            jeito = "pronta"
        else:
            arquivo, transcricao = vozes.referencia(v, x["pergunta"], o["modo"] or None)
            jeito = "texto" if transcricao else "timbre"
            # 12,5 quadros por segundo; a folga cobre fala lenta e impede que ele dispare a inventar.
            limite = int(len(x["falado"]) / 14 * 12.5 * 2.2) + 40
            s, taxa = motor.falar(x["falado"], modelos.CLONES[o["qualidade"]], arquivo, transcricao, semente=semente, emocao=o["emocao"], limite=limite)
        s = audio.aparar(audio.reamostrar(np.asarray(s, np.float32), taxa))
        if len(s) < TAXA // 10:
            s, nota, ouviu = np.zeros(TAXA // 5, np.float32), 0.0, ""
        else:
            nota, ouviu = ouvido.conferir(s, x["falado"]) if conferir else (1.0, "")
        demorou = time.time() - inicio
        arquivo = f"{x['id']:04d}-{secrets.token_hex(3)}.wav"
        audio.gravar_wav(self.casa(t) / arquivo, s)
        self._medir(o["qualidade"] if v["tipo"] != "pronta" else "pronta", demorou / max(20, len(x["falado"])))
        return {"arquivo": arquivo, "nota": nota, "ouviu": ouviu, "sobe": round(audio.subida_final(s), 1), "segundos": round(len(s) / TAXA, 2),
                "demorou": round(demorou, 1), "semente": semente, "jeito": jeito}

    @staticmethod
    def _medir(chave, por_letra):
        m = ajustes()["ritmo_medido"]
        m[chave] = round(m.get(chave, por_letra) * 0.7 + por_letra * 0.3, 4)
        mudar_ajustes(ritmo_medido=m)

    def _montar(self, t):
        o, casa = t["opcoes"], self.casa(t)
        partes = [(audio.ler_wav(casa / x["escolhida"])[0], x["pausa"], x["ritmo"]) for x in t["trechos"]]
        versao = t["versao"] + 1
        novo = casa / f"final-{versao}.{o['formato']}"
        tempos = audio.montar(partes, novo, o["formato"], o["ritmo"], o["tom"], o["igualar"])
        (casa / "legenda.srt").write_text(audio.legenda([x["texto"] for x in t["trechos"]], tempos), "utf-8")
        with self.trava:
            t["versao"], t["final"], t["duracao"] = versao, novo.name, round(tempos[-1][1] + 0.25, 1)
            for x, (a, b) in zip(t["trechos"], tempos):
                x["inicio"], x["fim"] = a, b
        for velho in casa.glob("final-*"):
            if velho != novo:
                try:
                    velho.unlink()
                except OSError:
                    pass  # no Windows, alguém ainda pode estar ouvindo; some na próxima


def melhor(tentativas, pergunta):
    """Primeiro quem falou o texto certo; entre esses, na pergunta, quem mais sobe a voz no fim."""
    topo = max(k["nota"] for k in tentativas)
    certas = [k for k in tentativas if k["nota"] >= topo - 0.05]
    return max(certas, key=lambda k: k["sobe"]) if pergunta else max(certas, key=lambda k: k["nota"])


fila = Fila()
