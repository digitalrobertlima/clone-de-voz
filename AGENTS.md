# Para quem for continuar este projeto, pessoa ou IA

App que clona voz e lê textos, inteiro no computador da pessoa. O programa não usa nenhuma IA de fora: funciona com a internet desligada depois da primeira instalação. O README explica o uso.

## Como está organizado

- `ligar.cmd` chama `ferramentas.ps1`, que baixa o `uv`; o `uv` instala o Python e as bibliotecas do `uv.lock` e abre `python -m app`.
- `app/texto.py`: do texto aos trechos (marcas, números por extenso, dicionário).
- `app/vozes.py`: cadastro de vozes e qual referência usar em cada trecho.
- `app/motor.py`: abre o `tts-server` (qwentts.cpp) e conversa com ele. `app/prontas.py`: Kokoro e Piper. `app/ouvido.py`: Whisper.
- `app/fila.py`: gera, confere, escolhe a melhor tentativa e monta. `app/audio.py`: medidas e ffmpeg.
- `app/modelos.py`: o que é baixado, de onde e com qual soma.
- `app/__main__.py`: servidor e a lista fechada de ações (`ACOES`).
- `web/`: a página, sem bibliotecas nem etapa de montagem.

## Regras

1. Nenhum áudio de pessoa entra no repositório, nem em teste, nem em imagem. Use uma voz pronta como referência.
2. Texto para a pessoa sempre em português simples. Mudou uma tela? Troque as imagens de `docs/telas`, em computador, tablet e celular.
3. Texto que chega pela página nunca vira comando nem caminho de arquivo.
4. Todo arquivo novo para baixar leva a soma SHA-256 e uma licença que permita uso comercial.
5. Mudanças vão por PR. O dono aprova o merge.

## O que já se aprendeu

- Narração sai melhor só com o timbre; pergunta, com a transcrição da referência. Entre as tentativas de uma pergunta, fica a que mais sobe no fim.
- Trecho com menos de umas cinco palavras sai menos parecido com a pessoa.
- O pacote oficial em Python compactado em 8 bits fala sem sentido em processador com AVX2.
- Este repositório usa SHA-256: o `actions/checkout` não consegue buscá-lo, por isso o workflow usa `git` direto.

## Conferir

```sh
uv run --with pytest pytest -q testes
```

O teste de ponta a ponta roda no GitHub Actions a cada PR, em Windows e Linux.
