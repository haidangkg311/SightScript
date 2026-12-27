# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
"""Command line entry point. Without a subcommand it opens the desktop application."""

from __future__ import annotations

import argparse
import json
import sys
from collections.abc import Sequence
from pathlib import Path

from . import __version__, update
from .backends.windows import shortcut
from .domain.errors import DomainError
from .paths import DataPaths


def _parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="sightscript", description="Teach a program what to see and what to press, and run it.")
    p.add_argument("--version", action="version", version=__version__)
    p.add_argument("--data-dir", type=Path, help="override the user data directory")
    p.add_argument("--language", choices=["en", "vi"], help="desktop language")
    p.add_argument("--icon", action="store_true", help=argparse.SUPPRESS)  # Start.cmd: put the icon into the folder of the application
    sub = p.add_subparsers(dest="command")
    o = sub.add_parser("ocr", help="read text from an image, or test the engine without one")
    o.add_argument("image", type=Path, nargs="?")
    return p


def _ocr(image: Path | None) -> int:
    import cv2
    import numpy as np

    from .vision.frame import load_image
    from .vision.ocr import make_engine

    engine = make_engine()
    if image:
        r = engine.read(load_image(image))
        print(json.dumps({"text": r.text, "score": r.confidence}, ensure_ascii=False))
        return 0
    drawn = np.full((44, 260, 3), 40, np.uint8)
    cv2.putText(drawn, "1,234,567", (10, 31), cv2.FONT_HERSHEY_SIMPLEX, 0.9, (235, 235, 235), 2, cv2.LINE_AA)
    r = engine.read(drawn)
    ok = r.text == "1,234,567"
    print(f"text recognition: {'PASS' if ok else 'FAIL'} read {r.text!r} score={r.confidence}")
    return 0 if ok else 1


LOG_MOST = 1_000_000


def _log_to(folder: Path) -> None:
    """Started from the icon there is no black window, so what would be written there goes into a file."""
    folder.mkdir(parents=True, exist_ok=True)
    file = folder / "app.log"
    fresh = not file.exists() or file.stat().st_size > LOG_MOST
    sys.stdout = sys.stderr = open(file, "w" if fresh else "a", buffering=1, encoding="utf-8", errors="replace")


def _failed(text: str) -> None:
    print(text, file=sys.stderr)
    if update.windowed():
        shortcut.alert(text)


def main(argv: Sequence[str] | None = None) -> int:
    args = _parser().parse_args(argv)
    paths = DataPaths(args.data_dir) if args.data_dir else DataPaths.default()
    try:
        if update.windowed():
            _log_to(paths.logs)
        if args.command == "ocr":
            return _ocr(args.image)
        try:
            from .ui.main import run_gui
        except ImportError as exc:
            _failed(f"The desktop UI needs the 'gui' extra: pip install -e '.[gui]' ({exc})")
            return 3
        return run_gui(paths, args.language, icon=args.icon)
    except (DomainError, OSError, ValueError) as exc:
        _failed(f"error: {exc}")
        return 2
