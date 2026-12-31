# Motor

O motor é o [qwentts.cpp](https://github.com/ServeurpersoCom/qwentts.cpp) (MIT), que roda o Qwen3-TTS no processador. O GitHub Actions deste repositório o compila do código, sempre no mesmo ponto (`QWENTTS` em `.github/workflows/motor.yml`), testa e publica. O app baixa o resultado e confere a soma.

`processador-comum.patch` faz dois ajustes:

- `QWEN_THREADS`: quantos núcleos usar.
- `QWEN_REF_SEED`: quantos quadros da gravação de referência são refeitos antes de cada fala. Com 25 no lugar de todos, a espera cai e o som é praticamente o mesmo (correlação de 0,996).

A compilação liga o `GGML_LLAMAFILE`, que acelera processadores com AVX2.

**Trocar a versão do motor:** mude `QWENTTS` e `MOTOR` no workflow, e `MOTOR_VERSAO` em `app/modelos.py`.
