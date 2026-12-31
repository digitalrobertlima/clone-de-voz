"""Servidor do clone de voz. Roda só neste computador; com --celular, também na Wi-Fi de casa, com código."""
import argparse
import hashlib
import ipaddress
import json
import mimetypes
import re
import secrets
import shutil
import signal
import socket
import sys
import threading
import time
import traceback
import webbrowser
from http.cookies import CookieError, SimpleCookie
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, quote, unquote, urlsplit

from . import audio, modelos, ouvido, vozes
from .base import RAIZ, VERSAO, Recusa, ajustes, gravar, ler, mudar_ajustes, nucleos, pasta
from .fila import fila
from .motor import motor

PORTA = 8766
MAIOR_ENVIO = 600 * 1024 * 1024
WEB = {p.name: p for p in (RAIZ / "web").iterdir()}
ESPERAM = ("fila", "falando")
AMOSTRA = "Naquela noite, a rua estava vazia e o telefone tocou três vezes. Ela atendeu devagar, sem dizer nada. Quem será que estava do outro lado da linha?"
invento = {"estado": "parado"}


class Portaria:
    """Quem entra pela Wi-Fi. O código aparece só no computador, vale para um aparelho e troca depois de usado ou de cinco erros."""

    def __init__(self):
        self.arquivo, self.trava, self.espera = pasta() / "aparelhos.json", threading.Lock(), 0.0
        self.novo()

    def novo(self):
        self.codigo, self.erros = f"{secrets.randbelow(10**6):06d}", 0

    def conhece(self, cookie):
        try:
            c = SimpleCookie(cookie or "").get("clone")
        except CookieError:
            return False
        resumo = hashlib.sha256(c.value.encode()).hexdigest() if c else ""
        return any(secrets.compare_digest(r, resumo) for r in ler(self.arquivo, []))

    def entrar(self, codigo):
        with self.trava:
            if time.time() < self.espera:
                raise Recusa("Muitos erros seguidos. Espere um minuto e use o código novo que está no computador.", 429)
            if not secrets.compare_digest(re.sub(r"\D", "", str(codigo)).encode(), self.codigo.encode()):
                self.erros += 1
                if self.erros >= 5:
                    self.espera = time.time() + 60
                    self.novo()
                raise Recusa("Código errado. Confira na tela do computador.", 403)
            chave = secrets.token_urlsafe(32)
            gravar(self.arquivo, (ler(self.arquivo, []) + [hashlib.sha256(chave.encode()).hexdigest()])[-20:])
            self.novo()
            return chave


def na_rede():
    """IP deste computador na rede local. O connect em UDP só escolhe a rota, não envia nada."""
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
        try:
            s.connect(("192.0.2.1", 9))
            return s.getsockname()[0]
        except OSError:
            return None


# ---- ações: a lista fechada do que a tela pode pedir ----

def inventar(descricao, semente=0, **_):
    descricao = re.sub(r"\s+", " ", str(descricao or "")).strip()[:400]
    if len(descricao) < 8:
        raise Recusa("Descreva a voz com mais detalhes: idade, tom, jeito de falar.")
    if invento["estado"] == "criando" or any(t["estado"] in ESPERAM for t in fila.trabalhos.values()):
        raise Recusa("Estou ocupado com outro áudio. Tente quando ele terminar.", 409)
    for i in ("motor", "decodificador", "inventar"):
        modelos.arquivo(i)
    semente = int(semente) or secrets.randbelow(10**6) + 1
    invento.clear()
    invento.update(estado="criando", desde=time.time(), descricao=descricao)

    def fazer():
        try:
            motor.cancelar.clear()
            x, taxa = motor.falar(AMOSTRA, "inventar", semente=semente, limite=400,
                                  descricao=f"Falante nativo de português do Brasil, com sotaque brasileiro. {descricao}")
            x = audio.aparar(audio.reamostrar(x, taxa))
            ident = secrets.token_hex(4)
            audio.gravar_wav(pasta("rascunhos") / f"{ident}.wav", x)
            invento.update(estado="pronto", rascunho=ident, duracao=round(len(x) / audio.TAXA, 2), texto=AMOSTRA)
        except Exception as e:  # noqa: BLE001 - aparece na tela
            if not isinstance(e, Recusa):
                traceback.print_exc()
            invento.update(estado="erro", erro=str(e) or "Interrompido.")

    threading.Thread(target=fazer, daemon=True).start()


def guardar_invento(nome, **_):
    if invento.get("estado") != "pronto":
        raise Recusa("Crie uma voz antes de guardar.")
    d = invento["duracao"]
    # A fala inteira serve de referência: é curta e sabemos exatamente o que foi dito.
    ident = vozes.criar(invento["rascunho"], nome, [0, min(d, 15)], [0, min(d, 30)], AMOSTRA if d <= 15 else "", True, "inventada", invento["descricao"])
    invento.clear()
    invento["estado"] = "parado"
    return {"id": ident}


def ajustar(**novos):
    a = ajustes()
    limpos = {}
    if novos.get("forca") in ("leve", "normal", "forte"):
        limpos["forca"] = novos["forca"]
    for k in ("conferir", "numeros", "boas_vindas"):
        if k in novos:
            limpos[k] = bool(novos[k])
    for k, maior in (("tentativas_frase", 4), ("tentativas_pergunta", 5)):
        if k in novos:
            try:
                limpos[k] = min(max(int(novos[k]), 1), maior)
            except (TypeError, ValueError):
                raise Recusa("O número de tentativas precisa ser inteiro.") from None
    if isinstance(novos.get("dicionario"), list):
        limpos["dicionario"] = [{"de": str(d.get("de", ""))[:60], "para": str(d.get("para", ""))[:120]} for d in novos["dicionario"][:300] if isinstance(d, dict)]
    if "forca" in limpos and limpos["forca"] != a["forca"]:
        limpos["ritmo_medido"] = {}  # mudou a força, muda o tempo
    mudar_ajustes(**limpos)


ACOES = {
    "previa": lambda texto="", opcoes=None, **_: fila.previa(texto, opcoes),
    "falar": lambda texto="", opcoes=None, titulo="", **_: {"id": fila.criar(texto, opcoes, titulo)},
    "mudar-audio": lambda id, **k: fila.mudar(id, **k),
    "trecho": lambda id, numero, escolher=None, refazer=False, texto=None, pausa=None, ritmo=None, **_:
        fila.trecho(id, numero, escolher, refazer, texto, pausa, ritmo),
    "cancelar": lambda id, **_: fila.cancelar(id),
    "continuar": lambda id, **_: fila.continuar(id),
    "apagar-audio": lambda id, **_: fila.apagar(id),
    "criar-voz": lambda rascunho, nome, fala, timbre, texto="", autorizo=False, **_: {"id": vozes.criar(rascunho, nome, fala, timbre, texto, autorizo)},
    "mudar-voz": lambda id, nome=None, texto=None, modo=None, **_: vozes.mudar(id, nome, texto, modo),
    "apagar-voz": lambda id, **_: vozes.apagar(id),
    "inventar": inventar,
    "guardar-invento": guardar_invento,
    "baixar": lambda itens, **_: modelos.baixar(*itens),
    "apagar-modelo": lambda id, **_: apagar_modelo(id),
    "ajustar": ajustar,
}


def apagar_modelo(ident):
    if any(t["estado"] in ESPERAM for t in fila.trabalhos.values()) or invento["estado"] == "criando":
        raise Recusa("Espere terminar o áudio que está na fila.", 409)
    with motor.trava:
        motor.fechar()  # no Windows, arquivo aberto não pode ser apagado
        if ident == "ouvido":
            ouvido.soltar()
        modelos.apagar(ident)


class Pedido(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"
    server_version, sys_version = "clone-de-voz", ""
    portaria = None

    def log_message(self, *_):
        pass

    def responder(self, corpo=None, codigo=200, tipo="application/json; charset=utf-8", **extra):
        dado = corpo if isinstance(corpo, bytes) else json.dumps(corpo if corpo is not None else {}, ensure_ascii=False).encode()
        self.send_response(codigo)
        self._cabecas(tipo, len(dado), extra)
        self.wfile.write(dado)

    def _cabecas(self, tipo, tamanho, extra):
        padrao = {"Content-Type": tipo, "Content-Length": tamanho, "Cache-Control": "no-store", "X-Content-Type-Options": "nosniff",
                  "Referrer-Policy": "no-referrer", "X-Frame-Options": "DENY",
                  "Content-Security-Policy": "default-src 'self'; img-src 'self' data:; media-src 'self' blob:; frame-ancestors 'none'; base-uri 'none'; form-action 'none'"}
        for k, v in (padrao | {k.replace("_", "-"): v for k, v in extra.items()}).items():
            self.send_header(k, str(v))
        self.end_headers()

    def arquivo(self, caminho, baixar=None):
        """Envia um arquivo, com suporte a pular para o meio do áudio."""
        try:
            f = open(caminho, "rb")
        except OSError:
            raise Recusa("Esse arquivo não está mais aqui.", 404) from None
        with f:
            total = f.seek(0, 2)
            a, b, codigo = 0, total - 1, 200
            m = re.fullmatch(r"bytes=(\d*)-(\d*)", self.headers.get("Range", ""))
            if m and (m[1] or m[2]) and total:
                a, b = (int(m[1]), min(int(m[2] or b), b)) if m[1] else (max(0, total - int(m[2])), b)
                if a > b:
                    return self.responder({}, 416, Content_Range=f"bytes */{total}")
                codigo = 206
            self.send_response(codigo)
            extra = {"Accept_Ranges": "bytes"} | ({"Content_Range": f"bytes {a}-{b}/{total}"} if codigo == 206 else {})
            if baixar:
                extra["Content_Disposition"] = f"attachment; filename*=UTF-8''{quote(baixar)}"
            tipo = {".js": "text/javascript", ".wav": "audio/wav", ".m4a": "audio/mp4", ".srt": "text/plain"}.get(caminho.suffix) or mimetypes.guess_type(caminho.name)[0]
            self._cabecas(f"{tipo or 'application/octet-stream'}{'; charset=utf-8' if (tipo or '').startswith('text/') else ''}", b - a + 1, extra)
            f.seek(a)
            falta = b - a + 1
            while falta and (bloco := f.read(min(1 << 18, falta))):
                self.wfile.write(bloco)
                falta -= len(bloco)

    # ---- quem pode ----

    def local(self):
        return ipaddress.ip_address(self.client_address[0]).is_loopback

    def confiavel(self):
        """Barra sites que tentem falar com este programa pelo navegador (nome de site apontando para cá)."""
        try:
            nome = urlsplit(f"//{self.headers.get('Host', '')}").hostname or ""
            return nome == "localhost" or bool(ipaddress.ip_address(nome))
        except ValueError:
            return False

    def dentro(self):
        return self.local() or self.portaria.conhece(self.headers.get("Cookie"))

    # ---- caminhos ----

    def do_GET(self):
        self._tratar(self._get)

    def do_POST(self):
        self._tratar(self._post)

    def _tratar(self, funcao):
        try:
            if not self.confiavel():
                raise Recusa("Pedido recusado.", 403)
            funcao()
        except Recusa as e:
            self._erro(str(e), e.codigo)
        except (ConnectionError, TimeoutError):
            self.close_connection = True
        except (TypeError, KeyError, ValueError):
            traceback.print_exc()
            self._erro("Pedido incompleto.", 400)
        except Exception:  # noqa: BLE001
            traceback.print_exc()
            self._erro("Algo falhou aqui dentro. Veja a janela preta.", 500)

    def _erro(self, texto, codigo):
        self.close_connection = True  # o corpo do pedido pode não ter sido lido
        try:
            self.responder({"erro": texto}, codigo, Connection="close")
        except OSError:
            pass

    def _get(self):
        u = urlsplit(self.path)
        partes = [unquote(p) for p in u.path.split("/") if p]
        if not partes or partes[0] in WEB and len(partes) == 1:
            return self.arquivo(WEB[partes[0] if partes else "index.html"])
        if not self.dentro():
            raise Recusa("Digite o código que aparece no computador.", 401)
        match partes:
            case ["api", "estado"]:
                return self.responder(self.estado())
            case ["api", "audio", ident]:
                return self.responder(fila.achar(ident))
            case ["som", "audio", ident, nome]:
                t = fila.achar(ident)
                permitidos = {t.get("final"), "legenda.srt"} | {k["arquivo"] for x in t["trechos"] for k in x["tentativas"]}
                if nome not in permitidos:
                    raise Recusa("Esse arquivo não está mais aqui.", 404)
                bonito = re.sub(r'[\\/:*?"<>|\r\n]+', " ", t["titulo"]).strip(" .")[:60] or "audio"
                baixar = f"{bonito}.{nome.rsplit('.', 1)[1]}" if "baixar" in parse_qs(u.query, keep_blank_values=True) else None
                return self.arquivo(fila.casa(t) / nome, baixar)
            case ["som", "voz", ident, ("timbre.wav" | "fala.wav") as nome]:
                return self.arquivo(vozes.casa(ident) / nome)
            case ["som", "rascunho", ident]:
                return self.arquivo(vozes.rascunho(ident))
        raise Recusa("Não existe.", 404)

    def estado(self):
        e = {"versao": VERSAO, "local": self.local(), "ajustes": ajustes(), "vozes": vozes.todas(), "modelos": modelos.lista(),
             "audios": fila.lista(), "invento": invento, "nucleos": nucleos(), "livre": shutil.disk_usage(pasta()).free, "pasta": str(pasta())}
        if self.local() and self.server.celular:
            e["celular"] = {"endereco": self.server.celular, "codigo": self.portaria.codigo}
        return e

    def _post(self):
        origem = self.headers.get("Origin")
        if self.headers.get("X-Clone") != "1" or origem and origem != f"http://{self.headers.get('Host')}":
            raise Recusa("Pedido recusado.", 403)
        u = urlsplit(self.path)
        try:
            tamanho = int(self.headers.get("Content-Length", 0))
        except ValueError:
            raise Recusa("Pedido inválido.") from None
        if u.path == "/api/entrar":
            chave = self.portaria.entrar(self._json(tamanho).get("codigo", ""))
            return self.responder({}, Set_Cookie=f"clone={chave}; Path=/; HttpOnly; SameSite=Strict; Max-Age=31536000")
        if not self.dentro():
            raise Recusa("Digite o código que aparece no computador.", 401)
        if u.path == "/api/enviar":
            return self._enviar(tamanho, parse_qs(u.query))
        acao = ACOES.get(u.path.removeprefix("/api/"))
        if not acao:
            raise Recusa("Não existe.", 404)
        self.responder(acao(**self._json(tamanho)) or {})

    def _json(self, tamanho):
        if tamanho > 2_000_000:
            raise Recusa("Texto grande demais. Divida em partes.", 413)
        d = json.loads(self.rfile.read(tamanho) or b"{}")
        if not isinstance(d, dict):
            raise Recusa("Pedido inválido.")
        return d

    def _enviar(self, tamanho, q):
        if not 0 < tamanho <= MAIOR_ENVIO:
            raise Recusa("O arquivo está vazio ou passa de 600 MB.", 413)
        lugar = pasta("rascunhos") / f"envio-{secrets.token_hex(6)}"
        try:
            with open(lugar, "wb") as f:
                while tamanho:
                    bloco = self.rfile.read(min(1 << 20, tamanho))
                    if not bloco:
                        raise Recusa("O envio não terminou. Tente de novo.")
                    f.write(bloco)
                    tamanho -= len(bloco)
            self.responder(vozes.receber(lugar, q.get("canal", ["misto"])[0]))
        finally:
            lugar.unlink(missing_ok=True)


class Servidor(ThreadingHTTPServer):
    daemon_threads = True
    celular = None
    # No Windows, reutilizar a porta deixaria dois programas atenderem no mesmo endereço.
    allow_reuse_address = sys.platform != "win32"


def main():
    a = argparse.ArgumentParser(description="Clone de voz no seu computador")
    a.add_argument("--celular", action="store_true", help="aceita aparelhos da mesma Wi-Fi, com código")
    a.add_argument("--porta", type=int, default=PORTA)
    a.add_argument("--sem-navegador", action="store_true")
    o = a.parse_args()
    endereco = f"http://localhost:{o.porta}"
    try:
        s = Servidor(("0.0.0.0" if o.celular else "127.0.0.1", o.porta), Pedido)
    except OSError:
        print("O clone de voz já está aberto em outra janela. Abrindo a página.")
        webbrowser.open(endereco)
        return
    vozes.limpar_rascunhos()
    Pedido.portaria = Portaria()
    print(f"\n  Clone de voz {VERSAO}\n\n  Neste computador:  {endereco}")
    if o.celular and (ip := na_rede()):
        s.celular = f"http://{ip}:{o.porta}"
        print(f"  No celular:        {s.celular}   código {Pedido.portaria.codigo}\n  (o código muda depois de usado; o atual aparece em Ajustes)")
    print(f"  Seus áudios:       {pasta()}\n\n  Deixe esta janela aberta. Para sair, feche a janela.\n", flush=True)
    if not o.sem_navegador:
        threading.Timer(0.5, webbrowser.open, [endereco]).start()
    for nome in ("SIGTERM", "SIGHUP"):
        if hasattr(signal, nome):  # fechar o terminal também fecha o motor
            signal.signal(getattr(signal, nome), signal.default_int_handler)
    try:
        s.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        fila.desligando = True
        motor.fechar()


if __name__ == "__main__":
    main()
