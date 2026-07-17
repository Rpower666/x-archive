import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from x_archive.auth import AuthLoginError, playwright_install_guidance, run_auth_login


class AuthLoginTests(unittest.TestCase):
    def test_install_guidance_uses_current_python(self):
        guidance = playwright_install_guidance()

        self.assertIn(f'"{sys.executable}" -m pip install playwright', guidance)
        self.assertNotIn("-m playwright install", guidance)

    def test_missing_playwright_raises_install_guidance(self):
        with patch("x_archive.auth._load_sync_playwright", side_effect=ImportError):
            with self.assertRaisesRegex(AuthLoginError, "pip install playwright"):
                run_auth_login()

    def test_login_waits_once_and_saves_storage_state(self):
        events = []

        class FakePage:
            def goto(self, url, **kwargs):
                events.append(("goto", url))

        class FakeContext:
            def new_page(self):
                return FakePage()

            def storage_state(self, *, path):
                events.append(("storage_state", path))
                Path(path).write_text('{"cookies": [{"domain": ".x.com"}], "origins": []}', encoding="utf-8")

            def close(self):
                events.append(("close",))

        class FakeChromium:
            def launch_persistent_context(self, **kwargs):
                events.append(("launch", kwargs))
                return FakeContext()

        class FakePlaywright:
            chromium = FakeChromium()

        class FakeManager:
            def __enter__(self):
                return FakePlaywright()

            def __exit__(self, *args):
                return None

        prompts = []
        with tempfile.TemporaryDirectory() as tmpdir:
            root = Path(tmpdir)
            chrome = root / "chrome.exe"
            chrome.touch()
            auth_path = root / "auth.json"
            profile_path = root / "profile"

            exit_code = run_auth_login(
                auth_path=auth_path,
                profile_path=profile_path,
                chrome_path=chrome,
                input_fn=lambda prompt: prompts.append(prompt),
                output_fn=lambda message: None,
                sync_playwright_fn=lambda: FakeManager(),
            )

        self.assertEqual(exit_code, 0)
        self.assertEqual(len(prompts), 1)
        self.assertIn(("goto", "https://x.com/login"), events)
        self.assertIn(("storage_state", str(auth_path)), events)


if __name__ == "__main__":
    unittest.main()
