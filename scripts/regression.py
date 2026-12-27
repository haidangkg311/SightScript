# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
"""Full regression: lint, types, all tests in parallel with coverage.

    python scripts/regression.py [--workers 4] [--out reports/release]

Writes ``report.json`` and ``report.md`` from what actually ran. A test that did not run is listed as NOT RUN.
"""

from __future__ import annotations

import argparse
import json
import os
import platform
import subprocess
import sys
import time
import xml.etree.ElementTree as ET
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor
from importlib.metadata import version
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PORTABLE = ("domain", "persistence", "training", "vision", "backends/frames.py")
VPLAN = [f"V{n}" for n in range(16, 26)]


def step(name: str, cmd: list[str], env: dict[str, str]) -> dict[str, object]:
    began = time.perf_counter()
    done = subprocess.run(cmd, cwd=ROOT, env=env, capture_output=True, text=True)
    seconds = round(time.perf_counter() - began, 1)
    tail = (done.stdout + done.stderr).strip().splitlines()[-25:]
    print(f"{'PASS' if done.returncode == 0 else 'FAIL'}  {name}  {seconds} s", flush=True)
    if done.returncode:
        print("\n".join(tail))
    return {"name": name, "command": " ".join(["python", *cmd[1:]]), "exit": done.returncode, "seconds": seconds, "tail": tail}


def read_junit(file: Path) -> tuple[dict[str, dict[str, int]], dict[str, int], list[dict[str, str]]]:
    by_id: dict[str, dict[str, int]] = defaultdict(lambda: {"passed": 0, "failed": 0, "not_run": 0})
    total, not_run = {"passed": 0, "failed": 0, "not_run": 0}, []
    for case in ET.parse(file).iter("testcase"):
        skipped = case.find("skipped")
        failed = case.find("failure") is not None or case.find("error") is not None
        result = "failed" if failed else "not_run" if skipped is not None else "passed"
        total[result] += 1
        if skipped is not None:
            not_run.append({"test": f"{case.get('classname')}::{case.get('name')}", "reason": skipped.get("message") or ""})
        for prop in case.iter("property"):
            if prop.get("name") == "vplan":
                by_id[prop.get("value") or ""][result] += 1
    return dict(by_id), total, not_run


def coverage(file: Path) -> dict[str, float]:
    files = json.loads(file.read_text("utf-8"))["files"]
    groups: dict[str, list[int]] = defaultdict(lambda: [0, 0])
    for name, data in files.items():
        name = name.replace("\\", "/")
        inside = name.split("sightscript/", 1)[-1] if "sightscript/" in name else ""
        keys = ["all"]
        if inside:
            keys.append("sightscript")
            part = "/".join(inside.split("/")[:2]) if inside.startswith("backends/") else inside.split("/")[0]
            keys.append(part)
            if inside.startswith(PORTABLE):
                keys.append("portable business logic")
        for key in keys:
            groups[key][0] += data["summary"]["covered_lines"]
            groups[key][1] += data["summary"]["num_statements"]
    return {k: round(100 * c / n, 1) for k, (c, n) in sorted(groups.items()) if n}


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--workers", default=str(min(4, os.cpu_count() or 1)))
    ap.add_argument("--out", type=Path, default=ROOT / "reports" / "release")
    args = ap.parse_args()
    out: Path = args.out.resolve()
    out.mkdir(parents=True, exist_ok=True)
    env = {**os.environ, "QT_QPA_PLATFORM": "offscreen", "COVERAGE_CORE": "sysmon", "COVERAGE_FILE": str(out / ".coverage")}
    py = sys.executable
    junit, cov = out / "junit.xml", out / "coverage.json"
    checks = [
        ("lint", [py, "-m", "ruff", "check", "."]),
        ("types", [py, "-m", "mypy"]),
    ]
    with ThreadPoolExecutor(max_workers=max(1, min(4, int(args.workers)))) as pool:  # independent of each other
        steps = list(pool.map(lambda c: step(c[0], c[1], env), checks))
    steps += [
        step("tests", [py, "-m", "pytest", "-q", "-n", args.workers, "--cov=sightscript", "--cov-report=", f"--cov-report=json:{cov}",
                       f"--junitxml={junit}"], env),
    ]  # fmt: skip
    by_id, total, not_run = read_junit(junit)
    percent = coverage(cov)
    commit = subprocess.run(["git", "rev-parse", "--short", "HEAD"], cwd=ROOT, capture_output=True, text=True).stdout.strip()
    dirty = bool(subprocess.run(["git", "status", "--porcelain", "--", "src", "tests"], cwd=ROOT, capture_output=True, text=True).stdout.strip())
    plan = {}
    for v in VPLAN:
        n = by_id.get(v, {"passed": 0, "failed": 0, "not_run": 0})
        plan[v] = {**n, "result": "FAIL" if n["failed"] else "PASS" if n["passed"] else "NOT RUN"}
    good = all(s["exit"] == 0 for s in steps) and all(p["result"] == "PASS" for p in plan.values())
    good = good and percent.get("portable business logic", 0) >= 85
    report = {
        "version": version("sightscript"), "commit": commit + ("+changes" if dirty else ""), "data": "SYNTHETIC", "result": "PASS" if good else "FAIL",
        "host": {"system": platform.freedesktop_os_release().get("PRETTY_NAME", platform.system()) if sys.platform == "linux" else platform.platform(),
                 "python": platform.python_version(), **{p: version(p) for p in ("numpy", "opencv-python-headless", "PySide6-Essentials")}},
        "steps": steps, "tests": total, "not_run": not_run, "vplan": plan, "coverage_percent": percent,
    }  # fmt: skip
    text = json.dumps(report, indent=1, ensure_ascii=False).replace(str(ROOT) + "/", "").replace(str(Path.home()), "~")  # no personal paths
    (out / "report.json").write_text(text + "\n", "utf-8")
    report = json.loads(text)
    lines = [
        f"# Regression report {report['version']}", "",
        f"Result: **{report['result']}** at commit `{report['commit']}`. All data is synthetic; nothing here was measured with a real program or on Windows.", "",
        "Host: " + ", ".join(f"{k} {v}" for k, v in report["host"].items()), "",
        "| Step | Exit | Time | Command |", "|---|---|---|---|",
        *(f"| {s['name']} | {s['exit']} | {s['seconds']} s | `{s['command']}` |" for s in report["steps"]), "",
        f"Tests: {total['passed']} passed, {total['failed']} failed, {total['not_run']} not run.", "",
        "| Test plan | Result | Passed | Failed | Not run |", "|---|---|---|---|---|",
        *(f"| {v} | {p['result']} | {p['passed']} | {p['failed']} | {p['not_run']} |" for v, p in plan.items()), "",
        "| Line coverage | % |", "|---|---|", *(f"| {k} | {v} |" for k, v in percent.items()), "", "Not run:", "",
        *(f"- `{n['test']}`: {n['reason']}" for n in not_run), "",
    ]  # fmt: skip
    (out / "report.md").write_text("\n".join(lines), "utf-8")
    (out / ".coverage").unlink(missing_ok=True)
    print(f"{report['result']}  {total}  portable {percent.get('portable business logic')}%  -> {out / 'report.md'}")
    return 0 if good else 1


if __name__ == "__main__":
    raise SystemExit(main())
