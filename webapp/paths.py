"""Where the web app keeps its own state (never inside git)."""

import os
from pathlib import Path

STATE_DIR = Path(os.environ.get("SHOPPING_STATE_DIR", ".webapp")).absolute()
FIREFOX_PROFILE = STATE_DIR / "firefox-profile"
STATUS_FILE = STATE_DIR / "status.json"
LOG_FILE = STATE_DIR / "job.log"
LOCK_FILE = STATE_DIR / "job.lock"
PASSWORD_FILE = STATE_DIR / "password.json"
