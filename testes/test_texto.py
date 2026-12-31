import pytest

from app.base import Recusa
from app.texto import LIMITE, frases, por_extenso, trechos


@pytest.mark.parametrize("escrito, falado", [
    ("R$ 1.234,56", "mil duzentos e trinta e quatro reais e cinquenta e seis centavos"),
    ("R$ 1", "um real"),
    ("R$ 6,49 bilhões", "seis vírgula quarenta e nove bilhões de reais"),
    ("R$ 2 mil", "dois mil reais"),
    ("R$ 1.000.000", "um milhão de reais"),
    ("13,2%", "treze vírgula dois por cento"),
    ("1,05", "um vírgula zero cinco"),
    ("às 15h30", "às quinze horas e trinta"),
    ("às 1:05", "às uma hora e cinco"),
    ("2ª vez", "segunda vez"),
    ("em 2026.", "em dois mil e vinte e seis."),
    ("BIP39, 31/12, 1.0.2 e 9999-1234", "BIP39, 31/12, 1.0.2 e 9999-1234"),
])
def test_por_extenso(escrito, falado):
    assert por_extenso(escrito) == falado


def test_frases_nao_quebra_abreviacao():
    assert frases("O Sr. Silva saiu. A Dra. Ana ficou!") == ["O Sr. Silva saiu.", "A Dra. Ana ficou!"]


def test_pergunta_fica_sozinha():
    t = trechos("Ela levou um susto. Quem era? Ninguém sabia.")
    assert [x["pergunta"] for x in t] == [False, True, False]


def test_marcas():
    t = trechos("Oi. [pausa 2,5] Tudo bem. [voz: Dora] [ritmo 0,9] Sou a Dora.")
    assert [(x["texto"], x["pausa"], x["voz"], x["ritmo"]) for x in t] == [
        ("Oi.", 2.5, None, 1.0), ("Tudo bem.", 0.35, None, 1.0), ("Sou a Dora.", 0.8, "Dora", 0.9)]


def test_nada_se_perde_em_texto_comprido():
    texto = "palavra " * 200 + "fim."
    t = trechos(texto)
    assert all(len(x["texto"]) <= LIMITE for x in t)
    assert " ".join(x["texto"] for x in t) == texto


def test_dicionario_e_vazio():
    assert trechos("O Pix caiu.", dicionario=[{"de": "pix", "para": "píquis"}])[0]["falado"] == "O píquis caiu."
    for ruim in ("", "  \n", "..."):
        with pytest.raises(Recusa):
            trechos(ruim)
