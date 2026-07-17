from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any


@dataclass(slots=True, init=False)
class TweetMedia:
    media_type: str
    url: str
    remote_url: str
    local_path: str | None
    alt_text: str | None

    def __init__(
        self,
        *,
        media_type: str,
        url: str | None = None,
        remote_url: str | None = None,
        local_path: str | None = None,
        alt_text: str | None = None,
    ) -> None:
        resolved_url = url or remote_url
        if not resolved_url:
            raise ValueError("TweetMedia requires url or remote_url")
        self.media_type = media_type
        self.url = resolved_url
        self.remote_url = resolved_url
        self.local_path = local_path
        self.alt_text = alt_text


MediaRecord = TweetMedia


@dataclass(slots=True)
class TweetContentBlock:
    block_type: str
    text: str = ""
    media: TweetMedia | None = None


@dataclass(slots=True)
class TweetRecord:
    tweet_id: str
    url: str
    title: str | None = None
    author_name: str | None = None
    author_username: str | None = None
    published_at: str | None = None
    archived_at: str | None = None
    text: str = ""
    media: list[TweetMedia] = field(default_factory=list)
    content_blocks: list[TweetContentBlock] = field(default_factory=list)
    quoted_tweet: "TweetRecord | None" = None
    retweeted_tweet: "TweetRecord | None" = None
    reply_to: str | None = None
    tags: list[str] = field(default_factory=list)
    raw: dict[str, Any] = field(default_factory=dict)


@dataclass(frozen=True, slots=True)
class ParsedTweetUrl:
    tweet_id: str
    username: str
    canonical_url: str


@dataclass(slots=True)
class ArchiveItemResult:
    input_value: str
    status: str
    tweet_id: str | None = None
    error: str | None = None
    overwritten: bool = False


@dataclass(slots=True)
class ArchiveResult:
    items: list[ArchiveItemResult]
    records_by_id: dict[str, TweetRecord] = field(default_factory=dict)

    @property
    def success_count(self) -> int:
        return sum(1 for item in self.items if item.status == "archived")

    @property
    def failure_count(self) -> int:
        return sum(1 for item in self.items if item.status == "failed")

    @property
    def overwritten_count(self) -> int:
        return sum(1 for item in self.items if item.overwritten)
