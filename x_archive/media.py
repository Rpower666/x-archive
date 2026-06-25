from __future__ import annotations

from collections.abc import Callable, Iterable
from dataclasses import dataclass, field
from pathlib import Path
from urllib.request import urlopen

from .models import TweetMedia, TweetRecord


Downloader = Callable[[str], bytes]


@dataclass(slots=True)
class MediaDownloadItem:
    tweet_id: str
    remote_url: str
    status: str
    local_path: str | None = None
    error: str | None = None


@dataclass(slots=True)
class MediaDownloadReport:
    items: list[MediaDownloadItem] = field(default_factory=list)

    @property
    def downloaded_count(self) -> int:
        return sum(1 for item in self.items if item.status == "downloaded")

    @property
    def failed_count(self) -> int:
        return sum(1 for item in self.items if item.status == "failed")


def download_media_for_records(
    records: Iterable[TweetRecord],
    *,
    docs_dir: Path | str = Path("docs"),
    downloader: Downloader | None = None,
) -> MediaDownloadReport:
    docs_dir = Path(docs_dir)
    report = MediaDownloadReport()
    fetch = downloader or _download_bytes

    for record in records:
        for index, media in enumerate(record.media, start=1):
            report.items.append(
                download_media_for_record(
                    record,
                    media,
                    media_index=index,
                    docs_dir=docs_dir,
                    downloader=fetch,
                )
            )

    return report


def download_media_for_record(
    record: TweetRecord,
    media: TweetMedia,
    *,
    media_index: int,
    docs_dir: Path | str = Path("docs"),
    downloader: Downloader | None = None,
) -> MediaDownloadItem:
    docs_dir = Path(docs_dir)
    remote_url = media.remote_url or media.url
    fetch = downloader or _download_bytes

    try:
        payload = fetch(remote_url)
        relative_path = _media_relative_path(record, media, media_index)
        output_path = docs_dir / relative_path
        output_path.parent.mkdir(parents=True, exist_ok=True)
        output_path.write_bytes(payload)
        media.local_path = relative_path.as_posix()
        return MediaDownloadItem(
            tweet_id=record.tweet_id,
            remote_url=remote_url,
            status="downloaded",
            local_path=media.local_path,
        )
    except Exception as exc:
        return MediaDownloadItem(
            tweet_id=record.tweet_id,
            remote_url=remote_url,
            status="failed",
            error=str(exc),
        )


def _download_bytes(url: str) -> bytes:
    with urlopen(url, timeout=30) as response:
        return response.read()


def _media_relative_path(record: TweetRecord, media: TweetMedia, media_index: int) -> Path:
    extension = _extension_for_media(media)
    stem = f"{media.media_type or 'media'}-{media_index:02d}"
    return Path("assets") / _safe_path_part(record.tweet_id) / f"{stem}{extension}"


def _extension_for_media(media: TweetMedia) -> str:
    path = (media.remote_url or media.url).split("?", 1)[0].lower()
    for extension in (".jpg", ".jpeg", ".png", ".webp", ".gif", ".mp4"):
        if path.endswith(extension):
            return extension
    if media.media_type == "video":
        return ".mp4"
    return ".jpg"


def _safe_path_part(value: str) -> str:
    safe = "".join(char if char.isalnum() or char in {"-", "_"} else "-" for char in value)
    return safe or "unknown"
