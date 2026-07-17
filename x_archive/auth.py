from __future__ import annotations

import json
import sys
from collections.abc import Callable
from pathlib import Path
from typing import Any

from x_archive.providers.x_playwright import (
    DEFAULT_CHROME_EXECUTABLE_PATH,
    DEFAULT_STORAGE_STATE_PATH,
    resolve_chrome_executable_path,
)


DEFAULT_AUTH_PROFILE_PATH = Path(".x_archive/chrome-profile")
LOGIN_URL = "https://x.com/login"


class AuthLoginError(RuntimeError):
    """Raised when the interactive login workflow cannot start."""


def playwright_install_guidance() -> str:
    return (
        "当前 Python 环境未安装 Playwright。请先运行：\n"
        f'  "{sys.executable}" -m pip install playwright\n'
        "本命令使用系统 Chrome，不需要运行 playwright install chromium。"
    )


def _load_sync_playwright() -> Callable[[], Any]:
    from playwright.sync_api import sync_playwright

    return sync_playwright


def _auth_counts(path: Path) -> tuple[int, int]:
    state = json.loads(path.read_text(encoding="utf-8"))
    cookies = state.get("cookies", [])
    x_cookies = [
        cookie
        for cookie in cookies
        if cookie.get("domain", "").lstrip(".") in {"x.com", "twitter.com"}
    ]
    return len(cookies), len(x_cookies)


def run_auth_login(
    *,
    auth_path: str | Path = DEFAULT_STORAGE_STATE_PATH,
    profile_path: str | Path = DEFAULT_AUTH_PROFILE_PATH,
    chrome_path: str | Path | None = None,
    input_fn: Callable[[str], str | None] = input,
    output_fn: Callable[[str], None] = print,
    sync_playwright_fn: Callable[[], Any] | None = None,
) -> int:
    auth_path = Path(auth_path).expanduser()
    profile_path = Path(profile_path).expanduser()
    resolved_chrome = resolve_chrome_executable_path(chrome_path)

    if resolved_chrome is None or not resolved_chrome.is_file():
        expected = Path(chrome_path).expanduser() if chrome_path else DEFAULT_CHROME_EXECUTABLE_PATH
        raise AuthLoginError(
            f"未找到 Chrome：{expected}\n"
            "请安装 Google Chrome，或使用 --chrome 指定 chrome.exe。"
        )

    if sync_playwright_fn is None:
        try:
            sync_playwright_fn = _load_sync_playwright()
        except ImportError as exc:
            raise AuthLoginError(playwright_install_guidance()) from exc

    auth_path.parent.mkdir(parents=True, exist_ok=True)
    profile_path.mkdir(parents=True, exist_ok=True)

    output_fn(f"正在启动系统 Chrome：{resolved_chrome}")
    output_fn("请在打开的窗口中登录 X。登录完成后回到这里按一次 Enter。")

    try:
        with sync_playwright_fn() as playwright:
            context = playwright.chromium.launch_persistent_context(
                user_data_dir=str(profile_path),
                executable_path=str(resolved_chrome),
                headless=False,
            )
            try:
                page = context.pages[0] if getattr(context, "pages", []) else context.new_page()
                page.goto(LOGIN_URL, wait_until="domcontentloaded")
                input_fn("登录完成后按 Enter 保存 Cookie...")
                context.storage_state(path=str(auth_path))
            finally:
                context.close()
    except AuthLoginError:
        raise
    except Exception as exc:
        raise AuthLoginError(f"Chrome 登录流程失败：{exc}") from exc

    cookie_count, x_cookie_count = _auth_counts(auth_path)
    output_fn(f"登录态已保存：{auth_path}")
    output_fn(f"共保存 {cookie_count} 个 Cookie，其中 X/Twitter {x_cookie_count} 个。")
    if x_cookie_count == 0:
        output_fn("警告：未发现 X/Twitter Cookie；请确认已成功登录后重新运行命令。")
        return 1
    return 0
