"""Interactive login (Playwright) and cookie import."""

from __future__ import annotations

import json
import time
from pathlib import Path

from .client import BASE

LOGIN_TIMEOUT_S = 300


def login(state_file: Path) -> None:
    """Open a real browser window; the student logs in; cookies are saved locally.

    Uses an installed Chrome/Edge when available so no browser download is needed.
    Credentials are typed by the student into the official page and never touched here.
    """
    from playwright.sync_api import sync_playwright

    with sync_playwright() as p:
        browser = None
        for channel in ("chrome", "msedge", None):
            try:
                browser = p.chromium.launch(channel=channel, headless=False) if channel else p.chromium.launch(headless=False)
                break
            except Exception:
                continue
        if browser is None:
            raise SystemExit(
                "No browser found. Install Chrome/Edge or run: uv run playwright install chromium"
            )
        context = browser.new_context()
        page = context.new_page()
        page.goto(f"{BASE}/")
        print("Faça login na janela do navegador que abriu (até 5 minutos)...")
        deadline = time.time() + LOGIN_TIMEOUT_S
        while time.time() < deadline:
            try:
                if page.locator('a[href*="logout.php"]').count() > 0:
                    break
            except Exception:
                pass  # page navigating
            time.sleep(1)
        else:
            browser.close()
            raise SystemExit("Login não detectado a tempo.")
        state_file.parent.mkdir(parents=True, exist_ok=True)
        context.storage_state(path=str(state_file))
        browser.close()
    print(f"Sessão salva em {state_file}")


def import_cookies(source: Path, state_file: Path) -> None:
    """Import cookies exported from a browser (cookie list, Playwright state, or `orca cookie get --json`)."""
    data = json.loads(source.read_text(encoding="utf-8"))
    if isinstance(data, dict) and "result" in data:  # orca CLI envelope
        data = data["result"]
    if isinstance(data, dict):
        data = data.get("cookies", data)
    if not isinstance(data, list):
        raise SystemExit("Formato de cookies não reconhecido.")
    cookies = [
        {"name": c["name"], "value": c["value"], "domain": c.get("domain", "on.fiap.com.br"), "path": c.get("path", "/")}
        for c in data
        if "fiap.com.br" in c.get("domain", "on.fiap.com.br")
    ]
    state_file.parent.mkdir(parents=True, exist_ok=True)
    state_file.write_text(json.dumps({"cookies": cookies, "origins": []}, indent=1), encoding="utf-8")
    print(f"{len(cookies)} cookies importados para {state_file}")
