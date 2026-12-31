"""Fetch receipts in the background and record the progress for the web page.

Usage: python -m webapp.jobs auto|refresh
"""

import contextlib
import fcntl
import json
import os
import subprocess
import sys
import traceback
from datetime import datetime
from typing import Any, Dict, Optional

import requests

from config import LidlConfig
from storage import load_existing_receipts
from workflows import initial_setup, update_data
from workflows.progress_display import ProgressState, ReceiptProgressDisplay

from . import paths
from .firefox import lidl_session

MODES = ("auto", "refresh")
LOGIN_NEEDED = "Du bist nicht bei Lidl Plus angemeldet, oder die Anmeldung ist abgelaufen."


class JobError(Exception):
    """A failure with a message for the user."""

    def __init__(self, message: str, login_needed: bool = False) -> None:
        super().__init__(message)
        self.login_needed = login_needed


# --- Status -------------------------------------------------------------------


def read_status() -> Dict[str, Any]:
    try:
        return json.loads(paths.STATUS_FILE.read_text(encoding="utf-8"))
    except (FileNotFoundError, json.JSONDecodeError):
        return {}


def write_status(**changes: Any) -> None:
    status = {**read_status(), **changes}
    temp = paths.STATUS_FILE.with_suffix(".tmp")
    temp.write_text(json.dumps(status, ensure_ascii=False), encoding="utf-8")
    os.replace(temp, paths.STATUS_FILE)


@contextlib.contextmanager
def job_lock():
    """Yield True if this process got the lock, False if a job is running."""
    paths.STATE_DIR.mkdir(parents=True, exist_ok=True)
    with open(paths.LOCK_FILE, "w") as file:
        try:
            fcntl.flock(file, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            yield False
            return
        yield True


def is_running() -> bool:
    with job_lock() as free:
        return not free


# --- Job ----------------------------------------------------------------------


def open_session(browser: Optional[str] = None) -> requests.Session:
    """Replaces the terminal login of the original workflows."""
    session = lidl_session(paths.FIREFOX_PROFILE)
    if not session.cookies:
        raise JobError(LOGIN_NEEDED, login_needed=True)
    try:
        response = session.get(
            f"{LidlConfig.get_tickets_url()}?country={LidlConfig.get_country_code()}&page=1",
            timeout=LidlConfig.DEFAULT_TIMEOUT,
        )
    except requests.RequestException as error:
        raise JobError(f"Lidl ist nicht erreichbar: {type(error).__name__}") from error
    if response.status_code == 401:
        raise JobError(LOGIN_NEEDED, login_needed=True)
    if not response.ok:
        raise JobError(f"Lidl hat die Anfrage abgelehnt (HTTP {response.status_code}).")
    try:
        items = response.json().get("items")
    except ValueError as error:
        # A login page instead of data
        raise JobError(LOGIN_NEEDED, login_needed=True) from error
    if not items:
        raise JobError("In deinem Lidl-Plus-Konto sind keine Kassenbons.")
    return session


def report_progress(self: ReceiptProgressDisplay, state: ProgressState) -> None:
    write_status(current=state.current, total=state.total, errors=state.errors)


def run(mode: str) -> bool:
    """Run one job. Returns False if it failed or another one is running."""
    with job_lock() as free:
        if not free:
            print("Es läuft bereits ein Abruf.")
            return False

        # Swapped in here, so the original files can stay as they are.
        # workflows/__init__ exports functions with the same names as the
        # modules, so the modules have to be looked up in sys.modules.
        for name in ("workflows.initial_setup", "workflows.update_workflow"):
            sys.modules[name].setup_and_test_session = open_session
        ReceiptProgressDisplay.render = report_progress

        write_status(
            state="running", mode=mode, started=_now(), current=0, total=0, errors=0,
            message="", login_needed=False,
        )
        before = len(load_existing_receipts()[1])
        try:
            with open(paths.LOG_FILE, "w", encoding="utf-8", buffering=1) as log, \
                    contextlib.redirect_stdout(log), contextlib.redirect_stderr(log):
                try:
                    if mode == "refresh":
                        initial_setup(refresh=True)
                    elif before == 0:
                        initial_setup()
                    else:
                        update_data()
                except Exception:
                    traceback.print_exc()
                    raise
        except JobError as error:
            write_status(state="failed", finished=_now(), message=str(error), login_needed=error.login_needed)
            return False
        except Exception as error:
            write_status(state="failed", finished=_now(), message=f"Unerwarteter Fehler: {error}")
            return False

        now = _now()
        added = len(load_existing_receipts()[1]) - before
        write_status(state="done", finished=now, last_success=now, added=added)
        return True


def _now() -> str:
    return datetime.now().isoformat(timespec="seconds")


def start(mode: str) -> None:
    """Start a job in its own process, so it survives a closed page."""
    subprocess.Popen(
        [sys.executable, "-m", "webapp.jobs", mode],
        stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True,
    )


if __name__ == "__main__":
    if len(sys.argv) != 2 or sys.argv[1] not in MODES:
        sys.exit(__doc__)
    sys.exit(0 if run(sys.argv[1]) else 1)
