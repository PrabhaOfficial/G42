"""Local-only launcher: python -m claims.ui or claims-ui.

Starts the FastAPI layer (unless ``--api-url`` points to a running one), then Streamlit as its client.
"""

import argparse
import importlib.util
import subprocess
import sys
import time
from pathlib import Path
from urllib.error import URLError
from urllib.request import urlopen

from claims.config import WORKING_DIR

API_START_SECONDS = 30


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Minimalist, local-only fictional health claims desk.")
    parser.add_argument("--working-dir", type=Path, default=WORKING_DIR, help="Used by the started API")
    parser.add_argument("--port", type=int, default=8501, help="Streamlit port")
    parser.add_argument("--api-port", type=int, default=8000, help="Port for the started API")
    parser.add_argument("--api-url", help="Use an API that is already running instead of starting one")
    args = parser.parse_args(argv)
    for name in ("port", "api_port"):
        if not 1 <= getattr(args, name) <= 65535:
            parser.error(f"--{name.replace('_', '-')} must be between 1 and 65535")
    missing = [m for m in ("streamlit", "httpx", "fastapi", "uvicorn") if importlib.util.find_spec(m) is None]
    if missing:
        print(f'Missing {", ".join(missing)}. Install: python -m pip install -e ".[ui]"', file=sys.stderr)
        return 1

    api: subprocess.Popen[bytes] | None = None
    api_url = args.api_url
    try:
        if not api_url:
            api_url = f"http://127.0.0.1:{args.api_port}"
            api = subprocess.Popen(
                [
                    sys.executable,
                    "-m",
                    "claims.api",
                    "--port",
                    str(args.api_port),
                    "--working-dir",
                    str(args.working_dir.resolve()),
                ]
            )
            if not _wait_for_api(api, api_url):
                print(
                    f"API did not start on port {args.api_port}. If it is in use, pass --api-port "
                    "or --api-url.",
                    file=sys.stderr,
                )
                return 1
        print(f"Claim desk API: {api_url}  (interactive docs: {api_url}/docs)", flush=True)
        return subprocess.call(_streamlit_command(args.port, api_url))
    except KeyboardInterrupt:
        return 130
    finally:
        if api is not None:
            api.terminate()
            try:
                api.wait(timeout=10)
            except subprocess.TimeoutExpired:
                api.kill()


def _wait_for_api(process: subprocess.Popen[bytes], url: str) -> bool:
    until = time.monotonic() + API_START_SECONDS
    while time.monotonic() < until:
        if process.poll() is not None:
            return False
        try:
            with urlopen(f"{url}/health", timeout=1) as response:
                if response.status == 200:
                    return process.poll() is None
        except (URLError, TimeoutError, ConnectionError):
            time.sleep(0.2)
    return False


def _streamlit_command(port: int, api_url: str) -> list[str]:
    return [
        sys.executable,
        "-m",
        "streamlit",
        "run",
        str(Path(__file__).with_name("app.py")),
        "--server.address=127.0.0.1",
        f"--server.port={port}",
        "--server.headless=true",
        "--browser.gatherUsageStats=false",
        "--theme.base=light",
        "--theme.primaryColor=#0F766E",
        "--theme.backgroundColor=#FFFFFF",
        "--theme.secondaryBackgroundColor=#F5F7F8",
        "--theme.textColor=#172B36",
        "--",
        "--api-url",
        api_url,
    ]


if __name__ == "__main__":
    raise SystemExit(main())
