#!/usr/bin/env bash
# V21: build a wheel, install it into a fresh virtual environment and run it from an empty directory.
# Usage: scripts/clean_install_check.sh [work directory]
set -euo pipefail
repo=$(cd "$(dirname "$0")/.." && pwd)
work=${1:-$(mktemp -d)}
python=${PYTHON:-python3.12}
mkdir -p "$work/run"
"$python" -m venv "$work/venv"
py="$work/venv/bin/python"
"$py" -m pip install --quiet --disable-pip-version-check -r "$repo/requirements/linux-py312.txt"
"$py" -m pip wheel --quiet --disable-pip-version-check --no-deps -w "$work" "$repo"
"$py" -m pip install --quiet --disable-pip-version-check --no-deps "$work"/sightscript-*.whl
cd "$work/run"
export QT_QPA_PLATFORM=offscreen SIGHTSCRIPT_HOME="$work/data"
"$py" -m sightscript --version
"$py" -m sightscript ocr
"$py" - <<'PY'
import sys
from PySide6.QtCore import QTimer
from PySide6.QtWidgets import QApplication
from sightscript.paths import DataPaths
from sightscript.ui.main import PAGES, MainWindow
app = QApplication(sys.argv)
w = MainWindow(DataPaths.default())
w.show()
for lang in ("en", "vi"):
    w.set_language(lang)
    for p in PAGES:
        w.show_page(p.key)
        app.processEvents()
assert not w.t.missing, w.t.missing
w.close()
print("offscreen GUI: all pages opened in both languages")
PY
echo "CLEAN INSTALL PASS ($work)"
