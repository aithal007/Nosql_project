"""Export the README's Mermaid diagrams as .mmd sources, PNG (for slides) and SVG (for print).

    python docs/diagrams/export_diagrams.py

The README is the single source: GitHub draws its ```mermaid blocks directly. This script copies each
block to docs/diagrams/<name>.mmd and renders it with mermaid-cli, so the slides use the same pictures.
Needs Node.js (npx) and an installed Chrome or Edge; set CHROME=<path to the browser> if it is not found.
"""
from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "docs" / "diagrams"
MERMAID_CLI = "@mermaid-js/mermaid-cli@11.4.2"
# README order -> file name. A new diagram in the README needs a name here.
NAMES = ["01_architecture", "02_deployment", "03_run_sequence", "04_batching",
         "05_parsing", "06_pipelines", "07_schema", "08_correctness"]
BROWSERS = [r"C:\Program Files\Google\Chrome\Application\chrome.exe",
            r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
            "/usr/bin/google-chrome", "/usr/bin/chromium", "/usr/bin/chromium-browser",
            "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome"]


def main() -> None:
    blocks = re.findall(r"```mermaid\n(.*?)```", (ROOT / "README.md").read_text(encoding="utf-8"), re.S)
    assert len(blocks) == len(NAMES), f"README has {len(blocks)} Mermaid blocks, NAMES lists {len(NAMES)}"
    browser = os.environ.get("CHROME") or next((b for b in BROWSERS if Path(b).exists()), None)
    assert browser, "no Chrome/Edge found: set CHROME=<path to the browser>"
    npx = shutil.which("npx")
    assert npx, "npx not found: install Node.js"

    with tempfile.TemporaryDirectory() as tmp:
        cfg = Path(tmp) / "puppeteer.json"
        cfg.write_text(json.dumps({"executablePath": browser, "args": ["--no-sandbox"]}))
        env = dict(os.environ, PUPPETEER_SKIP_DOWNLOAD="1")
        for name, block in zip(NAMES, blocks):
            src = OUT / f"{name}.mmd"
            src.write_bytes(block.encode())
            for ext, extra in (("png", ["-s", "3"]), ("svg", [])):
                subprocess.run([npx, "-y", MERMAID_CLI, "-i", str(src), "-o", str(OUT / f"{name}.{ext}"),
                                "-p", str(cfg), "-b", "white", "-q", *extra], check=True, env=env)
            print(f"{name}: .mmd .png .svg")


if __name__ == "__main__":
    main()
