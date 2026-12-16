#!/usr/bin/env bash
set -euo pipefail
command -v python3 >/dev/null || { echo 'Install Python 3.10+ with venv support first.' >&2; exit 1; }
command -v codex >/dev/null || { echo 'Install and sign in to the Linux Codex CLI first.' >&2; exit 1; }
source_dir="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
python3 "$source_dir/install.py" "$@"
printf '\nUse tokenmods in a new terminal. If needed, add ~/.local/bin to PATH:\n'
printf '  export PATH="$HOME/.local/bin:$PATH"\n'
