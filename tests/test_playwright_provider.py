import unittest
from pathlib import Path

from x_archive.providers.x_playwright import (
    STORAGE_STATE_ENV,
    XPlaywrightProvider,
    XPlaywrightProviderConfigError,
    author_from_tweet_url,
    normalize_tweet_url,
    normalize_username,
    parse_tweet_id_from_url,
    resolve_storage_state_path,
    tweet_record_from_article_snapshot,
)


class PlaywrightProviderConfigTests(unittest.TestCase):
    def test_resolves_explicit_storage_state_before_env(self):
        path = resolve_storage_state_path("state.json", env={STORAGE_STATE_ENV: "env-state.json"})

        self.assertEqual(path.name, "state.json")

    def test_resolves_storage_state_from_env(self):
        path = resolve_storage_state_path(env={STORAGE_STATE_ENV: "env-state.json"})

        self.assertEqual(path.name, "env-state.json")

    def test_missing_storage_state_returns_none(self):
        self.assertIsNone(resolve_storage_state_path(env={}))

    def test_provider_can_be_constructed_from_storage_state_path(self):
        provider = XPlaywrightProvider(storage_state_path="state.json")

        self.assertEqual(provider.storage_state_path, Path("state.json"))

    def test_provider_reports_missing_storage_state_before_browser_launch(self):
        provider = XPlaywrightProvider()

        with self.assertRaisesRegex(
            XPlaywrightProviderConfigError,
            f"Missing Playwright login state.*{STORAGE_STATE_ENV}",
        ):
            provider.fetch_tweet_by_url("https://x.com/example/status/1234567890")

    def test_provider_reports_invalid_storage_state_path_before_browser_launch(self):
        missing_path = Path("definitely-missing-playwright-state.json")
        provider = XPlaywrightProvider(storage_state_path=missing_path)

        with self.assertRaisesRegex(
            XPlaywrightProviderConfigError,
            f"storage_state file does not exist.*{STORAGE_STATE_ENV}",
        ):
            provider.fetch_tweet_by_url("https://x.com/example/status/1234567890")

class TweetUrlParsingTests(unittest.TestCase):
    def test_extracts_tweet_id_from_x_status_url(self):
        self.assertEqual(
            parse_tweet_id_from_url("https://x.com/example/status/1234567890?s=20"),
            "1234567890",
        )

    def test_extracts_tweet_id_from_twitter_statuses_url(self):
        self.assertEqual(
            parse_tweet_id_from_url("https://twitter.com/example/statuses/1234567890"),
            "1234567890",
        )

    def test_normalizes_tweet_url_to_x_dot_com(self):
        self.assertEqual(
            normalize_tweet_url("https://twitter.com/example/status/1234567890?s=20"),
            "https://x.com/example/status/1234567890",
        )

    def test_author_from_status_url(self):
        self.assertEqual(
            author_from_tweet_url("https://x.com/example/status/1234567890"),
            "example",
        )

    def test_validates_username(self):
        self.assertEqual(normalize_username("@example_1"), "example_1")
        with self.assertRaises(ValueError):
            normalize_username("not/a/user")


class TweetSnapshotParsingTests(unittest.TestCase):
    def test_builds_tweet_record_from_snapshot(self):
        snapshot = {
            "anchors": [
                {"href": "https://x.com/example/status/1234567890", "text": "", "ariaLabel": ""},
            ],
            "tweet_texts": ["Hello archive\nsecond line"],
            "published_at": "2026-06-24T10:30:00.000Z",
            "media": [
                {"src": "https://pbs.twimg.com/media/abc123?format=jpg&name=large", "alt": "image alt"},
                {"src": "https://pbs.twimg.com/profile_images/avatar.jpg", "alt": "avatar"},
                {"src": "https://pbs.twimg.com/media/abc123?format=jpg&name=large", "alt": "duplicate"},
            ],
        }

        record = tweet_record_from_article_snapshot(
            snapshot,
            page_url="https://x.com/example/status/1234567890",
        )

        self.assertEqual(record.tweet_id, "1234567890")
        self.assertEqual(record.url, "https://x.com/example/status/1234567890")
        self.assertEqual(record.author_username, "example")
        self.assertEqual(record.text, "Hello archive\nsecond line")
        self.assertEqual(record.published_at, "2026-06-24T10:30:00.000Z")
        self.assertEqual(len(record.media), 1)
        self.assertEqual(record.media[0].media_type, "image")
        self.assertEqual(record.media[0].local_path, None)
        self.assertIn("media_contract", record.raw)

    def test_uses_fallback_id_for_i_web_status_url(self):
        snapshot = {
            "anchors": [{"href": "https://x.com/i/web/status/1234567890"}],
            "tweet_texts": ["Text"],
            "media": [],
        }

        record = tweet_record_from_article_snapshot(
            snapshot,
            page_url="https://x.com/i/web/status/1234567890",
            fallback_tweet_id="1234567890",
        )

        self.assertEqual(record.tweet_id, "1234567890")
        self.assertIsNone(record.author_username)


if __name__ == "__main__":
    unittest.main()


