# Clone de voz

Você escreve, e a sua voz fala. Tudo acontece no seu computador: a gravação, os textos e os áudios não vão para a internet.

![Tela Criar: o texto à esquerda, a escolha da voz e da qualidade à direita](docs/telas/criar-computador.jpg)

## Instalar no Windows

Precisa de Windows de 64 bits, um processador de 2013 para cá (com AVX2), 8 GB de memória livre e uns 5 GB no disco. Placa de vídeo não é usada.

1. Instale o [Git para Windows](https://git-scm.com/download/win), se ainda não tiver.
2. No PowerShell, sem ser como administrador:

   ```powershell
   cd $HOME
   git clone https://github.com/digitalrobertlima/clone-de-voz
   .\clone-de-voz\ligar.cmd
   ```

3. Na página que abrir, clique em **Baixar e começar**. São uns 2 GB, uma vez só.

Na primeira vez, a página mostra quanto já baixou. Se fechar no meio, abra de novo e clique no mesmo botão: ela continua de onde parou.

![Primeiro uso: uma barra para cada arquivo que está baixando](docs/telas/baixando.jpg)

Nos outros dias, abra `ligar.cmd`, na pasta `clone-de-voz`. Ele busca a versão nova sozinho. Fechou a janela preta, o programa para; o áudio que estava no meio continua na próxima vez.

No Linux: instale o [uv](https://docs.astral.sh/uv/) e rode `./ligar.sh`.

## Clonar a sua voz

![Tela de gravação: um texto para ler, o nível do microfone e o relógio](docs/telas/gravar.jpg)

1. Em **Vozes**, toque em **Clonar uma voz** e leia o texto, ou envie um áudio ou vídeo.
2. O app escreve o que ouviu e escolhe dois recortes. Confira se o texto bate palavra por palavra.
3. Dê um nome e confirme que a voz é sua ou que a pessoa autorizou.

A narração usa só o timbre, e fica mais solta. As perguntas usam também o seu jeito de falar, para acertar a entonação do fim. Em **Personalizar** dá para mudar isso.

## O que dá para fazer

- **Misturar vozes no mesmo texto**, com marcas:

  | Marca | O que faz |
  | --- | --- |
  | `[pausa 1,5]` | silêncio de um segundo e meio |
  | `[voz: Dora]` | troca de voz dali em diante |
  | `[ritmo 0,9]` | fala mais devagar dali em diante |

- **Personalizar** emoção, ritmo, tom, pausas, formato (MP3, WAV, M4A, OGG) e volume no padrão do YouTube.
- **Refazer só um trecho**, mudar o texto dele ou escolher entre as tentativas. Também sai a legenda em SRT.
- **Inventar uma voz** a partir de uma descrição, como “senhor de 70 anos, voz rouca e bem-humorada”.
- **Usar vozes prontas**, que falam quase na hora: Santa, Alex, Dora, Cadu e Jeff.
- **Ensinar a pronúncia** de nomes e siglas. Números, reais, porcentagens e horas viram palavras sozinhos.

![Um áudio pronto, dividido em trechos, com as tentativas e o acabamento](docs/telas/audio-computador.jpg)

O app escuta cada trecho que gerou. Se o clone engolir palavras, ele tenta de novo. Nas perguntas, faz duas tentativas e fica com a que mais sobe a voz no fim.

![As mesmas telas no tablet e no celular](docs/telas/tablet-e-celular.jpg)

## Usar pelo celular

Abra `ligar-com-celular.cmd`. A tela **Ajustes** mostra o endereço e um código de seis números, que vale para um aparelho. Só funciona na mesma Wi-Fi. Se o Windows perguntar, permita só em **redes privadas**. Pelo celular, a gravação entra como arquivo, porque o navegador só libera o microfone no próprio computador.

## Quanto demora

Medido em 31/12/2026 numa máquina de nuvem com 4 núcleos, limitada às instruções AVX2 que um notebook comum tem:

| Qualidade | Espera por segundo de áudio, em cada tentativa |
| --- | --- |
| Equilibrado, narração | 4,7 s |
| Equilibrado, pergunta | 5 a 7,5 s |
| Vozes prontas | menos de 1 s |

Cada computador tem o seu tempo. O app mede o seu na primeira fala e passa a avisar a espera antes de começar.

## Privacidade

- Gravações, vozes e áudios ficam em `clone-de-voz-dados`, na sua pasta de usuário, fora deste repositório. Para apagar tudo, apague essa pasta.
- A internet só é usada para baixar o programa e os modelos, com a soma de cada arquivo grande conferida.
- Sem `--celular`, nenhum outro aparelho consegue acessar.
- Clone só vozes suas ou autorizadas, e avise quem ouve. Os arquivos levam nos metadados a frase “Voz sintética gerada por computador”.

## Licenças

O código deste repositório é MIT. O que ele baixa tem licença própria:

| Peça | Licença |
| --- | --- |
| [Qwen3-TTS](https://github.com/QwenLM/Qwen3-TTS), os modelos de clone | Apache 2.0 |
| [qwentts.cpp](https://github.com/ServeurpersoCom/qwentts.cpp), o motor | MIT |
| [Kokoro](https://huggingface.co/hexgrad/Kokoro-82M) (Santa, Alex, Dora) | Apache 2.0 |
| [Vozes do Piper](https://huggingface.co/rhasspy/piper-voices) (Cadu, Jeff) | CC0 |
| [Whisper](https://github.com/SYSTRAN/faster-whisper), o ouvido | MIT |
| phonemizer e espeak-ng, a pronúncia das vozes prontas | GPL 3 |
| ffmpeg | LGPL/GPL |

## Mexer no código

[`AGENTS.md`](AGENTS.md) explica o projeto para quem for continuar, pessoa ou IA. `app/` é o servidor em Python, `web/` é a página, sem bibliotecas, e [`motor/`](motor/LEIA-ME.md) explica o motor.

```sh
uv run --with pytest pytest -q testes
uv run python testes/ponta_a_ponta.py motor-1-linux.zip   # baixa uns 2 GB e clona uma voz inventada
```
