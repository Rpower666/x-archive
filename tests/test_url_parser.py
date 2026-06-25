import unittest

from x_archive.cli import parse_tweet_url


class ParseTweetUrlTests(unittest.TestCase):
    def test_parses_x_status_url(self):
        parsed = parse_tweet_url("https://x.com/example/status/1234567890")

        self.assertEqual(parsed.tweet_id, "1234567890")
        self.assertEqual(parsed.username, "example")
        self.assertEqual(parsed.canonical_url, "https://x.com/example/status/1234567890")

    def test_parses_twitter_mobile_url_with_query_string(self):
        parsed = parse_tweet_url(
            "https://mobile.twitter.com/Example_User/statuses/987654321?s=20"
        )

        self.assertEqual(parsed.tweet_id, "987654321")
        self.assertEqual(parsed.username, "Example_User")
        self.assertEqual(parsed.canonical_url, "https://x.com/Example_User/status/987654321")

    def test_rejects_non_tweet_url(self):
        with self.assertRaises(ValueError):
            parse_tweet_url("https://x.com/example")

    def test_rejects_unsupported_host(self):
        with self.assertRaises(ValueError):
            parse_tweet_url("https://example.com/user/status/123")


if __name__ == "__main__":
    unittest.main()
