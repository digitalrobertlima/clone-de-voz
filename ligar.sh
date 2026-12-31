#!/bin/sh
# Liga o clone de voz no Linux. Precisa do uv: https://docs.astral.sh/uv/
cd "$(dirname "$0")" || exit 1
exec uv run --locked python -m app "$@"
