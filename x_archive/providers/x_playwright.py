"""Playwright-backed X provider using a saved login state.

Playwright's Python API supports loading authentication via
``browser.new_context(storage_state=...)``:
https://playwright.dev/python/docs/auth

The storage state file can contain sensitive cookies and headers. Keep it
outside version control and pass its path from CLI configuration or the
``X_ARCHIVE_PLAYWRIGHT_STORAGE_STATE`` environment variable.
"""

from __future__ import annotations

import os
import re
from pathlib import Path
from typing import Any, Callable
from urllib.parse import urlparse

from x_archive.models import TweetContentBlock, TweetMedia, TweetRecord
from x_archive.providers.base import XProvider


STORAGE_STATE_ENV = "X_ARCHIVE_PLAYWRIGHT_STORAGE_STATE"
CHROME_EXECUTABLE_ENV = "X_ARCHIVE_CHROME_EXECUTABLE"
DEFAULT_CHROME_EXECUTABLE_PATH = Path(r"C:\Program Files\Google\Chrome\Application\chrome.exe")
DEFAULT_STORAGE_STATE_PATH = Path(".x_archive/auth/default.json")
DEFAULT_NAVIGATION_TIMEOUT_MS = 30_000
TWEET_ARTICLE_SELECTOR = 'article[data-testid="tweet"]'
SHOW_ORIGINAL_LABELS = ("Show original", "显示原文")

_STATUS_ID_RE = re.compile(r"/status(?:es)?/(\d+)")
_USERNAME_RE = re.compile(r"^@?([A-Za-z0-9_]{1,15})$")


class XPlaywrightProviderError(RuntimeError):
    """Base error for Playwright provider failures."""


class XPlaywrightProviderConfigError(XPlaywrightProviderError):
    """Raised when login-state configuration is missing or invalid."""


class XPlaywrightUnavailableError(XPlaywrightProviderError):
    """Raised when Playwright is not installed or browser launch fails."""


def resolve_storage_state_path(
    storage_state_path: str | os.PathLike[str] | None = None,
    *,
    env: dict[str, str] | os._Environ[str] | None = None,
) -> Path | None:
    """Resolve storage state from an explicit path, env var, or default auth file."""

    env_values = os.environ if env is None else env
    candidate = storage_state_path or env_values.get(STORAGE_STATE_ENV)
    if not candidate:
        return DEFAULT_STORAGE_STATE_PATH
    return Path(candidate).expanduser()


def resolve_chrome_executable_path(
    executable_path: str | os.PathLike[str] | None = None,
    *,
    env: dict[str, str] | os._Environ[str] | None = None,
    path_exists: Callable[[Path], bool] = Path.is_file,
) -> Path | None:
    """Resolve an explicit Chrome path or the standard Windows installation."""

    env_values = os.environ if env is None else env
    candidate = executable_path or env_values.get(CHROME_EXECUTABLE_ENV)
    if candidate:
        return Path(candidate).expanduser()
    if path_exists(DEFAULT_CHROME_EXECUTABLE_PATH):
        return DEFAULT_CHROME_EXECUTABLE_PATH
    return None


def parse_tweet_id_from_url(url: str) -> str:
    """Extract the numeric tweet id from an X/Twitter status URL."""

    parsed = urlparse(url)
    match = _STATUS_ID_RE.search(parsed.path)
    if not match:
        raise ValueError(f"Expected an X/Twitter status URL with /status/<id>: {url}")
    return match.group(1)


def author_from_tweet_url(url: str) -> str | None:
    """Extract the username segment from a status URL when present."""

    parsed = urlparse(url)
    segments = [segment for segment in parsed.path.split("/") if segment]
    if len(segments) >= 3 and segments[1] in {"status", "statuses"}:
        candidate = segments[0]
        if candidate.lower() not in {"i", "intent"}:
            return candidate
    return None


def normalize_tweet_url(url: str) -> str:
    """Return an x.com URL while preserving the tweet path and query-free id."""

    tweet_id = parse_tweet_id_from_url(url)
    author = author_from_tweet_url(url)
    if author:
        return f"https://x.com/{author}/status/{tweet_id}"
    return f"https://x.com/i/web/status/{tweet_id}"


def normalize_username(username: str) -> str:
    """Normalize and validate an X username."""

    match = _USERNAME_RE.match(username.strip())
    if not match:
        raise ValueError(f"Invalid X username: {username!r}")
    return match.group(1)


def _media_type_from_url(url: str) -> str:
    lowered = url.lower()
    if "video.twimg.com" in lowered or any(ext in lowered for ext in (".mp4", ".m3u8")):
        return "video"
    if "pbs.twimg.com/media" in lowered or any(
        ext in lowered for ext in (".jpg", ".jpeg", ".png", ".webp", ".gif")
    ):
        return "image"
    return "unknown"


def _looks_like_tweet_media(url: str) -> bool:
    lowered = url.lower()
    return "pbs.twimg.com/media/" in lowered or "video.twimg.com/" in lowered


def _status_href_for_tweet(snapshot: dict[str, Any], fallback_tweet_id: str | None) -> str | None:
    for anchor in snapshot.get("anchors", []):
        href = str(anchor.get("href") or "")
        if not href:
            continue
        if fallback_tweet_id and f"/status/{fallback_tweet_id}" in href:
            return href
        if _STATUS_ID_RE.search(urlparse(href).path):
            return href
    return None


def show_original_if_available(article: Any) -> bool:
    """Switch an auto-translated tweet back to its source language."""

    for label in SHOW_ORIGINAL_LABELS:
        control = article.get_by_text(label, exact=True)
        if control.count():
            target = control.first
            target.click()
            target.wait_for(state="hidden", timeout=5_000)
            return True
    return False


def _expanded_tco_url(anchor: dict[str, Any]) -> str | None:
    href = str(anchor.get("href") or "").strip()
    if urlparse(href).netloc.lower() != "t.co":
        return None

    text_content = str(anchor.get("text_content") or "")
    candidate = re.sub(r"\s+", "", text_content).removesuffix("…")
    if candidate.startswith(("https://", "http://")):
        return candidate
    return href or None


def _expand_links_in_text(text: str, anchors: list[dict[str, Any]]) -> str:
    expanded = text
    for anchor in anchors:
        visible = str(anchor.get("text") or "")
        replacement = _expanded_tco_url(anchor)
        if visible and replacement:
            expanded = expanded.replace(visible, replacement)
    return expanded


def _title_from_text(text: str) -> str | None:
    for line in text.replace("\r\n", "\n").split("\n"):
        candidate = line.strip()
        if candidate:
            return candidate
    return None


def _media_from_snapshot_item(item: dict[str, Any], seen_media: set[str]) -> TweetMedia | None:
    remote_url = str(item.get("src") or "").strip()
    if not remote_url or remote_url in seen_media or not _looks_like_tweet_media(remote_url):
        return None
    seen_media.add(remote_url)
    return TweetMedia(
        url=remote_url,
        media_type=_media_type_from_url(remote_url),
        alt_text=str(item.get("alt") or "") or None,
    )


def tweet_record_from_article_snapshot(
    snapshot: dict[str, Any],
    *,
    page_url: str,
    fallback_tweet_id: str | None = None,
) -> TweetRecord:
    """Convert a browser-extracted article snapshot into a TweetRecord.

    The snapshot shape is intentionally simple so tests can cover selector
    assumptions without launching a real browser.
    """

    anchors = list(snapshot.get("anchors", []))
    status_href = _status_href_for_tweet(snapshot, fallback_tweet_id)
    tweet_id = fallback_tweet_id
    if status_href:
        tweet_id = parse_tweet_id_from_url(status_href)
    if not tweet_id:
        tweet_id = parse_tweet_id_from_url(page_url)

    canonical_url = normalize_tweet_url(status_href or page_url)
    content_blocks: list[TweetContentBlock] = []
    tweet_texts: list[str] = []
    seen_media: set[str] = set()
    media: list[TweetMedia] = []

    for block in snapshot.get("content_blocks", []):
        block_type = str(block.get("type") or "").strip().lower()
        if block_type == "text":
            block_text = _expand_links_in_text(str(block.get("text") or ""), anchors).strip()
            if block_text:
                tweet_texts.append(block_text)
                content_blocks.append(TweetContentBlock(block_type="text", text=block_text))
            continue

        if block_type in {"image", "video", "media"}:
            media_item = _media_from_snapshot_item(block, seen_media)
            if media_item is None:
                continue
            media.append(media_item)
            content_blocks.append(TweetContentBlock(block_type=media_item.media_type, media=media_item))

    if not tweet_texts:
        tweet_texts = [
            _expand_links_in_text(str(value), anchors).strip()
            for value in snapshot.get("tweet_texts", [])
            if str(value).strip()
        ]

    body_text = "\n\n".join(tweet_texts).strip()
    if not body_text:
        body_text = _expand_links_in_text(str(snapshot.get("inner_text") or ""), anchors).strip()

    for item in snapshot.get("media", []):
        media_item = _media_from_snapshot_item(item, seen_media)
        if media_item is not None:
            media.append(media_item)

    return TweetRecord(
        tweet_id=tweet_id,
        url=canonical_url,
        title=_title_from_text(body_text),
        author_username=author_from_tweet_url(status_href or page_url),
        text=body_text,
        published_at=snapshot.get("published_at") or None,
        media=media,
        content_blocks=content_blocks,
        raw={
            "provider": "x_playwright",
            "page_url": page_url,
            "status_href": status_href,
            "snapshot": snapshot,
            "media_contract": "remote_url is retained; downstream downloaders may add local_path.",
            "content_blocks_contract": "text and media blocks preserve source order when available.",
        },
    )


class XPlaywrightProvider(XProvider):
    """Collect X content from a logged-in Playwright browser session."""

    def __init__(
        self,
        *,
        storage_state_path: str | os.PathLike[str] | None = None,
        chrome_executable_path: str | os.PathLike[str] | None = None,
        headless: bool = True,
        timeout_ms: int = DEFAULT_NAVIGATION_TIMEOUT_MS,
    ) -> None:
        self.storage_state_path = resolve_storage_state_path(storage_state_path)
        self.chrome_executable_path = resolve_chrome_executable_path(chrome_executable_path)
        self.headless = headless
        self.timeout_ms = timeout_ms

    def fetch_tweet_by_url(self, url: str) -> TweetRecord:
        tweet_id = parse_tweet_id_from_url(url)
        normalized_url = normalize_tweet_url(url)

        with self._browser_context() as context:
            page = context.new_page()
            page.goto(normalized_url, wait_until="domcontentloaded", timeout=self.timeout_ms)
            page.wait_for_selector(TWEET_ARTICLE_SELECTOR, timeout=self.timeout_ms)
            return self._find_tweet_on_page(page, fallback_tweet_id=tweet_id)

    def fetch_tweets_by_urls(self, urls: list[str]) -> list[TweetRecord]:
        if not urls:
            return []

        records: list[TweetRecord] = []
        with self._browser_context() as context:
            page = context.new_page()
            for url in urls:
                tweet_id = parse_tweet_id_from_url(url)
                page.goto(normalize_tweet_url(url), wait_until="domcontentloaded", timeout=self.timeout_ms)
                page.wait_for_selector(TWEET_ARTICLE_SELECTOR, timeout=self.timeout_ms)
                records.append(self._find_tweet_on_page(page, fallback_tweet_id=tweet_id))
        return records

    def fetch_latest_by_username(self, username: str, limit: int) -> list[TweetRecord]:
        if limit < 1:
            raise ValueError("limit must be >= 1")

        normalized_username = normalize_username(username)
        profile_url = f"https://x.com/{normalized_username}"
        records_by_id: dict[str, TweetRecord] = {}

        with self._browser_context() as context:
            page = context.new_page()
            page.goto(profile_url, wait_until="domcontentloaded", timeout=self.timeout_ms)
            page.wait_for_selector(TWEET_ARTICLE_SELECTOR, timeout=self.timeout_ms)

            for _ in range(8):
                self._collect_visible_tweets(page, profile_url, records_by_id)
                if len(records_by_id) >= limit:
                    break
                page.mouse.wheel(0, 2400)
                page.wait_for_timeout(1000)

        return list(records_by_id.values())[:limit]

    def _ensure_storage_state_path(self) -> Path:
        path = self.storage_state_path
        if path is None:
            raise XPlaywrightProviderConfigError(
                "Missing Playwright login state. Pass storage_state_path from CLI config "
                f"or set {STORAGE_STATE_ENV}. The file may contain private cookies; "
                "keep it out of git."
            )
        if not path.is_file():
            raise XPlaywrightProviderConfigError(
                f"Playwright storage_state file does not exist: {path}. "
                f"Pass a valid path or set {STORAGE_STATE_ENV}."
            )
        return path

    def _browser_context(self):
        storage_state = self._ensure_storage_state_path()
        try:
            from playwright.sync_api import sync_playwright
        except ImportError as exc:
            raise XPlaywrightUnavailableError(
                "Playwright is not installed. Install the Python package and browser "
                "runtime before using XPlaywrightProvider."
            ) from exc

        class BrowserContextManager:
            def __enter__(manager_self):
                manager_self.playwright = sync_playwright().start()
                try:
                    launch_options: dict[str, Any] = {"headless": self.headless}
                    if self.chrome_executable_path is not None:
                        launch_options["executable_path"] = str(self.chrome_executable_path)
                    manager_self.browser = manager_self.playwright.chromium.launch(**launch_options)
                    manager_self.context = manager_self.browser.new_context(
                        storage_state=str(storage_state),
                        viewport={"width": 1280, "height": 1200},
                    )
                    return manager_self.context
                except Exception:
                    manager_self.playwright.stop()
                    raise

            def __exit__(manager_self, exc_type, exc, tb):
                try:
                    manager_self.context.close()
                finally:
                    manager_self.browser.close()
                    manager_self.playwright.stop()

        return BrowserContextManager()

    def _find_tweet_on_page(self, page: Any, *, fallback_tweet_id: str) -> TweetRecord:
        articles = page.locator(TWEET_ARTICLE_SELECTOR)
        count = articles.count()
        first_record: TweetRecord | None = None
        for index in range(count):
            snapshot = self._article_snapshot(articles.nth(index))
            record = tweet_record_from_article_snapshot(
                snapshot,
                page_url=page.url,
                fallback_tweet_id=fallback_tweet_id,
            )
            if first_record is None:
                first_record = record
            if record.tweet_id == fallback_tweet_id:
                return record

        if first_record:
            return first_record
        raise XPlaywrightProviderError(f"No tweet article found on page: {page.url}")

    def _collect_visible_tweets(
        self,
        page: Any,
        profile_url: str,
        records_by_id: dict[str, TweetRecord],
    ) -> None:
        articles = page.locator(TWEET_ARTICLE_SELECTOR)
        for index in range(articles.count()):
            snapshot = self._article_snapshot(articles.nth(index))
            try:
                record = tweet_record_from_article_snapshot(snapshot, page_url=profile_url)
            except ValueError:
                continue
            records_by_id.setdefault(record.tweet_id, record)

    def _article_snapshot(self, article: Any) -> dict[str, Any]:
        show_original_if_available(article)
        return article.evaluate(
            """(node) => {
                const skipText = new Set([
                    'Article', 'Conversation', 'See new posts', 'Want to publish your own Article?',
                    'Upgrade to Premium', 'Views', 'View keyboard shortcuts'
                ]);
                const isMetric = (text) => /^(\\d+[\\d,.]*K?|\\d+[\\d,.]*M?)$/.test(text.trim());
                const visibleRect = (element) => {
                    const rect = element.getBoundingClientRect();
                    return rect.width > 0 && rect.height > 0 ? rect : null;
                };
                const hasBetterTextParent = (element, text) => {
                    let parent = element.parentElement;
                    while (parent && parent !== node) {
                        const parentText = (parent.innerText || '').trim();
                        if (parentText && !parentText.includes('\\n')) {
                            if (parentText === text) return true;
                            if (parentText.length < 240 && parentText.includes(text)) return true;
                        }
                        parent = parent.parentElement;
                    }
                    return false;
                };
                const fallbackTextBlocks = Array.from(node.querySelectorAll('[data-testid="twitter-article-title"], h1, h2, div, span'))
                    .map((element) => {
                        const rect = visibleRect(element);
                        const text = (element.innerText || '').trim();
                        return { element, rect, text };
                    })
                    .filter((item) => {
                        if (!item.rect || !item.text || item.text.includes('\\n')) return false;
                        if (skipText.has(item.text) || item.text.startsWith('@') || isMetric(item.text)) return false;
                        if (hasBetterTextParent(item.element, item.text)) return false;
                        if (item.element.closest('[data-testid="User-Name"]')) return false;
                        if (item.element.closest('[data-testid="retweet"], [data-testid="like"], [data-testid="reply"]')) return false;
                        return true;
                    })
                    .map((item) => ({
                        type: 'text',
                        text: item.text,
                        top: item.rect.top,
                        height: item.rect.height,
                        testid: item.element.getAttribute('data-testid') || ''
                    }));
                const tweetTextBlocks = Array.from(node.querySelectorAll('[data-testid="tweetText"]'))
                    .map((element) => {
                        const rect = visibleRect(element);
                        const text = (element.innerText || '').trim();
                        if (!rect || !text) return null;
                        return {
                            type: 'text',
                            text,
                            top: rect.top,
                            height: rect.height,
                            testid: 'tweetText'
                        };
                    })
                    .filter(Boolean);
                const textBlocks = tweetTextBlocks.length ? tweetTextBlocks : fallbackTextBlocks;
                const mediaBlocks = Array.from(node.querySelectorAll('img[src*="pbs.twimg.com/media"], video, video source'))
                    .map((element) => {
                        const rect = visibleRect(element);
                        const src = element.currentSrc || element.src || '';
                        const source = src || (element.querySelector ? (element.querySelector('source')?.src || '') : '');
                        const type = element.tagName && element.tagName.toLowerCase() === 'img' ? 'image' : 'video';
                        return {
                            type,
                            src: source,
                            alt: element.alt || element.getAttribute('aria-label') || 'Image',
                            top: rect ? rect.top : Number.MAX_SAFE_INTEGER,
                            height: rect ? rect.height : 0
                        };
                    })
                    .filter((block) => block.src);
                const seenText = new Set();
                const contentBlocks = textBlocks.concat(mediaBlocks)
                    .sort((a, b) => (a.top - b.top) || (b.height - a.height))
                    .filter((block) => {
                        if (block.type !== 'text') return true;
                        const key = block.text;
                        if (seenText.has(key)) return false;
                        seenText.add(key);
                        return true;
                    })
                    .map(({top, height, testid, ...block}) => block);
                const anchorData = Array.from(node.querySelectorAll('a')).map((anchor) => ({
                    href: anchor.href || '',
                    text: anchor.innerText || '',
                    text_content: anchor.textContent || '',
                    ariaLabel: anchor.getAttribute('aria-label') || ''
                }));
                const tweetTexts = contentBlocks
                    .filter((block) => block.type === 'text')
                    .map((block) => block.text || '');
                const time = node.querySelector('time');
                const imageMedia = Array.from(node.querySelectorAll('img')).map((img) => ({
                    src: img.currentSrc || img.src || '',
                    alt: img.alt || ''
                }));
                const videoMedia = Array.from(node.querySelectorAll('video source, video')).map((video) => ({
                    src: video.currentSrc || video.src || '',
                    alt: video.getAttribute('aria-label') || ''
                }));
                return {
                    inner_text: node.innerText || '',
                    anchors: anchorData,
                    tweet_texts: tweetTexts,
                    content_blocks: contentBlocks,
                    published_at: time ? time.getAttribute('datetime') : null,
                    media: imageMedia.concat(videoMedia)
                };
            }"""
        )
