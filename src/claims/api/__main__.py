"""Local-only API launcher: python -m claims.api or claims-api."""

import argparse
import importlib.util
import os
import sys
from pathlib import Path

from claims.config import WORKING_DIR

API_PORT = 8000
WORKING_DIR_ENV = "CLAIMS_WORKING_DIR"


def app_factory() -> object:
    """Uvicorn factory; the working folder arrives through the environment."""
    from claims.api.app import create_app

    return create_app(Path(os.environ.get(WORKING_DIR_ENV) or WORKING_DIR))


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Local-only claim desk API (FastAPI).")
    parser.add_argument("--working-dir", type=Path, default=WORKING_DIR)
    parser.add_argument("--port", type=int, default=API_PORT)
    args = parser.parse_args(argv)
    if not 1 <= args.port <= 65535:
        parser.error("--port must be between 1 and 65535")
    if importlib.util.find_spec("fastapi") is None or importlib.util.find_spec("uvicorn") is None:
        print('Install the API first: python -m pip install -e ".[api]"', file=sys.stderr)
        return 1
    import uvicorn

    os.environ[WORKING_DIR_ENV] = str(args.working_dir.resolve())
    try:
        uvicorn.run(
            "claims.api.__main__:app_factory",
            factory=True,
            host="127.0.0.1",
            port=args.port,
            workers=1,  # One process: the JSON store serializes writers with an in-process lock.
            log_level="info",
        )
    except KeyboardInterrupt:
        return 130
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
