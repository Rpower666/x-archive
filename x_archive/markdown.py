from pathlib import Path

from .models import TweetMedia, TweetRecord


def render_tweet_markdown(
    record: TweetRecord,
    *,
    page_path: Path | str,
    docs_dir: Path | str = Path("docs"),
) -> str:
    """Render one tweet as stable Markdown with YAML front matter."""

    page_path = Path(page_path)
    docs_dir = Path(docs_dir)
    published_date = _date_part(record.published_at)
    lines: list[str] = [
        "---",
        "source: x",
        f'tweet_id: "{_escape_yaml(record.tweet_id)}"',
        f'url: "{_escape_yaml(record.url)}"',
        f'author: "@{_escape_yaml(_username(record.author_username))}"',
        f'author_name: "{_escape_yaml(record.author_name)}"',
        f'published_at: "{_escape_yaml(record.published_at)}"',
        f'archived_at: "{_escape_yaml(record.archived_at)}"',
    ]

    if record.tags:
        lines.append("tags:")
        lines.extend(f"  - {_escape_tag(tag)}" for tag in record.tags)
    else:
        lines.append("tags: []")

    lines.extend(
        [
            "---",
            "",
            f"# @{_username(record.author_username)}: {published_date}",
            "",
            record.text.rstrip(),
            "",
        ]
    )

    if record.media:
        lines.extend(["## Media", ""])
        for media in record.media:
            lines.append(_render_media(media, page_path=page_path, docs_dir=docs_dir))
        lines.append("")

    lines.extend(["## Source", "", f"[Original tweet]({record.url})", ""])
    return "\n".join(lines)


def _render_media(media: TweetMedia, *, page_path: Path, docs_dir: Path) -> str:
    alt_text = media.alt_text or media.media_type or "media"
    target = _media_target(media, page_path=page_path, docs_dir=docs_dir)
    if media.media_type == "video":
        return f"[{alt_text}]({target})"
    return f"![{alt_text}]({target})"


def _media_target(media: TweetMedia, *, page_path: Path, docs_dir: Path) -> str:
    if not media.local_path:
        return media.url

    local_path = Path(media.local_path)
    if local_path.is_absolute():
        asset_path = local_path
    else:
        parts = local_path.parts
        if parts and parts[0] == docs_dir.name:
            asset_path = Path(*parts)
        else:
            asset_path = docs_dir / local_path

    try:
        return asset_path.relative_to(page_path.parent).as_posix()
    except ValueError:
        return _relative_path(asset_path, page_path.parent)


def _relative_path(target: Path, start: Path) -> str:
    try:
        return Path(__import__("os").path.relpath(target, start)).as_posix()
    except ValueError:
        return target.as_posix()


def _date_part(value: str) -> str:
    return value[:10] if value else "unknown-date"


def _username(value: str | None) -> str:
    if not value:
        return "unknown"
    return value[1:] if value.startswith("@") else value


def _escape_yaml(value: str) -> str:
    return str(value).replace("\\", "\\\\").replace('"', '\\"')


def _escape_tag(value: str) -> str:
    text = str(value)
    if not text or any(char in text for char in ':#[]{},"\''):
        return f'"{_escape_yaml(text)}"'
    return text


