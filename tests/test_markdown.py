import unittest
from pathlib import Path

from x_archive.markdown import render_tweet_markdown
from x_archive.models import TweetContentBlock, TweetMedia, TweetRecord


class MarkdownRenderingTests(unittest.TestCase):
    def test_renders_stable_front_matter_and_body(self):
        record = TweetRecord(
            tweet_id="1234567890",
            url="https://x.com/alice/status/1234567890",
            author_name="Alice Example",
            author_username="alice",
            published_at="2026-06-24T10:30:00Z",
            archived_at="2026-06-24T12:00:00Z",
            text="First line\n\nSecond line",
            tags=["research", "x"],
        )

        rendered = render_tweet_markdown(
            record,
            page_path=Path("docs/tweets/2026/06/1234567890.md"),
            docs_dir=Path("docs"),
        )

        self.assertTrue(rendered.startswith("---\nsource: x\n"))
        self.assertIn('tweet_id: "1234567890"\n', rendered)
        self.assertIn('author: "@alice"\n', rendered)
        self.assertIn('author_name: "Alice Example"\n', rendered)
        self.assertIn('published_at: "2026-06-24T10:30:00Z"\n', rendered)
        self.assertIn('archived_at: "2026-06-24T12:00:00Z"\n', rendered)
        self.assertIn("  - research\n  - x\n", rendered)
        self.assertIn("# @alice: 2026-06-24\n", rendered)
        self.assertIn("First line\n\nSecond line\n", rendered)
        self.assertIn("[Original tweet](https://x.com/alice/status/1234567890)", rendered)

    def test_renders_local_media_path_when_available_and_remote_fallback_otherwise(self):
        record = TweetRecord(
            tweet_id="1234567890",
            url="https://x.com/alice/status/1234567890",
            author_name="Alice Example",
            author_username="alice",
            published_at="2026-06-24T10:30:00Z",
            archived_at="2026-06-24T12:00:00Z",
            text="Post with media",
            media=[
                TweetMedia(
                    media_type="image",
                    url="https://pbs.twimg.com/media/remote-image.jpg",
                    local_path="assets/1234567890/image-01.jpg",
                    alt_text="Local image",
                ),
                TweetMedia(
                    media_type="image",
                    url="https://pbs.twimg.com/media/remote-only.jpg",
                    alt_text="Remote image",
                ),
            ],
        )

        rendered = render_tweet_markdown(
            record,
            page_path=Path("docs/tweets/2026/06/1234567890.md"),
            docs_dir=Path("docs"),
        )

        self.assertIn("## Media\n", rendered)
        self.assertIn("![Local image](../../../assets/1234567890/image-01.jpg)", rendered)
        self.assertIn("![Remote image](https://pbs.twimg.com/media/remote-only.jpg)", rendered)

    def test_renders_ordered_content_blocks_and_title(self):
        image = TweetMedia(
            media_type="image",
            url="https://pbs.twimg.com/media/diagram.jpg",
            local_path="assets/1234567890/image-01.jpg",
            alt_text="Diagram",
        )
        record = TweetRecord(
            tweet_id="1234567890",
            url="https://x.com/alice/status/1234567890",
            author_name="Alice Example",
            author_username="alice",
            published_at="2026-06-24T10:30:00Z",
            title="Codex App别再一条线程聊到底：这样拆任务，AI 才不会互相打架",
            text="Before image\nAfter image",
            media=[image],
            content_blocks=[
                TweetContentBlock(block_type="text", text="Before image"),
                TweetContentBlock(block_type="media", media=image),
                TweetContentBlock(block_type="text", text="After image"),
            ],
        )

        rendered = render_tweet_markdown(
            record,
            page_path=Path("docs/tweets/2026/06/title.md"),
            docs_dir=Path("docs"),
        )

        self.assertIn(
            "# Codex App别再一条线程聊到底：这样拆任务，AI 才不会互相打架\n",
            rendered,
        )
        self.assertLess(rendered.index("Before image"), rendered.index("![Diagram]"))
        self.assertLess(rendered.index("![Diagram]"), rendered.index("After image"))
        self.assertNotIn("## Media", rendered)

if __name__ == "__main__":
    unittest.main()
