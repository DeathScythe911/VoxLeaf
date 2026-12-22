#!/bin/sh
set -eu
cd "$(dirname "$0")"
root=$(pwd -P)
python=${VOXLEAF_PYTHON:-python3}
"$python" scripts/python-check.py
if [ ! -x .venv/bin/python ]; then
    "$python" -m venv .venv
fi
.venv/bin/python scripts/python-check.py
.venv/bin/python -m pip install -r requirements-desktop.txt
case "${1:-}" in
    --skip-ai) ;;
    '')
        .venv/bin/python -m pip install -r requirements-desktop-ai.txt
        data_dir=$(.venv/bin/python -m voxleaf.desktop --print-data-dir)
        APP_ENV=desktop DATA_DIR="$data_dir" .venv/bin/python scripts/download-local-models.py
        ;;
    *) printf 'Usage: %s [--skip-ai]\n' "$0" >&2; exit 2 ;;
esac
.venv/bin/python - "$root" <<'PY'
from pathlib import Path
import os
import sys

root = Path(sys.argv[1])
apps = Path(os.environ.get('XDG_DATA_HOME') or Path.home() / '.local' / 'share') / 'applications'
apps.mkdir(parents=True, exist_ok=True)

def desktop_arg(value):
    escaped = ''.join('\\' + char if char in '\\"$`' else char for char in str(value))
    return '"' + escaped.replace('\\', '\\\\').replace('%', '%%') + '"'

(apps / 'voxleaf.desktop').write_text(
    '[Desktop Entry]\nType=Application\nName=VoxLeaf\n'
    f'Exec={desktop_arg(root / "start-desktop.sh")}\n'
    'Terminal=false\nCategories=AudioVideo;Audio;\n', encoding='utf-8',
)
PY
printf '%s\n' 'Installed. Open VoxLeaf from your applications menu.'
