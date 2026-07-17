import json
import tempfile
import unittest
from pathlib import Path

from x_archive.media import download_media_for_records
from x_archive.models import ArchiveItemResult, ArchiveResult, TweetMedia, TweetRecord
from x_archive.site import write_archive_site, write_latest_reports


class SiteGenerationTests(unittest.TestCase):
    def test_writes_docs_indexes_robots_and_report(self):
        with tempfile.TemporaryDirectory() as tmp:
            docs_dir = Path(tmp) / "docs"
            records = [
                TweetRecord(
                    tweet_id="111",
                    url="https://x.com/alice/status/111",
                    author_name="Alice",
                    author_username="alice",
                    published_at="2026-06-24T10:30:00Z",
                    archived_at="2026-06-24T12:00:00Z",
                    text="First archived tweet",
                ),
                TweetRecord(
                    tweet_id="222",
                    url="https://x.com/bob/status/222",
                    author_name="Bob",
                    author_username="bob",
                    published_at="2026-05-01T09:00:00Z",
                    archived_at="2026-06-24T12:05:00Z",
                    text="Second archived tweet",
                ),
            ]

            report = write_archive_site(records, docs_dir=docs_dir)

            first_page = docs_dir / "tweets" / "2026" / "06" / "111.md"
            second_page = docs_dir / "tweets" / "2026" / "05" / "222.md"
            self.assertTrue(first_page.exists())
            self.assertTrue(second_page.exists())
            self.assertTrue((docs_dir / "index.md").exists())
            self.assertTrue((docs_dir / "tweets" / "index.md").exists())
            self.assertTrue((docs_dir / "robots.txt").exists())

            self.assertEqual(report.processed_count, 2)
            self.assertEqual(report.written_count, 2)
            self.assertEqual(report.failed_count, 0)
            self.assertIn("2 processed", report.as_text())
            self.assertIn("docs/tweets/2026/06/111.md", report.as_text().replace("\\", "/"))

            home_index = (docs_dir / "index.md").read_text(encoding="utf-8")
            tweets_index = (docs_dir / "tweets" / "index.md").read_text(encoding="utf-8")
            robots = (docs_dir / "robots.txt").read_text(encoding="utf-8")

            self.assertIn("# X Archive", home_index)
            self.assertIn("[Tweets](tweets/index.md)", home_index)
            self.assertIn("[@alice: 2026-06-24](2026/06/111.md)", tweets_index)
            self.assertIn("[@bob: 2026-05-01](2026/05/222.md)", tweets_index)
            self.assertIn("User-agent: *\nDisallow: /\n", robots)
    def test_uses_record_title_for_page_filename(self):
        with tempfile.TemporaryDirectory() as tmp:
            docs_dir = Path(tmp) / "docs"
            title = "Codex App别再一条线程聊到底：这样拆任务，AI 才不会互相打架"
            record = TweetRecord(
                tweet_id="2078053760098840772",
                url="https://x.com/afei_ai/status/2078053760098840772",
                author_name="AFei Liang",
                author_username="afei_ai",
                published_at="2026-07-17T09:46:39.000Z",
                title=title,
                text="Body",
            )

            report = write_archive_site([record], docs_dir=docs_dir)

            page = docs_dir / "tweets" / "2026" / "07" / f"{title}.md"
            self.assertTrue(page.exists())
            self.assertIn(page, report.written_files)
            self.assertIn(f"[{title}](<2026/07/{title}.md>)", (docs_dir / "tweets" / "index.md").read_text(encoding="utf-8"))

    def test_overwrites_same_tweet_id_without_duplicate_index_entries(self):
        with tempfile.TemporaryDirectory() as tmp:
            docs_dir = Path(tmp) / "docs"
            original = TweetRecord(
                tweet_id="111",
                url="https://x.com/alice/status/111",
                author_name="Alice",
                author_username="alice",
                published_at="2026-06-24T10:30:00Z",
                archived_at="2026-06-24T12:00:00Z",
                text="Original text",
            )
            updated = TweetRecord(
                tweet_id="111",
                url="https://x.com/alice/status/111",
                author_name="Alice",
                author_username="alice",
                published_at="2026-06-24T10:30:00Z",
                archived_at="2026-06-24T13:00:00Z",
                text="Updated text",
            )

            write_archive_site([original], docs_dir=docs_dir)
            report = write_archive_site([updated], docs_dir=docs_dir)

            page = docs_dir / "tweets" / "2026" / "06" / "111.md"
            tweets_index = (docs_dir / "tweets" / "index.md").read_text(encoding="utf-8")

            self.assertIn("Updated text", page.read_text(encoding="utf-8"))
            self.assertEqual(tweets_index.count("2026/06/111.md"), 1)
            self.assertEqual(report.overwritten_count, 1)

    def test_downloads_media_to_assets_when_downloader_succeeds(self):
        with tempfile.TemporaryDirectory() as tmp:
            docs_dir = Path(tmp) / "docs"
            record = TweetRecord(
                tweet_id="111",
                url="https://x.com/alice/status/111",
                author_name="Alice",
                author_username="alice",
                published_at="2026-06-24T10:30:00Z",
                archived_at="2026-06-24T12:00:00Z",
                text="Post with media",
                media=[
                    TweetMedia(
                        media_type="image",
                        url="https://pbs.twimg.com/media/example.png",
                        alt_text="example",
                    )
                ],
            )

            report = download_media_for_records(
                [record],
                docs_dir=docs_dir,
                downloader=lambda url: b"image-bytes",
            )

            self.assertEqual(report.downloaded_count, 1)
            self.assertEqual(record.media[0].local_path, "assets/111/image-01.png")
            self.assertEqual(
                (docs_dir / "assets" / "111" / "image-01.png").read_bytes(),
                b"image-bytes",
            )

    def test_keeps_remote_media_url_when_download_fails(self):
        with tempfile.TemporaryDirectory() as tmp:
            docs_dir = Path(tmp) / "docs"
            record = TweetRecord(
                tweet_id="111",
                url="https://x.com/alice/status/111",
                author_name="Alice",
                author_username="alice",
                published_at="2026-06-24T10:30:00Z",
                archived_at="2026-06-24T12:00:00Z",
                text="Post with media",
                media=[
                    TweetMedia(
                        media_type="image",
                        url="https://pbs.twimg.com/media/fallback.jpg",
                        alt_text="fallback",
                    )
                ],
            )

            def failing_downloader(url):
                raise RuntimeError("download failed")

            media_report = download_media_for_records(
                [record],
                docs_dir=docs_dir,
                downloader=failing_downloader,
            )
            site_report = write_archive_site([record], docs_dir=docs_dir)

            page = docs_dir / "tweets" / "2026" / "06" / "111.md"
            self.assertEqual(media_report.failed_count, 1)
            self.assertIsNone(record.media[0].local_path)
            self.assertIn(
                "![fallback](https://pbs.twimg.com/media/fallback.jpg)",
                page.read_text(encoding="utf-8"),
            )
            self.assertEqual(site_report.failed_count, 0)

    def test_writes_latest_json_and_markdown_reports(self):
        with tempfile.TemporaryDirectory() as tmp:
            reports_dir = Path(tmp) / "reports"
            archive_result = ArchiveResult(
                items=[
                    ArchiveItemResult(
                        input_value="https://x.com/alice/status/111",
                        status="archived",
                        tweet_id="111",
                        overwritten=True,
                    ),
                    ArchiveItemResult(
                        input_value="https://x.com/bad/status/404",
                        status="failed",
                        error="not found",
                    ),
                ],
                records_by_id={},
            )
            site_report = write_archive_site([], docs_dir=Path(tmp) / "docs")

            json_path, markdown_path = write_latest_reports(
                archive_result,
                site_report,
                reports_dir=reports_dir,
            )

            payload = json.loads(json_path.read_text(encoding="utf-8"))
            markdown = markdown_path.read_text(encoding="utf-8")

            self.assertEqual(payload["archive"]["successes"], 1)
            self.assertEqual(payload["archive"]["failures"], 1)
            self.assertEqual(payload["archive"]["overwrites"], 1)
            self.assertIn("- OK 111: https://x.com/alice/status/111 overwritten", markdown)
            self.assertIn("- FAIL https://x.com/bad/status/404: not found", markdown)


if __name__ == "__main__":
    unittest.main()
