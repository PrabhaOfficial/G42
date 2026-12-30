"""Filesystem locations, storage constants and settings locations.

Paths resolve from the source tree, so the package must be installed in editable mode
(``pip install -e .``) for the default ``data/`` folders to be found.
"""

from pathlib import Path
from typing import Final

PROJECT_ROOT: Final = Path(__file__).resolve().parents[2]
DATA_DIR: Final = PROJECT_ROOT / "data"
MOCK_DIR: Final = DATA_DIR / "mock"
WORKING_DIR: Final = DATA_DIR / "working"

SEED_FILE_NAME: Final = "seed.json"
DATABASE_FILE_NAME: Final = "database.json"
LOCK_FILE_NAME: Final = ".write.lock"
SCHEMA_VERSION: Final = 1

CONFIG_DIR: Final = PROJECT_ROOT / "config"
AI_CONFIG_FILE: Final = CONFIG_DIR / "ai.toml"
AI_CONFIG_ENV: Final = "CLAIMS_AI_CONFIG"
AI_PROFILE_ENV: Final = "CLAIMS_AI_PROFILE"
