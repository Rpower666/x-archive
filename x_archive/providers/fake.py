from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import replace

from x_archive.models import MediaRecord, TweetRecord
from x_archive.providers.base import XProvider


class FakeXProvider(XProvider):
    """Deterministic provider for local tests and CLI dry runs."""

    def __init__(
        self,
        *,
        tweets_by_url: Mapping[str, TweetRecord] | None = None,
        latest_by_username: Mapping[str, Sequence[TweetRecord]] | None = None,
        failing_urls: set[str] | None = None,
        media_by_url: Mapping[str, Sequence[MediaRecord]] | None = None,
    ) -> None:
        self._tweets_by_url = dict(tweets_by_url or {})
        self._latest_by_username = {
            username: list(records)
            for username, records in (latest_by_username or {}).items()
        }
        self._failing_urls = set(failing_urls or set())
        self._media_by_url = {
            url: list(records)
            for url, records in (media_by_url or {}).items()
        }

    def fetch_tweet_by_url(self, url: str) -> TweetRecord:
        if url in self._failing_urls:
            raise RuntimeError(f"fake fetch failure for {url}")

        if url in self._tweets_by_url:
            return replace(self._tweets_by_url[url])

        from x_archive.cli import parse_tweet_url

        parsed = parse_tweet_url(url)
        return TweetRecord(
            tweet_id=parsed.tweet_id,
            url=parsed.canonical_url,
            author_username=parsed.username,
            author_name=f"@{parsed.username}",
            text=f"Fake archived tweet {parsed.tweet_id}",
            media=list(self._media_by_url.get(url, [])),
            raw={"provider": "fake", "input_url": url},
        )

    def fetch_latest_by_username(self, username: str, limit: int) -> Sequence[TweetRecord]:
        if limit < 1:
            raise ValueError("limit must be at least 1")

        if username in self._latest_by_username:
            return list(self._latest_by_username[username])[:limit]

        records: list[TweetRecord] = []
        for index in range(limit):
            tweet_id = str(1_000_000_000_000 + index)
            records.append(
                TweetRecord(
                    tweet_id=tweet_id,
                    url=f"https://x.com/{username}/status/{tweet_id}",
                    author_username=username,
                    author_name=f"@{username}",
                    text=f"Fake latest tweet {index + 1} from @{username}",
                    raw={"provider": "fake", "source": "latest"},
                )
            )
        return records
