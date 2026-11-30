"""Render the Mermaid diagrams (.mmd) in this folder as PNG (for slides) and SVG (for print).

    python docs/diagrams/export_diagrams.py

The .mmd files are the source. Every one is rendered with mermaid-cli.
Needs Node.js (npx) and an installed Chrome or Edge; set CHROME=<path to the browser> if it is not found.
"""
from __future__ import annotations

import json
import os
import shutil
import subprocess
import tempfile
from pathlib import Path

OUT = Path(__file__).resolve().parent
MERMAID_CLI = "@mermaid-js/mermaid-cli@11.4.2"
BROWSERS = [r"C:\Program Files\Google\Chrome\Application\chrome.exe",
            r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
            "/usr/bin/google-chrome", "/usr/bin/chromium", "/usr/bin/chromium-browser",
            "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome"]


def main() -> None:
    browser = os.environ.get("CHROME") or next((b for b in BROWSERS if Path(b).exists()), None)
    assert browser, "no Chrome/Edge found: set CHROME=<path to the browser>"
    npx = shutil.which("npx")
    assert npx, "npx not found: install Node.js"

    with tempfile.TemporaryDirectory() as tmp:
        cfg = Path(tmp) / "puppeteer.json"
        cfg.write_text(json.dumps({"executablePath": browser, "args": ["--no-sandbox"]}))
        env = dict(os.environ, PUPPETEER_SKIP_DOWNLOAD="1")
        for src in sorted(OUT.glob("*.mmd")):
            name = src.stem
            for ext, extra in (("png", ["-s", "3"]), ("svg", [])):
                subprocess.run([npx, "-y", MERMAID_CLI, "-i", str(src), "-o", str(OUT / f"{name}.{ext}"),
                                "-p", str(cfg), "-b", "white", "-q", *extra], check=True, env=env)
            print(f"{name}: .mmd .png .svg")


if __name__ == "__main__":
    main()
