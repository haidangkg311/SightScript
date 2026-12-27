#!/usr/bin/env bash
# AlmaLinux/RHEL 8+ developer setup inside ./.venv. Needs Python 3.12; installs nothing system-wide.
set -euo pipefail
cd "$(dirname "$0")/.."
python=${PYTHON:-python3.12}
command -v "$python" >/dev/null || { echo "Python 3.12 not found. Install it or set PYTHON=/path/to/python3.12." >&2; exit 1; }
"$python" -m venv .venv
.venv/bin/python -m pip install --disable-pip-version-check -r requirements/linux-dev-py312.txt
.venv/bin/python -m pip install --disable-pip-version-check --no-deps -e .
.venv/bin/python -m sightscript ocr
echo "Ready. Start the desktop with: .venv/bin/python -m sightscript"
