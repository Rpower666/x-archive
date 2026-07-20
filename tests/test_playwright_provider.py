import unittest
from pathlib import Path
from unittest.mock import Mock, patch

from x_archive.providers.x_playwright import (
    CHROME_EXECUTABLE_ENV,
    DEFAULT_CHROME_EXECUTABLE_PATH,
    DEFAULT_STORAGE_STATE_PATH,
    STORAGE_STATE_ENV,
    XPlaywrightProvider,
    XPlaywrightProviderConfigError,
    author_from_tweet_url,
    normalize_tweet_url,
    normalize_username,
    parse_tweet_id_from_url,
    resolve_chrome_executable_path,
    resolve_storage_state_path,
    show_original_if_available,
    tweet_record_from_article_snapshot,
)


class PlaywrightProviderConfigTests(unittest.TestCase):
    def test_resolves_system_chrome_from_default_windows_path(self):
        path = resolve_chrome_executable_path(
            env={},
            path_exists=lambda value: value == DEFAULT_CHROME_EXECUTABLE_PATH,
        )

        self.assertEqual(path, DEFAULT_CHROME_EXECUTABLE_PATH)

    def test_resolves_explicit_chrome_before_env(self):
        path = resolve_chrome_executable_path(
            "explicit-chrome.exe",
            env={CHROME_EXECUTABLE_ENV: "env-chrome.exe"},
            path_exists=lambda value: True,
        )

        self.assertEqual(path, Path("explicit-chrome.exe"))

    def test_resolves_explicit_storage_state_before_env(self):
        path = resolve_storage_state_path("state.json", env={STORAGE_STATE_ENV: "env-state.json"})

        self.assertEqual(path.name, "state.json")

    def test_resolves_storage_state_from_env(self):
        path = resolve_storage_state_path(env={STORAGE_STATE_ENV: "env-state.json"})

        self.assertEqual(path.name, "env-state.json")

    def test_missing_storage_state_uses_default_auth_file(self):
        path = resolve_storage_state_path(env={})

        self.assertEqual(path, DEFAULT_STORAGE_STATE_PATH)

    def test_provider_can_be_constructed_from_storage_state_path(self):
        provider = XPlaywrightProvider(storage_state_path="state.json")

        self.assertEqual(provider.storage_state_path, Path("state.json"))

    def test_provider_reports_missing_storage_state_before_browser_launch(self):
        with patch(
            "x_archive.providers.x_playwright.DEFAULT_STORAGE_STATE_PATH",
            Path("definitely-missing-default-state.json"),
        ):
            provider = XPlaywrightProvider()

        with self.assertRaisesRegex(
            XPlaywrightProviderConfigError,
            f"storage_state file does not exist.*{STORAGE_STATE_ENV}",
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

    def test_builds_ordered_content_blocks_from_snapshot(self):
        snapshot = {
            "anchors": [
                {"href": "https://x.com/example/status/1234567890", "text": "", "ariaLabel": ""},
            ],
            "content_blocks": [
                {"type": "text", "text": "Title line\nFirst paragraph"},
                {"type": "image", "src": "https://pbs.twimg.com/media/one?format=jpg&name=large", "alt": "first image"},
                {"type": "text", "text": "Second paragraph"},
            ],
            "published_at": "2026-06-24T10:30:00.000Z",
            "media": [],
        }

        record = tweet_record_from_article_snapshot(
            snapshot,
            page_url="https://x.com/example/status/1234567890",
        )

        self.assertEqual(record.title, "Title line")
        self.assertEqual(record.text, "Title line\nFirst paragraph\n\nSecond paragraph")
        self.assertEqual(len(record.media), 1)
        self.assertEqual([block.block_type for block in record.content_blocks], ["text", "image", "text"])
        self.assertIs(record.content_blocks[1].media, record.media[0])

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

    def test_replaces_wrapped_tco_text_with_expanded_url(self):
        visible_url = "https://\ngithub.com/mcncarl/yichen\n-skills/tree/main/example\n…"
        snapshot = {
            "anchors": [
                {"href": "https://x.com/example/status/1234567890", "text": ""},
                {
                    "href": "https://t.co/short",
                    "text": visible_url,
                    "text_content": "https://github.com/mcncarl/yichen-skills/tree/main/example…",
                },
            ],
            "content_blocks": [
                {"type": "text", "text": f"中文正文\n\n{visible_url}"},
            ],
            "media": [],
        }

        record = tweet_record_from_article_snapshot(
            snapshot,
            page_url="https://x.com/example/status/1234567890",
        )

        self.assertEqual(
            record.text,
            "中文正文\n\nhttps://github.com/mcncarl/yichen-skills/tree/main/example",
        )


class OriginalLanguageSelectionTests(unittest.TestCase):
    def test_clicks_show_original_before_extracting_translated_tweet(self):
        article = Mock()
        show_original = Mock()
        show_original.first = show_original
        show_original.count.return_value = 1
        article.get_by_text.return_value = show_original

        changed = show_original_if_available(article)

        self.assertTrue(changed)
        article.get_by_text.assert_called_once_with("Show original", exact=True)
        show_original.click.assert_called_once_with()
        show_original.wait_for.assert_called_once_with(state="hidden", timeout=5_000)

    def test_leaves_english_original_unchanged_when_translation_is_absent(self):
        article = Mock()
        article.get_by_text.return_value.count.return_value = 0

        changed = show_original_if_available(article)

        self.assertFalse(changed)


if __name__ == "__main__":
    unittest.main()
