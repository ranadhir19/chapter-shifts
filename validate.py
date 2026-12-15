#!/usr/bin/env python3
"""Chapter Shifts harness: pack validation + compile checks.

Run before every commit/deploy. Exit 0 = green.
Covers: every pack in packs/ passes tools/validate_packs.py; backend,
tools and tests byte-compile; the frontend build exists (the service
serves frontend/dist, so a missing build is a broken deploy).
"""
import py_compile
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent


def main():
    failures = []
    packs = sorted((ROOT / "packs").glob("*.json"))
    if not packs:
        failures.append("no packs found in packs/")
    for pack in packs:
        r = subprocess.run(
            [sys.executable, str(ROOT / "tools" / "validate_packs.py"),
             str(pack)], capture_output=True, text=True)
        print(r.stdout.strip())
        if r.returncode != 0:
            failures.append(f"pack validation failed: {pack.name}")
            print(r.stderr.strip())
    for target in [ROOT / "backend" / "app" / "engine.py",
                   ROOT / "backend" / "app" / "main.py",
                   ROOT / "tools" / "validate_packs.py",
                   ROOT / "tests" / "playthrough.py"]:
        try:
            py_compile.compile(str(target), doraise=True)
        except py_compile.PyCompileError as exc:
            failures.append(f"compile failed: {target.name}: {exc}")
    if not (ROOT / "frontend" / "dist" / "index.html").exists():
        failures.append("frontend/dist missing - run: "
                        "cd frontend && npm run build")
    if failures:
        print("VALIDATE: FAIL")
        for f in failures:
            print(" -", f)
        return 1
    print("VALIDATE: PASS")
    return 0


if __name__ == "__main__":
    sys.exit(main())
