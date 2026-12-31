import json
import threading
import urllib.error
import urllib.request

import numpy as np
import pytest

from app import audio, vozes
from app.audio import TAXA
from app.base import Recusa


def tom(segundos, hz=150.0, hz_fim=None):
    f = np.linspace(hz, hz_fim or hz, int(segundos * TAXA))
    return (0.3 * np.sin(2 * np.pi * np.cumsum(f) / TAXA)).astype(np.float32)


def test_subida_final_distingue_pergunta():
    base = tom(1)
    assert audio.subida_final(np.concatenate([base, tom(0.3, 150, 230)])) > 2
    assert audio.subida_final(np.concatenate([base, tom(0.3, 150, 100)])) < -2


@pytest.mark.parametrize("formato", audio.FORMATOS)
def test_montar_respeita_tempos_e_ritmo(tmp_path, formato):
    saida = tmp_path / f"a.{formato}"
    tempos = audio.montar([(tom(1), 0.5, 1.0), (tom(1), 0.5, 2.0)], saida, formato)
    (a, b), (c, d) = tempos
    assert b - a == pytest.approx(1, abs=0.1) and c - b == pytest.approx(0.5, abs=0.02) and d - c == pytest.approx(0.5, abs=0.1)
    assert len(audio.abrir(saida)) / TAXA == pytest.approx(d + 0.25, abs=0.15)


def test_canal_esquerdo(tmp_path):
    import wave

    with wave.open(str(tmp_path / "e.wav"), "wb") as w:
        w.setnchannels(2)
        w.setsampwidth(2)
        w.setframerate(48000)
        som = np.zeros((48000, 2), np.int16)
        som[:, 0] = 10000
        w.writeframes(som.tobytes())
    assert abs(audio.abrir(tmp_path / "e.wav", "direito")).max() < 0.01 < abs(audio.abrir(tmp_path / "e.wav", "esquerdo")).max()


def test_arquivo_que_nao_e_audio(tmp_path):
    (tmp_path / "x").write_text("isto não é som")
    with pytest.raises(Recusa):
        audio.abrir(tmp_path / "x")


def test_escolhe_o_recorte_que_termina_em_pergunta():
    f = [(0, 4, "Uma frase."), (4, 8, "Outra frase."), (8, 12, "Quem era?"), (12, 20, "Fim da história.")]
    assert vozes.escolher(f, 20)[2].endswith("Quem era?")


@pytest.fixture
def servidor():
    from app import __main__ as m

    m.Pedido.portaria = m.Portaria()
    s = m.Servidor(("127.0.0.1", 0), m.Pedido)
    threading.Thread(target=s.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{s.server_port}"
    s.shutdown()


def abrir(url, corpo=None, **cabecas):
    try:
        with urllib.request.urlopen(urllib.request.Request(url, corpo, {k.replace("_", "-"): v for k, v in cabecas.items()})) as r:
            return r.status, r.read()
    except urllib.error.HTTPError as e:
        return e.code, e.read()


def test_so_a_propria_pagina_manda(servidor):
    corpo = json.dumps({"texto": "Oi", "opcoes": {"voz": "cadu"}}).encode()
    assert abrir(servidor + "/api/previa", corpo, X_Clone="1")[0] == 200
    assert abrir(servidor + "/api/previa", corpo)[0] == 403
    assert abrir(servidor + "/api/previa", corpo, X_Clone="1", Origin="http://site-qualquer.com")[0] == 403
    assert abrir(servidor + "/api/estado", Host="site-qualquer.com")[0] == 403


def test_caminhos_estranhos_nao_saem_da_pasta(servidor):
    for c in ("/../app/base.py", "/%2e%2e/pyproject.toml", "/som/voz/../fala.wav", "/som/voz/..%2F..%2Fx/timbre.wav", "/som/rascunho/..%2Fajustes", "/som/audio/x/y"):
        assert abrir(servidor + c)[0] == 404, c


def test_codigo_do_celular_trava_depois_de_cinco_erros():
    from app.__main__ import Portaria

    p = Portaria()
    certo = p.codigo
    chave = p.entrar(certo)
    assert p.conhece(f"clone={chave}") and not p.conhece("clone=outra") and p.codigo != certo
    for _ in range(5):
        with pytest.raises(Recusa):
            p.entrar("000000" if p.codigo != "000000" else "111111")
    with pytest.raises(Recusa, match="Espere"):
        p.entrar(p.codigo)
