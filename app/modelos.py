"""O que o app baixa da internet: motor, modelos de voz e reconhecedor de fala. Tudo com soma conferida."""
import hashlib
import shutil
import threading
import time
import urllib.error
import urllib.request
import zipfile

from .base import WINDOWS, Recusa, pasta

QWEN = "https://huggingface.co/Serveurperso/Qwen3-TTS-GGUF/resolve/b7ee2e8c7459c3bea99da23e3d178125a7d1713c/"
KOKORO = "https://github.com/thewh1teagle/kokoro-onnx/releases/download/model-files-v1.0/"
PIPER = "https://huggingface.co/rhasspy/piper-voices/resolve/8d2c956a41f53fda9e69322732b123196795ab29/pt/pt_BR/"
OUVIDO = "https://huggingface.co/Systran/faster-whisper-small/resolve/536b0662742c02347bc0e980a01041f333bce120/"
MOTOR_VERSAO = "motor-1"
MOTOR = f"https://github.com/digitalrobertlima/clone-de-voz/releases/download/{MOTOR_VERSAO}/"
_so = "windows" if WINDOWS else "linux"

ITENS = {
    "motor": {
        "nome": "Motor de voz", "para": "Faz o seu processador rodar os modelos de clonagem.", "licenca": "MIT",
        "tamanho": 2_000_000, "arquivos": [[f"{MOTOR}{MOTOR_VERSAO}-{_so}.zip", None]], "extrair": True,
    },
    "decodificador": {
        "nome": "Decodificador de som", "para": "Transforma o que o modelo pensou em som. Serve a todos os clones.", "licenca": "Apache 2.0",
        "tamanho": 291150624,
        "arquivos": [[QWEN + "qwen-tokenizer-12hz-Q8_0.gguf", "1883beeed99348fc35e23dd225e9082f93f6f8c109330a33d935baa8acdbfd94"]],
    },
    "clone-equilibrado": {
        "nome": "Clone equilibrado", "para": "O recomendado para o seu notebook: modelo grande, compactado.", "licenca": "Apache 2.0",
        "tamanho": 1219245248,
        "arquivos": [[QWEN + "qwen-talker-1.7b-base-Q4_K_M.gguf", "ea393ebaf2167ea23ce9fc18b093822851358a950d7075cd47ab4f6ce23e887d"]],
    },
    "clone-melhor": {
        "nome": "Clone caprichado", "para": "O mesmo modelo grande com menos compactação. Mais lento.", "licenca": "Apache 2.0",
        "tamanho": 2079448256,
        "arquivos": [[QWEN + "qwen-talker-1.7b-base-Q8_0.gguf", "4b9a33a236908dd9435a42f7a396e38038329d053b704342a6413c08544c4fda"]],
    },
    "clone-rapido": {
        "nome": "Clone rápido", "para": "Modelo pequeno, para rascunho.", "licenca": "Apache 2.0",
        "tamanho": 992615488,
        "arquivos": [[QWEN + "qwen-talker-0.6b-base-Q8_0.gguf", "d54dbaf10591421fa764ed630d764efa717ae40cd959bd48c66d4eb1af226426"]],
    },
    "inventar": {
        "nome": "Inventor de vozes", "para": "Cria uma voz nova a partir de uma descrição.", "licenca": "Apache 2.0",
        "tamanho": 2042833824,
        "arquivos": [[QWEN + "qwen-talker-1.7b-voicedesign-Q8_0.gguf", "575610ab1ddcca4dca6bd9a64bcd859d93bbad8764f9cab24e1dbc0c51f62276"]],
    },
    "ouvido": {
        "nome": "Ouvido", "para": "Escreve o que você gravou e confere se o clone falou certo.", "licenca": "MIT",
        "tamanho": 486213880,
        "arquivos": [[OUVIDO + "model.bin", "3e305921506d8872816023e4c273e75d2419fb89b24da97b4fe7bce14170d671"],
                     [OUVIDO + "config.json", None], [OUVIDO + "tokenizer.json", None], [OUVIDO + "vocabulary.txt", None]],
    },
    "kokoro": {
        "nome": "Vozes prontas Santa, Alex e Dora", "para": "Kokoro. Quase na hora, sem clone.", "licenca": "Apache 2.0",
        "tamanho": 353746785,
        "arquivos": [[KOKORO + "kokoro-v1.0.onnx", "7d5df8ecf7d4b1878015a32686053fd0eebe2bc377234608764cc0ef3636a6c5"],
                     [KOKORO + "voices-v1.0.bin", "bca610b8308e8d99f32e6fe4197e7ec01679264efed0cac9140fe9c29f1fbf7d"]],
    },
    "piper-cadu": {
        "nome": "Voz pronta Cadu", "para": "Piper. A mais rápida.", "licenca": "CC0",
        "tamanho": 63221984,
        "arquivos": [[PIPER + "cadu/medium/pt_BR-cadu-medium.onnx", "d5a662e3f606d5a49dd29ba9ce90c304ae45dd9543f8b0c773bcb0de282499de"],
                     [PIPER + "cadu/medium/pt_BR-cadu-medium.onnx.json", "28c27ae86debf5e304176c5be533bbb3a483e456f42272eeb7dbfede48dae741"]],
    },
    "piper-jeff": {
        "nome": "Voz pronta Jeff", "para": "Piper. A mais rápida.", "licenca": "CC0",
        "tamanho": 63221984,
        "arquivos": [[PIPER + "jeff/medium/pt_BR-jeff-medium.onnx", "82ddcdb01a0342f078bd89ce2815eda27185818d15e15f06fb9a72ac3bce94e1"],
                     [PIPER + "jeff/medium/pt_BR-jeff-medium.onnx.json", "8dc6e33760a02bc217ae83f8a8ede973c08b0e46c240f48f7f9fb9f0dbe45e0b"]],
    },
}
CLONES = {"equilibrado": "clone-equilibrado", "melhor": "clone-melhor", "rapido": "clone-rapido"}
andamento = {}  # id -> {"feito", "total", "erro"}
_trava = threading.Lock()


def lugar(ident):
    return pasta("modelos") / ident


def pronto(ident):
    return (lugar(ident) / "pronto").exists()


def arquivo(ident):
    """Caminho do arquivo principal de um item já baixado."""
    if not pronto(ident):
        raise Recusa(f"Falta baixar: {ITENS[ident]['nome']}.", 409)
    return lugar(ident) / ITENS[ident]["arquivos"][0][0].rsplit("/", 1)[1]


def lista():
    return [
        {"id": i, "nome": x["nome"], "para": x["para"], "licenca": x["licenca"], "tamanho": x["tamanho"],
         "pronto": pronto(i), "andamento": andamento.get(i)}
        for i, x in ITENS.items()
    ]


def baixar(*ids):
    novos = []
    with _trava:
        for i in ids:
            if i not in ITENS:
                raise Recusa("Não conheço esse item.")
            a = andamento.get(i)
            if not pronto(i) and (not a or a.get("erro")):
                andamento[i] = {"feito": 0, "total": ITENS[i]["tamanho"], "erro": None}
                novos.append(i)
    if novos:
        falta = sum(ITENS[i]["tamanho"] for i in novos) * 1.3
        if shutil.disk_usage(pasta()).free < falta + 1e9:
            for i in novos:
                andamento.pop(i, None)
            raise Recusa(f"Falta espaço no disco: preciso de uns {falta / 1e9 + 1:.0f} GB livres.")
        threading.Thread(target=lambda: [_baixar(i) for i in novos], daemon=True).start()


def _pegar(url, destino, soma, a):
    """Baixa com retomada: se a internet cair, continua de onde parou."""
    parte = destino.with_name(destino.name + ".parte")
    base = a["feito"]
    for tentativa in range(6):
        tem = parte.stat().st_size if parte.exists() else 0
        try:
            p = urllib.request.Request(url, headers={"User-Agent": "clone-de-voz"} | ({"Range": f"bytes={tem}-"} if tem else {}))
            with urllib.request.urlopen(p, timeout=60) as r:
                if tem and r.status != 206:
                    tem = 0
                with open(parte, "ab" if tem else "wb") as f:
                    a["feito"] = base + tem
                    while bloco := r.read(1 << 20):
                        f.write(bloco)
                        a["feito"] += len(bloco)
                if r.length:
                    raise OSError("A internet caiu no meio.")
            break
        except urllib.error.HTTPError as e:
            if e.code == 416:
                break
            if e.code == 404:
                raise Recusa("O arquivo ainda não está publicado. Tente de novo em alguns minutos.") from None
            erro = e
        except OSError as e:
            erro = e
        if tentativa == 5:
            raise erro
        time.sleep(2**tentativa)
    if soma:
        h = hashlib.sha256()
        with open(parte, "rb") as f:
            while bloco := f.read(1 << 22):
                h.update(bloco)
        if h.hexdigest() != soma:
            parte.unlink()
            raise Recusa("O arquivo chegou diferente do esperado e foi apagado. Tente baixar de novo.")
    parte.replace(destino)


def _soma_do_motor(url):
    """O motor é compilado pelo GitHub deste repositório; a soma é publicada junto com ele."""
    with urllib.request.urlopen(urllib.request.Request(url + ".sha256", headers={"User-Agent": "clone-de-voz"}), timeout=60) as r:
        return r.read(200).decode().split()[0].lower()


def _baixar(ident):
    item, a, casa = ITENS[ident], andamento[ident], lugar(ident)
    try:
        casa.mkdir(parents=True, exist_ok=True)
        for url, soma in item["arquivos"]:
            destino = casa / url.rsplit("/", 1)[1]
            if ident == "motor":
                soma = _soma_do_motor(url)
            _pegar(url, destino, soma, a)
            if item.get("extrair"):
                extrair(destino, casa)
                destino.unlink()
        (casa / "pronto").write_text("ok")
        andamento.pop(ident, None)
    except urllib.error.HTTPError as e:
        a["erro"] = "O arquivo ainda não está publicado. Tente de novo em alguns minutos." if e.code == 404 else f"O site respondeu com erro {e.code}."
    except Exception as e:  # noqa: BLE001 - qualquer falha precisa aparecer na tela, não sumir na linha de trabalho
        a["erro"] = str(e) if isinstance(e, Recusa) else f"Não consegui baixar: {e}"


def extrair(pacote, casa):
    with zipfile.ZipFile(pacote) as z:
        z.extractall(casa)
    if not WINDOWS:
        (casa / "tts-server").chmod(0o755)


def apagar(ident):
    if ident not in ITENS or ident in andamento and not andamento[ident].get("erro"):
        raise Recusa("Esse item está sendo baixado. Espere terminar.")
    andamento.pop(ident, None)
    shutil.rmtree(lugar(ident), ignore_errors=True)
