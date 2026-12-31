"""Password login for the whole web app, used by nginx through auth_request.

On the first visit the user chooses the password. Only its scrypt hash is
stored. To reset it, delete password.json in the state directory.
"""

import base64
import hashlib
import hmac
import html
import json
import os
import secrets
import threading
import time
from http.cookies import CookieError, SimpleCookie
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any, Dict, Optional
from urllib.parse import parse_qs

from . import paths

COOKIE = "shopping_session"
SESSION_SECONDS = 90 * 24 * 3600
MIN_LENGTH = 10
_setup_lock = threading.Lock()
_hash_lock = threading.Lock()  # one scrypt at a time, it needs 16 MB

PAGE = """<!DOCTYPE html><html lang="de"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1"><title>Kassenbons</title><style>
:root{{color-scheme:light dark}}body{{font:17px/1.5 system-ui,sans-serif;display:grid;place-items:center;min-height:90vh;margin:0 20px}}
form{{width:100%;max-width:340px}}h1{{font-size:26px;margin:0 0 6px}}label{{display:block;margin:18px 0 6px}}
input,button{{font:inherit;width:100%;box-sizing:border-box;padding:11px 12px;border-radius:8px;border:1px solid #8a9590}}
button{{margin-top:20px;background:#445E55;color:#fff;border:0;cursor:pointer}}.error{{color:#c0392b}}
@media(prefers-color-scheme:dark){{.error{{color:#ff9a8d}}}}</style></head><body><form method="post" action="/login">
<h1>{title}</h1><p>{text}</p>{error}{fields}<button>{button}</button></form></body></html>"""


def _hash(password: str, salt: bytes) -> bytes:
    with _hash_lock:
        return hashlib.scrypt(password.encode(), salt=salt, n=2**14, r=8, p=1)


def _load() -> Optional[Dict[str, Any]]:
    try:
        return json.loads(paths.PASSWORD_FILE.read_text())
    except FileNotFoundError:
        return None


def set_password(password: str) -> bool:
    """Store the first password. Returns False if there already is one."""
    with _setup_lock:
        if _load() is not None:
            return False
        salt = secrets.token_bytes(16)
        data = {
            "salt": salt.hex(), "hash": _hash(password, salt).hex(),
            "secret": secrets.token_hex(32),
        }
        paths.STATE_DIR.mkdir(parents=True, exist_ok=True)
        temp = paths.PASSWORD_FILE.with_suffix(".tmp")
        with open(os.open(temp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600), "w") as file:
            json.dump(data, file)
        os.replace(temp, paths.PASSWORD_FILE)
        return True


def check_password(password: str) -> bool:
    data = _load()
    return data is not None and hmac.compare_digest(
        _hash(password, bytes.fromhex(data["salt"])), bytes.fromhex(data["hash"])
    )


def _sign(expires: str, secret: str) -> str:
    digest = hmac.new(bytes.fromhex(secret), expires.encode(), hashlib.sha256).digest()
    return base64.urlsafe_b64encode(digest).decode().rstrip("=")


def new_token() -> str:
    expires = str(int(time.time()) + SESSION_SECONDS)
    return f"{expires}.{_sign(expires, _load()['secret'])}"


def valid_token(token: str) -> bool:
    data = _load()
    expires, _, signature = token.partition(".")
    if data is None or not (expires.isascii() and expires.isdigit()):
        return False
    if not hmac.compare_digest(signature.encode(), _sign(expires, data["secret"]).encode()):
        return False
    return int(expires) > time.time()


class Handler(BaseHTTPRequestHandler):
    timeout = 20

    def log_message(self, *args: Any) -> None:
        pass  # nginx keeps the access log

    def _reply(self, code: int, body: str = "", headers: Optional[Dict[str, str]] = None) -> None:
        data = body.encode()
        self.send_response(code)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-store")
        for name, value in (headers or {}).items():
            self.send_header(name, value)
        self.end_headers()
        self.wfile.write(data)

    def _cookie(self, value: str, max_age: int) -> str:
        secure = "; Secure" if self.headers.get("X-Forwarded-Proto") == "https" else ""
        return f"{COOKIE}={value}; Path=/; Max-Age={max_age}; HttpOnly; SameSite=Lax{secure}"

    def _logged_in(self) -> bool:
        try:
            cookie = SimpleCookie(self.headers.get("Cookie", "")).get(COOKIE)
        except CookieError:
            return False
        return cookie is not None and valid_token(cookie.value)

    def _form(self, error: str = "", code: int = 200) -> None:
        setup = _load() is None
        password = '<label for="p">Passwort</label><input id="p" name="password" type="password" required autofocus autocomplete="{}">'
        fields = password.format("new-password" if setup else "current-password")
        if setup:
            fields += '<label for="r">Passwort wiederholen</label><input id="r" name="repeat" type="password" required autocomplete="new-password">'
        self._reply(code, PAGE.format(
            title="Passwort festlegen" if setup else "Kassenbons",
            text=f"Damit schützt du die App und deine Lidl-Anmeldung. Mindestens {MIN_LENGTH} Zeichen." if setup else "Bitte melde dich an.",
            error=f'<p class="error" role="alert">{html.escape(error)}</p>' if error else "",
            fields=fields, button="Speichern" if setup else "Anmelden",
        ))

    def do_GET(self) -> None:
        if self.path == "/check":
            self._reply(200 if self._logged_in() else 401)
        elif self.path == "/logout":
            self._reply(303, headers={"Location": "/login", "Set-Cookie": self._cookie("", 0)})
        elif self.path == "/login":
            if self._logged_in():
                self._reply(303, headers={"Location": "/"})
            else:
                self._form()
        else:
            self._reply(404)

    def do_POST(self) -> None:
        length = self.headers.get("Content-Length", "")
        if self.path != "/login" or not length.isdigit() or int(length) > 4096:
            self._reply(400)
            return
        form = parse_qs(self.rfile.read(int(length)).decode("utf-8", "replace"))
        password = form.get("password", [""])[0]
        if _load() is None:
            if len(password) < MIN_LENGTH:
                return self._form(f"Das Passwort braucht mindestens {MIN_LENGTH} Zeichen.", 400)
            if password != form.get("repeat", [""])[0]:
                return self._form("Die Passwörter stimmen nicht überein.", 400)
            if not set_password(password):
                return self._form("Es wurde bereits ein Passwort festgelegt.", 409)
        elif not check_password(password):
            return self._form("Das Passwort stimmt nicht.", 403)
        self._reply(303, headers={"Location": "/", "Set-Cookie": self._cookie(new_token(), SESSION_SECONDS)})


if __name__ == "__main__":
    port = int(os.environ.get("LOGIN_PORT", "8502"))
    ThreadingHTTPServer(("127.0.0.1", port), Handler).serve_forever()
