import tempfile
import unittest
from contextlib import redirect_stdout
from io import StringIO
from pathlib import Path
from unittest.mock import patch

from x_archive import cli
from x_archive.models import TweetMedia, TweetRecord
from x_archive.providers.fake import FakeXProvider


class ReadUrlFileTests(unittest.TestCase):
    def test_reads_urls_and_skips_blank_lines_and_comments(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            path = Path(tmpdir) / "links.txt"
            path.write_text(
                "\n"
                "# saved search\n"
                " https://x.com/a/status/1 \n"
                "\n"
                "https://x.com/b/status/2\n",
                encoding="utf-8",
            )

            self.assertEqual(
                cli.read_url_file(path),
                ["https://x.com/a/status/1", "https://x.com/b/status/2"],
            )


class ArchiveUrlsTests(unittest.TestCase):
    def test_batch_continues_after_single_url_failure(self):
        bad_url = "https://x.com/bad/status/404"
        provider = FakeXProvider(failing_urls={bad_url})

        result = cli.archive_urls(
            [
                "https://x.com/alice/status/100",
                bad_url,
                "https://x.com/bob/status/200",
            ],
            provider=provider,
        )

        self.assertEqual(result.success_count, 2)
        self.assertEqual(result.failure_count, 1)
        self.assertEqual(set(result.records_by_id), {"100", "200"})
        self.assertEqual(result.items[1].status, "failed")
        self.assertIn("fake fetch failure", result.items[1].error or "")

    def test_existing_tweet_id_is_overwritten(self):
        existing_records = {
            "100": TweetRecord(
                tweet_id="100",
                url="https://x.com/old/status/100",
                author_username="old",
                text="old text",
            )
        }

        result = cli.archive_urls(
            ["https://x.com/alice/status/100"],
            provider=FakeXProvider(),
            existing_records=existing_records,
        )

        self.assertEqual(result.success_count, 1)
        self.assertTrue(result.items[0].overwritten)
        self.assertEqual(existing_records["100"].author_username, "alice")
        self.assertNotEqual(existing_records["100"].text, "old text")


class CliIntegrationTests(unittest.TestCase):
    def test_auth_login_dispatches_to_login_workflow(self):
        with patch("x_archive.cli.run_auth_login", return_value=0) as login:
            exit_code = cli.main(["auth", "login"])

        self.assertEqual(exit_code, 0)
        login.assert_called_once()

    def test_default_provider_is_x_playwright_with_auth_state_path(self):
        created_paths = []

        class RecordingProvider(FakeXProvider):
            def __init__(self, *, storage_state_path=None):
                created_paths.append(storage_state_path)
                super().__init__()

        with tempfile.TemporaryDirectory() as tmpdir:
            root = Path(tmpdir)
            with patch("x_archive.cli.XPlaywrightProvider", RecordingProvider):
                with redirect_stdout(StringIO()):
                    exit_code = cli.main(
                        [
                            "archive",
                            "--url",
                            "https://x.com/alice/status/123",
                            "--auth-state",
                            str(root / "auth.json"),
                            "--docs-dir",
                            str(root / "docs"),
                            "--reports-dir",
                            str(root / "reports"),
                        ]
                    )

            self.assertEqual(exit_code, 0)
            self.assertEqual(created_paths, [str(root / "auth.json")])

    def test_fake_provider_integration_writes_docs_and_reports(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            root = Path(tmpdir)

            with redirect_stdout(StringIO()):
                exit_code = cli.main(
                    [
                        "archive",
                        "--url",
                        "https://x.com/alice/status/123",
                        "--provider",
                        "fake",
                        "--docs-dir",
                        str(root / "docs"),
                        "--reports-dir",
                        str(root / "reports"),
                    ]
                )

            self.assertEqual(exit_code, 0)
            self.assertEqual(len(list((root / "docs" / "tweets").glob("*/*/123.md"))), 1)
            self.assertTrue((root / "reports" / "latest.json").exists())
            self.assertTrue((root / "reports" / "latest.md").exists())

    def test_no_download_media_leaves_remote_url_fallback_in_markdown(self):
        url = "https://x.com/alice/status/123"
        provider = FakeXProvider(
            media_by_url={
                url: [
                    TweetMedia(
                        media_type="image",
                        url="https://pbs.twimg.com/media/remote-image.jpg",
                        alt_text="Remote image",
                    )
                ]
            }
        )

        with tempfile.TemporaryDirectory() as tmpdir:
            root = Path(tmpdir)
            with patch("x_archive.cli.FakeXProvider", return_value=provider):
                with redirect_stdout(StringIO()):
                    exit_code = cli.main(
                        [
                            "archive",
                            "--url",
                            url,
                            "--provider",
                            "fake",
                            "--docs-dir",
                            str(root / "docs"),
                            "--reports-dir",
                            str(root / "reports"),
                            "--no-download-media",
                        ]
                    )

            [markdown_path] = list((root / "docs" / "tweets").glob("*/*/123.md"))
            markdown = markdown_path.read_text(encoding="utf-8")
            self.assertEqual(exit_code, 0)
            self.assertIn("![Remote image](https://pbs.twimg.com/media/remote-image.jpg)", markdown)
            self.assertFalse((root / "docs" / "assets").exists())


if __name__ == "__main__":
    unittest.main()
