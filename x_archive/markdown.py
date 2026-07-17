from pathlib import Path

from .models import TweetContentBlock, TweetMedia, TweetRecord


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
    heading = _heading(record, published_date=published_date)
    lines: list[str] = [
        "---",
        "source: x",
        f'tweet_id: "{_escape_yaml(record.tweet_id)}"',
        f'title: "{_escape_yaml(record.title or "")}"',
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

    lines.extend(["---", "", f"# {heading}", ""])

    body_lines = _render_content_blocks(
        record.content_blocks,
        page_path=page_path,
        docs_dir=docs_dir,
        title=record.title,
    )
    if not body_lines:
        body_lines = _render_text_lines(record.text)

    if body_lines:
        lines.extend(body_lines)
        lines.append("")

    if record.media and not record.content_blocks:
        lines.extend(["## Media", ""])
        for media in record.media:
            lines.append(_render_media(media, page_path=page_path, docs_dir=docs_dir))
        lines.append("")

    lines.extend(["## Source", "", f"[Original tweet]({record.url})", ""])
    return "\n".join(lines)


def _render_content_blocks(
    blocks: list[TweetContentBlock],
    *,
    page_path: Path,
    docs_dir: Path,
    title: str | None = None,
) -> list[str]:
    lines: list[str] = []
    title_skipped = False
    for block in blocks:
        if block.block_type == "text" and block.text.strip():
            text = block.text
            if title and not title_skipped:
                text = _drop_leading_title(text, title)
                title_skipped = True
            _append_block(lines, _render_text_lines(text))
        elif block.block_type in {"image", "video", "media"} and block.media is not None:
            _append_block(lines, [_render_media(block.media, page_path=page_path, docs_dir=docs_dir)])
    while lines and lines[-1] == "":
        lines.pop()
    return lines


def _drop_leading_title(text: str, title: str) -> str:
    lines = text.replace("\r\n", "\n").split("\n")
    while lines and not lines[0].strip():
        lines.pop(0)
    if lines and _normalize_text(lines[0]) == _normalize_text(title):
        lines.pop(0)
    return "\n".join(lines).strip()


def _normalize_text(value: str) -> str:
    return " ".join(value.split())


def _append_block(lines: list[str], block_lines: list[str]) -> None:
    if not block_lines:
        return
    if lines and lines[-1] != "":
        lines.append("")
    lines.extend(block_lines)
    if lines and lines[-1] != "":
        lines.append("")


def _render_text_lines(text: str) -> list[str]:
    paragraphs = [line.strip() for line in text.replace("\r\n", "\n").split("\n") if line.strip()]
    lines: list[str] = []
    for paragraph in paragraphs:
        if lines:
            lines.append("")
        lines.append(paragraph)
    return lines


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


def _heading(record: TweetRecord, *, published_date: str) -> str:
    if record.title:
        return record.title
    return f"@{_username(record.author_username)}: {published_date}"


def _date_part(value: str) -> str:
    return value[:10] if value else "unknown-date"


def _username(value: str | None) -> str:
    if not value:
        return "unknown"
    return value[1:] if value.startswith("@") else value


def _escape_yaml(value: str | None) -> str:
    return str(value or "").replace("\\", "\\\\").replace('"', '\\"')


def _escape_tag(value: str) -> str:
    text = str(value)
    if not text or any(char in text for char in ':#[]{},"\''):
        return f'"{_escape_yaml(text)}"'
    return text
