"""Read the Lidl cookies from the Firefox that runs next to the web app.

browser_cookie3 copies cookies.sqlite without its write-ahead log, so it can
miss a login that Firefox stored only moments ago. This reader copies both.
"""

import json
import shutil
import sqlite3
import tempfile
from pathlib import Path
from typing import List, Tuple

import lz4.block
import requests

from config import LidlConfig

Cookie = Tuple[str, str, str, str, bool]  # host, path, name, value, secure


def _matches(host: str, domain: str) -> bool:
    host, domain = host.lstrip("."), domain.lstrip(".")
    return host == domain or host.endswith("." + domain)


def _stored_cookies(profile: Path) -> List[Cookie]:
    if not (profile / "cookies.sqlite").exists():
        return []
    with tempfile.TemporaryDirectory() as temp:
        for name in ("cookies.sqlite", "cookies.sqlite-wal"):
            if (profile / name).exists():
                shutil.copyfile(profile / name, Path(temp) / name)
        connection = sqlite3.connect(Path(temp) / "cookies.sqlite")
        try:
            rows = connection.execute(
                "SELECT host, path, name, value, isSecure FROM moz_cookies"
            ).fetchall()
        finally:
            connection.close()
    return [(h, p, n, v, bool(s)) for h, p, n, v, s in rows]


def _session_cookies(profile: Path) -> List[Cookie]:
    """Cookies without an expiry date are only in Firefox's session file."""
    path = profile / "sessionstore-backups" / "recovery.jsonlz4"
    if not path.exists():
        return []
    data = json.loads(lz4.block.decompress(path.read_bytes()[8:]))
    return [
        (c.get("host", ""), c.get("path", "/"), c.get("name", ""), c.get("value", ""), bool(c.get("secure")))
        for c in data.get("cookies", [])
    ]


def lidl_session(profile: Path) -> requests.Session:
    """Build a requests session with all Lidl cookies of the profile."""
    session = requests.Session()
    domain = LidlConfig.get_cookie_domain()
    for host, path, name, value, secure in _stored_cookies(profile) + _session_cookies(profile):
        if _matches(host, domain):
            session.cookies.set(name, value, domain=host, path=path, secure=secure)
    return session
