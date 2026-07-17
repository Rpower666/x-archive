from __future__ import annotations

import argparse
import re
import sys
from collections.abc import Iterable, MutableMapping, Sequence
from pathlib import Path
from urllib.parse import urlparse

from x_archive.auth import AuthLoginError, run_auth_login
from x_archive.media import download_media_for_records
from x_archive.models import (
    ArchiveItemResult,
    ArchiveResult,
    ParsedTweetUrl,
    TweetRecord,
)
from x_archive.providers.base import XProvider
from x_archive.providers.fake import FakeXProvider
from x_archive.providers.x_playwright import XPlaywrightProvider
from x_archive.site import write_archive_site, write_latest_reports


SUPPORTED_HOSTS = {
    "x.com",
    "www.x.com",
    "twitter.com",
    "www.twitter.com",
    "mobile.twitter.com",
}


def parse_tweet_url(url: str) -> ParsedTweetUrl:
    parsed = urlparse(url.strip())
    host = parsed.netloc.lower()
    if host not in SUPPORTED_HOSTS:
        raise ValueError(f"unsupported X/Twitter host: {parsed.netloc or '<empty>'}")

    parts = [part for part in parsed.path.split("/") if part]
    if len(parts) < 3 or parts[1] not in {"status", "statuses"}:
        raise ValueError(f"not a tweet status URL: {url}")

    username = parts[0]
    tweet_id = parts[2]
    if not username:
        raise ValueError(f"missing username in tweet URL: {url}")
    if not re.fullmatch(r"\d+", tweet_id):
        raise ValueError(f"invalid tweet id in URL: {url}")

    return ParsedTweetUrl(
        tweet_id=tweet_id,
        username=username,
        canonical_url=f"https://x.com/{username}/status/{tweet_id}",
    )


def read_url_file(path: str | Path) -> list[str]:
    lines = Path(path).read_text(encoding="utf-8").splitlines()
    return [
        line.strip()
        for line in lines
        if line.strip() and not line.strip().startswith("#")
    ]


def archive_urls(
    urls: Iterable[str],
    *,
    provider: XProvider,
    existing_records: MutableMapping[str, TweetRecord] | None = None,
) -> ArchiveResult:
    records_by_id = existing_records if existing_records is not None else {}
    items: list[ArchiveItemResult] = []

    for url in urls:
        try:
            record = provider.fetch_tweet_by_url(url)
        except Exception as exc:
            items.append(
                ArchiveItemResult(
                    input_value=url,
                    status="failed",
                    error=str(exc),
                )
            )
            continue

        overwritten = record.tweet_id in records_by_id
        records_by_id[record.tweet_id] = record
        items.append(
            ArchiveItemResult(
                input_value=url,
                status="archived",
                tweet_id=record.tweet_id,
                overwritten=overwritten,
            )
        )

    return ArchiveResult(items=items, records_by_id=records_by_id)


def archive_user(
    username: str,
    *,
    limit: int,
    provider: XProvider,
    existing_records: MutableMapping[str, TweetRecord] | None = None,
) -> ArchiveResult:
    records_by_id = existing_records if existing_records is not None else {}

    try:
        records = provider.fetch_latest_by_username(username, limit)
    except Exception as exc:
        return ArchiveResult(
            items=[
                ArchiveItemResult(
                    input_value=f"@{username}",
                    status="failed",
                    error=str(exc),
                )
            ],
            records_by_id=records_by_id,
        )

    items: list[ArchiveItemResult] = []
    for record in records:
        overwritten = record.tweet_id in records_by_id
        records_by_id[record.tweet_id] = record
        items.append(
            ArchiveItemResult(
                input_value=record.url,
                status="archived",
                tweet_id=record.tweet_id,
                overwritten=overwritten,
            )
        )
    return ArchiveResult(items=items, records_by_id=records_by_id)


def _add_archive_options(parser: argparse.ArgumentParser) -> None:
    parser.add_argument(
        "--provider",
        choices=("x_playwright", "fake"),
        default="x_playwright",
        help="Collection provider to use.",
    )
    parser.add_argument(
        "--auth-state",
        help="Path to Playwright storage_state JSON for x_playwright.",
    )
    parser.add_argument(
        "--docs-dir",
        default="docs",
        help="Directory where MkDocs source files are written.",
    )
    parser.add_argument(
        "--reports-dir",
        default="reports",
        help="Directory where latest run reports are written.",
    )
    parser.add_argument(
        "--no-download-media",
        action="store_true",
        help="Skip media download and leave remote URLs in Markdown.",
    )


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="x_archive",
        description="Archive X posts into normalized records for MkDocs output.",
    )
    subparsers = parser.add_subparsers(dest="command")

    auth = subparsers.add_parser("auth", help="Manage the X login state.")
    auth_subparsers = auth.add_subparsers(dest="auth_command", required=True)
    auth_login = auth_subparsers.add_parser("login", help="Open Chrome and save X cookies.")
    auth_login.add_argument("--auth-state", default=".x_archive/auth/default.json")
    auth_login.add_argument("--profile-dir", default=".x_archive/chrome-profile")
    auth_login.add_argument("--chrome", help="Path to chrome.exe.")

    archive_url = subparsers.add_parser("archive-url", help="Archive one tweet URL.")
    archive_url.add_argument("url")
    _add_archive_options(archive_url)

    archive_urls_parser = subparsers.add_parser(
        "archive-urls",
        help="Archive tweet URLs listed in a UTF-8 text file.",
    )
    archive_urls_parser.add_argument("path")
    _add_archive_options(archive_urls_parser)

    archive_user_parser = subparsers.add_parser(
        "archive-user",
        help="Archive the latest records for a username.",
    )
    archive_user_parser.add_argument("username")
    archive_user_parser.add_argument("--limit", type=int, default=20)
    _add_archive_options(archive_user_parser)

    archive = subparsers.add_parser("archive", help="Unified archive command.")
    source = archive.add_mutually_exclusive_group(required=True)
    source.add_argument("--url")
    source.add_argument("--urls")
    source.add_argument("--username")
    archive.add_argument("--limit", type=int, default=20)
    _add_archive_options(archive)

    return parser


def format_report(result: ArchiveResult) -> str:
    lines = [
        "Archive report",
        f"  archived: {result.success_count}",
        f"  failed: {result.failure_count}",
        f"  overwritten: {result.overwritten_count}",
    ]
    for item in result.items:
        if item.status == "archived":
            suffix = " overwritten" if item.overwritten else ""
            lines.append(f"  OK {item.tweet_id}: {item.input_value}{suffix}")
        else:
            lines.append(f"  FAIL {item.input_value}: {item.error}")
    return "\n".join(lines)


def _build_provider(provider_name: str, auth_state: str | None) -> XProvider:
    if provider_name == "fake":
        return FakeXProvider()
    if provider_name == "x_playwright":
        return XPlaywrightProvider(storage_state_path=auth_state)
    raise ValueError(f"unsupported provider: {provider_name}")


def _run_from_args(args: argparse.Namespace, provider: XProvider) -> ArchiveResult:
    if args.command == "archive-url":
        return archive_urls([args.url], provider=provider)
    if args.command == "archive-urls":
        return archive_urls(read_url_file(args.path), provider=provider)
    if args.command == "archive-user":
        return archive_user(args.username, limit=args.limit, provider=provider)
    if args.command == "archive":
        if args.url:
            return archive_urls([args.url], provider=provider)
        if args.urls:
            return archive_urls(read_url_file(args.urls), provider=provider)
        return archive_user(args.username, limit=args.limit, provider=provider)

    raise ValueError(f"unsupported command: {args.command}")


def _successful_records(result: ArchiveResult) -> list[TweetRecord]:
    records: list[TweetRecord] = []
    for item in result.items:
        if item.status == "archived" and item.tweet_id in result.records_by_id:
            records.append(result.records_by_id[item.tweet_id])
    return records


def run_archive_command(args: argparse.Namespace) -> int:
    provider = _build_provider(args.provider, args.auth_state)
    archive_result = _run_from_args(args, provider)
    records = _successful_records(archive_result)
    docs_dir = Path(args.docs_dir)
    reports_dir = Path(args.reports_dir)

    if not args.no_download_media:
        download_media_for_records(records, docs_dir=docs_dir)

    site_report = write_archive_site(records, docs_dir=docs_dir)
    write_latest_reports(archive_result, site_report, reports_dir=reports_dir)

    print(format_report(archive_result))
    print(site_report.as_text())
    return 1 if archive_result.failure_count or site_report.failed_count else 0


def main(argv: Sequence[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    if args.command is None:
        parser.print_help()
        return 0

    if args.command == "auth" and args.auth_command == "login":
        try:
            return run_auth_login(
                auth_path=args.auth_state,
                profile_path=args.profile_dir,
                chrome_path=args.chrome,
            )
        except AuthLoginError as exc:
            print(f"登录失败：{exc}", file=sys.stderr)
            return 1

    return run_archive_command(args)
