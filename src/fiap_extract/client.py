"""HTTP client over an authenticated FIAP (Moodle) session."""

from __future__ import annotations

import json
import time
from pathlib import Path

import httpx

from .parse import looks_like_login, parse_sesskey
from .text import decode_bytes

BASE = "https://on.fiap.com.br"
USER_AGENT = "fiap-extract/0.1 (personal study tool)"


class SessionExpired(RuntimeError):
    pass


def load_cookies(state_file: Path) -> httpx.Cookies:
    """Load cookies from a Playwright storage_state file or a plain cookie list."""
    data = json.loads(state_file.read_text(encoding="utf-8"))
    items = data.get("cookies", []) if isinstance(data, dict) else data
    jar = httpx.Cookies()
    for c in items:
        domain = c.get("domain", "")
        if "fiap.com.br" not in domain:
            continue
        jar.set(c["name"], c["value"], domain=domain.lstrip("."), path=c.get("path", "/"))
    if not any(name == "MoodleSession" for name in jar.keys()):
        raise SessionExpired(f"No MoodleSession cookie in {state_file}. Run `fiap-extract login`.")
    return jar


class FiapClient:
    def __init__(self, cookies: httpx.Cookies, delay: float = 0.5):
        self.http = httpx.Client(
            base_url=BASE,
            cookies=cookies,
            headers={"User-Agent": USER_AGENT},
            follow_redirects=True,
            timeout=60,
        )
        self.delay = delay
        self._sesskey: str | None = None

    def close(self) -> None:
        self.http.close()

    def _wait(self) -> None:
        if self.delay:
            time.sleep(self.delay)

    def get_html(self, path: str) -> str:
        self._wait()
        r = self.http.get(path)
        r.raise_for_status()
        text = decode_bytes(r.content)
        if looks_like_login(str(r.url), text):
            raise SessionExpired("Session expired or invalid. Run `fiap-extract login` again.")
        if self._sesskey is None:
            self._sesskey = parse_sesskey(text)
        return text

    def get_bytes(self, url: str, referer: str | None = None) -> bytes:
        """Download a file. pluginfile.php answers 404 without a same-site Referer."""
        self._wait()
        r = self.http.get(url, headers={"Referer": referer or f"{BASE}/my/"})
        r.raise_for_status()
        if r.headers.get("content-type", "").startswith("text/html"):
            text = decode_bytes(r.content)
            if looks_like_login(str(r.url), text):
                raise SessionExpired("Session expired while downloading a file.")
        return r.content

    @property
    def sesskey(self) -> str:
        if self._sesskey is None:
            self.get_html("/my/")
        if self._sesskey is None:
            raise SessionExpired("Could not find sesskey; is the session valid?")
        return self._sesskey

    def ajax(self, method: str, args: dict) -> dict:
        """Call a Moodle AJAX web service function (same as the site's own JS)."""
        self._wait()
        r = self.http.post(
            "/lib/ajax/service.php",
            params={"sesskey": self.sesskey, "info": method},
            json=[{"index": 0, "methodname": method, "args": args}],
        )
        r.raise_for_status()
        payload = json.loads(decode_bytes(r.content))
        if isinstance(payload, dict) and payload.get("error"):
            raise RuntimeError(f"{method}: {payload}")
        first = payload[0]
        if first.get("error"):
            exc = first.get("exception", {})
            if exc.get("errorcode") in {"servicerequireslogin", "invalidsesskey"}:
                raise SessionExpired(f"{method}: {exc.get('message')}")
            raise RuntimeError(f"{method}: {exc.get('message', first)}")
        return first["data"]
