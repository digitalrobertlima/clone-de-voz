"""Leitura, medida, montagem e exportação de áudio."""
import re
import subprocess
import wave
from pathlib import Path

import imageio_ffmpeg
import numpy as np

from .base import SEM_JANELA, Recusa

TAXA = 24000
FORMATOS = {
    "wav": ["-c:a", "pcm_s16le"],
    "mp3": ["-c:a", "libmp3lame", "-b:a", "192k"],
    "m4a": ["-c:a", "aac", "-b:a", "192k"],
    "ogg": ["-c:a", "libopus", "-b:a", "96k"],
}
CANAIS = {"misto": "pan=mono|c0=.5*c0+.5*c1", "esquerdo": "pan=mono|c0=c0", "direito": "pan=mono|c0=c1"}


def ffmpeg(*args, entrada=None):
    r = subprocess.run(
        [imageio_ffmpeg.get_ffmpeg_exe(), "-hide_banner", "-loglevel", "error", "-nostdin", *map(str, args)],
        input=entrada, capture_output=True, creationflags=SEM_JANELA, **({} if entrada is not None else {"stdin": None}),
    )
    if r.returncode:
        raise Recusa("Não consegui ler ou converter esse áudio. " + r.stderr.decode("utf-8", "replace").strip()[-200:])
    return r.stdout


def _canais(arquivo):
    r = subprocess.run([imageio_ffmpeg.get_ffmpeg_exe(), "-hide_banner", "-nostdin", "-protocol_whitelist", "file", "-i", str(arquivo)],
                       capture_output=True, creationflags=SEM_JANELA)
    linha = re.search(rb"Audio:.*", r.stderr)
    if not linha:
        raise Recusa("Esse arquivo não tem áudio.")
    return 1 if b"mono" in linha[0] else 2


def abrir(arquivo, canal="misto", maximo=600):
    """Qualquer áudio ou vídeo vira números entre -1 e 1, em 24 kHz e um canal só."""
    filtro = ["-af", CANAIS[canal]] if _canais(arquivo) > 1 else []
    # file: só arquivos locais; uma lista de reprodução não pode mandar buscar nada na rede.
    cru = ffmpeg("-protocol_whitelist", "file", "-i", arquivo, "-t", maximo, "-vn", *filtro, "-ac", 1, "-ar", TAXA, "-f", "f32le", "-")
    return np.frombuffer(cru, np.float32).copy()


def ler_wav(arquivo):
    with wave.open(str(arquivo)) as w:
        x = np.frombuffer(w.readframes(w.getnframes()), np.int16).astype(np.float32) / 32768
        return x.reshape(-1, w.getnchannels()).mean(1), w.getframerate()


def gravar_wav(arquivo, x, taxa=TAXA):
    with wave.open(str(arquivo), "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(taxa)
        w.writeframes((np.clip(x, -1, 1) * 32767).astype(np.int16).tobytes())


def reamostrar(x, de, para=TAXA):
    if de == para:
        return x
    cru = ffmpeg("-f", "f32le", "-ar", de, "-ac", 1, "-i", "-", "-ar", para, "-f", "f32le", "-", entrada=x.astype(np.float32).tobytes())
    return np.frombuffer(cru, np.float32).copy()


def volume(x, taxa=TAXA):
    """Volume da fala em dB, sem contar os silêncios."""
    q = taxa // 50
    if len(x) < q:
        return -90.0
    rms = np.sqrt((x[: len(x) // q * q].reshape(-1, q) ** 2).mean(1)) + 1e-9
    fala = rms[rms > rms.max() * 0.1]
    return float(20 * np.log10(np.sqrt((fala**2).mean())))


def aparar(x, taxa=TAXA, folga=0.04):
    """Tira o silêncio das pontas e suaviza o corte, para não estalar."""
    q = taxa // 100
    if len(x) < q * 4:
        return x
    rms = np.sqrt((x[: len(x) // q * q].reshape(-1, q) ** 2).mean(1))
    vivos = np.flatnonzero(rms > max(rms.max() * 0.02, 1e-4))
    if not len(vivos):
        return x[:0]
    f = int(folga * taxa)
    x = x[max(0, vivos[0] * q - f) : (vivos[-1] + 1) * q + f].copy()
    r = min(int(0.01 * taxa), len(x) // 2)
    rampa = np.linspace(0, 1, r)
    x[:r] *= rampa
    x[-r:] *= rampa[::-1]
    return x


def alturas(x, taxa=TAXA):
    """Altura da voz (Hz) a cada 10 ms, por autocorrelação; 0 onde não há voz."""
    n, passo = int(0.04 * taxa), taxa // 100
    if len(x) < n + passo:
        return np.zeros(0)
    q = np.lib.stride_tricks.sliding_window_view(x, n)[::passo]
    q = (q - q.mean(1, keepdims=True)) * np.hanning(n)
    energia = (q**2).sum(1)
    ac = np.fft.irfft(np.abs(np.fft.rfft(q, 2 * n)) ** 2)[:, :n]
    menor, maior = taxa // 400, taxa // 65
    pico = ac[:, menor:maior].argmax(1) + menor
    forca = ac[np.arange(len(q)), pico] / (ac[:, 0] + 1e-9)
    return np.where((forca > 0.45) & (energia > energia.max() * 0.01), taxa / pico, 0.0)


def subida_final(x, taxa=TAXA):
    """Quantos semitons a voz sobe (ou desce, se negativo) no fim da frase."""
    f = alturas(x, taxa)
    f = f[f > 0]
    if len(f) < 25:
        return 0.0
    fim, antes = np.median(f[-8:]), np.median(f[-40:-10] if len(f) > 45 else f[:-8])
    return float(np.clip(12 * np.log2(fim / antes), -12, 12))


def desenho(x, n=240):
    """Picos para desenhar a onda na tela."""
    if not len(x):
        return []
    p = np.array([np.abs(b).max() if len(b) else 0 for b in np.array_split(x, n)])
    return (p / (p.max() + 1e-9)).round(2).tolist()


def avaliar(x, taxa=TAXA):
    """Recados simples sobre a gravação de referência."""
    q = taxa // 50
    if len(x) < taxa * 3:
        return ["A gravação tem menos de 3 segundos. Grave pelo menos 10."]
    rms = np.sqrt((x[: len(x) // q * q].reshape(-1, q) ** 2).mean(1)) + 1e-9
    db = 20 * np.log10(rms)
    recados = []
    if (np.abs(x) > 0.985).mean() > 0.0005:
        recados.append("O som estourou em alguns pontos. Afaste um pouco o microfone.")
    if np.percentile(db, 90) < -38:
        recados.append("A gravação está baixa. Chegue mais perto do microfone.")
    if np.percentile(db, 90) - np.percentile(db, 5) < 25:
        recados.append("Há ruído de fundo ou eco. Um quarto com cama e cortina ajuda muito.")
    return recados


def _ritmo(x, ritmo, tom):
    """Muda a velocidade sem mudar o tom, e o tom sem mudar a velocidade."""
    if abs(ritmo - 1) < 0.01 and abs(tom) < 0.05:
        return x
    k = 2 ** (tom / 12)
    filtro = f"asetrate={round(TAXA * k)},aresample={TAXA},atempo={ritmo / k:.5f}"
    cru = ffmpeg("-f", "f32le", "-ar", TAXA, "-ac", 1, "-i", "-", "-af", filtro, "-f", "f32le", "-", entrada=x.astype(np.float32).tobytes())
    return np.frombuffer(cru, np.float32).copy()


def montar(partes, destino, formato="mp3", ritmo=1.0, tom=0.0, igualar=True, taxa_saida=48000):
    """Junta os trechos. partes = [(áudio, pausa, ritmo do trecho)]. Devolve os tempos (início, fim) de cada um."""
    if formato not in FORMATOS:
        raise Recusa("Formato desconhecido.")
    fala = [aparar(_ritmo(x, ritmo * r, tom)) for x, _, r in partes]
    if igualar:
        v = [volume(x) for x in fala]
        alvo = float(np.median([a for a in v if a > -60] or [-20]))
        # No máximo 6 dB: a diferença entre um sussurro e um grito é da interpretação.
        fala = [x * 10 ** (np.clip(alvo - a, -6, 6) / 20) if a > -60 else x for x, a in zip(fala, v)]
    juntos, tempos, agora = [np.zeros(int(0.1 * TAXA), np.float32)], [], 0.1
    for i, (x, (_, pausa, _)) in enumerate(zip(fala, partes)):
        tempos.append((round(agora, 3), round(agora + len(x) / TAXA, 3)))
        silencio = np.zeros(int((pausa if i < len(partes) - 1 else 0.25) * TAXA), np.float32)
        juntos += [x, silencio]
        agora += (len(x) + len(silencio)) / TAXA
    tudo = np.concatenate(juntos).astype(np.float32)
    acabar = ["-af", f"loudnorm=I=-16:TP=-1.5:LRA=11,aresample={taxa_saida}"] if igualar else []
    ffmpeg("-y", "-f", "f32le", "-ar", TAXA, "-ac", 1, "-i", "-", *acabar, "-ar", taxa_saida,
           "-metadata", "comment=Voz sintetica gerada por computador (clone-de-voz)", *FORMATOS[formato], destino, entrada=tudo.tobytes())
    return tempos


def legenda(textos, tempos):
    """Arquivo SRT com um bloco por trecho."""
    def t(s):
        ms = round(s * 1000)
        return f"{ms // 3600000:02d}:{ms // 60000 % 60:02d}:{ms // 1000 % 60:02d},{ms % 1000:03d}"
    return "\n".join(f"{i}\n{t(a)} --> {t(b)}\n{x}\n" for i, (x, (a, b)) in enumerate(zip(textos, tempos), 1))


def apagar(*arquivos):
    for a in arquivos:
        Path(a).unlink(missing_ok=True)
