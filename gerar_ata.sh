#!/bin/bash
# Atalho: gera a ata usando o ambiente Python já instalado.
#
# Uso (de dentro da pasta ata), depois de colocar o vídeo e a pauta do mês na pasta
# (ou deixá-los em ~/Downloads / gerador_ata/cache — também são procurados lá):
#   ./gerador_ata/gerar_ata.sh               # detecta vídeo, pauta, presença do Meet, ata anterior e saída
#   ./gerador_ata/gerar_ata.sh --verificar   # só mostra o que detectou, sem processar
#   ./gerador_ata/gerar_ata.sh --help        # todas as opções
#
# Python usado (o primeiro que existir): $ATA_PYTHON, ~/.local/tools/ataenv, gerador_ata/.venv, python3.
# O andamento também fica registrado em gerador_ata/cache/ultimo_log.txt
AQUI="$(dirname "$(readlink -f "$0")")"
FERRAMENTAS="$HOME/.local/tools"

PY=""
for c in "$ATA_PYTHON" "$FERRAMENTAS/ataenv/bin/python3" "$AQUI/.venv/bin/python3" "$(command -v python3)"; do
  if [ -n "$c" ] && [ -x "$c" ]; then PY="$c"; break; fi
done
[ -z "$PY" ] && { echo "Python 3 não encontrado (defina ATA_PYTHON)."; exit 1; }

if [ -d "$FERRAMENTAS" ]; then  # máquina da secretaria: temporários e modelos fora do /tmp pequeno
  export TMPDIR="${TMPDIR:-$FERRAMENTAS/tmp}" HF_HOME="${HF_HOME:-$FERRAMENTAS/hf_cache}"
  mkdir -p "$TMPDIR"
fi
mkdir -p "$AQUI/cache"
"$PY" -u "$AQUI/gerar_ata.py" "$@" 2>&1 \
  | grep --line-buffered -vE "UserWarning|warnings.warn" | tee "$AQUI/cache/ultimo_log.txt"
exit "${PIPESTATUS[0]}"
