import json
from dataclasses import dataclass, field
from pathlib import Path

from .markdown import render_tweet_markdown
from .models import ArchiveResult, TweetRecord


@dataclass(slots=True)
class ArchiveReport:
    processed_count: int = 0
    written_count: int = 0
    overwritten_count: int = 0
    failed_count: int = 0
    written_files: list[Path] = field(default_factory=list)
    errors: list[str] = field(default_factory=list)

    def as_text(self) -> str:
        lines = [
            "Archive result report",
            f"{self.processed_count} processed",
            f"{self.written_count} written",
            f"{self.overwritten_count} overwritten",
            f"{self.failed_count} failed",
        ]
        if self.written_files:
            lines.append("Written files:")
            lines.extend(f"- {path.as_posix()}" for path in self.written_files)
        if self.errors:
            lines.append("Errors:")
            lines.extend(f"- {error}" for error in self.errors)
        return "\n".join(lines)


def write_archive_site(records: list[TweetRecord], *, docs_dir: Path | str = Path("docs")) -> ArchiveReport:
    docs_dir = Path(docs_dir)
    tweets_dir = docs_dir / "tweets"
    docs_dir.mkdir(parents=True, exist_ok=True)
    tweets_dir.mkdir(parents=True, exist_ok=True)

    report = ArchiveReport(processed_count=len(records))
    by_tweet_id: dict[str, TweetRecord] = {}
    for record in records:
        by_tweet_id[record.tweet_id] = record

    for record in by_tweet_id.values():
        try:
            page_path = tweet_page_path(record, docs_dir=docs_dir)
            stale_pages = _stale_tweet_pages(record, page_path=page_path, docs_dir=docs_dir)
            existed = page_path.exists() or bool(stale_pages)
            page_path.parent.mkdir(parents=True, exist_ok=True)
            for stale_page in stale_pages:
                stale_page.unlink()
            page_path.write_text(
                render_tweet_markdown(record, page_path=page_path, docs_dir=docs_dir),
                encoding="utf-8",
            )
            report.written_count += 1
            if existed:
                report.overwritten_count += 1
            report.written_files.append(page_path)
        except Exception as exc:  # pragma: no cover - defensive report path
            report.failed_count += 1
            report.errors.append(f"{record.tweet_id}: {exc}")

    _write_home_index(docs_dir)
    _write_tweets_index(docs_dir)
    _write_robots(docs_dir)
    return report


def write_latest_reports(
    archive_result: ArchiveResult,
    site_report: ArchiveReport,
    *,
    reports_dir: Path | str = Path("reports"),
) -> tuple[Path, Path]:
    reports_dir = Path(reports_dir)
    reports_dir.mkdir(parents=True, exist_ok=True)

    json_path = reports_dir / "latest.json"
    markdown_path = reports_dir / "latest.md"
    payload = _report_payload(archive_result, site_report)

    json_path.write_text(
        json.dumps(payload, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    markdown_path.write_text(_report_markdown(payload), encoding="utf-8")
    return json_path, markdown_path


def tweet_page_path(record: TweetRecord, *, docs_dir: Path | str = Path("docs")) -> Path:
    docs_dir = Path(docs_dir)
    published = record.published_at or "unknown-date"
    year = published[:4] if len(published) >= 4 else "unknown"
    month = published[5:7] if len(published) >= 7 else "unknown"
    stem = _safe_filename_part(record.title or record.tweet_id)
    return docs_dir / "tweets" / year / month / f"{stem}.md"


def _stale_tweet_pages(record: TweetRecord, *, page_path: Path, docs_dir: Path) -> list[Path]:
    tweets_dir = docs_dir / "tweets"
    if not tweets_dir.exists():
        return []

    stale: list[Path] = []
    needle = f'tweet_id: "{record.tweet_id}"'
    for candidate in tweets_dir.glob("*/*/*.md"):
        if candidate == page_path:
            continue
        try:
            if needle in candidate.read_text(encoding="utf-8"):
                stale.append(candidate)
        except OSError:
            continue
    return stale


def _safe_filename_part(value: str) -> str:
    invalid = set('<>:"/\\|?*')
    safe = "".join("_" if char in invalid or ord(char) < 32 else char for char in value)
    safe = " ".join(safe.split()).strip(" .")
    return safe or "unknown"


def _write_home_index(docs_dir: Path) -> None:
    (docs_dir / "index.md").write_text(
        "\n".join(
            [
                "# X Archive",
                "",
                "Personal archive of selected X posts.",
                "",
                "- [Tweets](tweets/index.md)",
                "",
            ]
        ),
        encoding="utf-8",
    )


def _write_tweets_index(docs_dir: Path) -> None:
    tweet_pages = sorted(
        (docs_dir / "tweets").glob("*/*/*.md"),
        key=lambda path: path.as_posix(),
        reverse=True,
    )
    lines = ["# Tweets", ""]
    seen_targets: set[str] = set()
    for page in tweet_pages:
        target = page.relative_to(docs_dir / "tweets").as_posix()
        if target in seen_targets:
            continue
        seen_targets.add(target)
        title = _read_title(page)
        lines.append(f"- [{title}]({_markdown_link_target(target)})")
    lines.append("")
    (docs_dir / "tweets" / "index.md").write_text("\n".join(lines), encoding="utf-8")


def _markdown_link_target(target: str) -> str:
    if any(char.isspace() or char in "()" for char in target):
        return f"<{target}>"
    return target


def _write_robots(docs_dir: Path) -> None:
    (docs_dir / "robots.txt").write_text("User-agent: *\nDisallow: /\n", encoding="utf-8")


def _read_title(page: Path) -> str:
    for line in page.read_text(encoding="utf-8").splitlines():
        if line.startswith("# "):
            return line[2:]
    return page.stem


def _report_payload(archive_result: ArchiveResult, site_report: ArchiveReport) -> dict[str, object]:
    items = [
        {
            "input": item.input_value,
            "status": item.status,
            "tweet_id": item.tweet_id,
            "overwritten": item.overwritten,
            "error": item.error,
        }
        for item in archive_result.items
    ]
    return {
        "archive": {
            "successes": archive_result.success_count,
            "failures": archive_result.failure_count,
            "overwrites": archive_result.overwritten_count,
            "items": items,
        },
        "site": {
            "processed": site_report.processed_count,
            "written": site_report.written_count,
            "overwritten": site_report.overwritten_count,
            "failed": site_report.failed_count,
            "written_files": [path.as_posix() for path in site_report.written_files],
            "errors": list(site_report.errors),
        },
    }


def _report_markdown(payload: dict[str, object]) -> str:
    archive = payload["archive"]
    site = payload["site"]
    archive_items = archive["items"]
    lines = [
        "# Latest Archive Report",
        "",
        "## Archive",
        "",
        f"- Successes: {archive['successes']}",
        f"- Failures: {archive['failures']}",
        f"- Overwrites: {archive['overwrites']}",
        "",
        "## Site",
        "",
        f"- Processed: {site['processed']}",
        f"- Written: {site['written']}",
        f"- Overwritten: {site['overwritten']}",
        f"- Failed: {site['failed']}",
        "",
        "## Items",
        "",
    ]
    if archive_items:
        for item in archive_items:
            suffix = " overwritten" if item["overwritten"] else ""
            if item["status"] == "archived":
                lines.append(f"- OK {item['tweet_id']}: {item['input']}{suffix}")
            else:
                lines.append(f"- FAIL {item['input']}: {item['error']}")
    else:
        lines.append("- No archive items.")
    lines.append("")
    return "\n".join(lines)
