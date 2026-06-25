from __future__ import annotations

from abc import ABC, abstractmethod
from collections.abc import Iterable, Sequence

from x_archive.models import TweetRecord


class XProvider(ABC):
    """Boundary for collecting X records.

    Real providers may use public HTML, APIs, or a logged-in Playwright session.
    The rest of the application only depends on normalized TweetRecord objects.
    """

    @abstractmethod
    def fetch_tweet_by_url(self, url: str) -> TweetRecord:
        raise NotImplementedError

    def fetch_tweets_by_urls(self, urls: Iterable[str]) -> list[TweetRecord]:
        return [self.fetch_tweet_by_url(url) for url in urls]

    @abstractmethod
    def fetch_latest_by_username(self, username: str, limit: int) -> Sequence[TweetRecord]:
        raise NotImplementedError


XCollector = XProvider
