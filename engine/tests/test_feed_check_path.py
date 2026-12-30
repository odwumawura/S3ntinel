"""Regression: /api/system/feed-check resolved probe_feeds.py via
parents[2] — wrong both locally (repo root) and on Render (src/), so
Settings → Feed check failed with Errno 2. The path must resolve to
the existing engine/scripts/probe_feeds.py."""
import unittest
from pathlib import Path
from unittest import mock

import s3ntinel.api as api


class TestFeedCheckPath(unittest.TestCase):
    def test_probe_path_resolves_to_existing_script(self):
        captured = {}

        def spy(name, path, *args, **kwargs):
            captured["path"] = Path(path)
            raise FileNotFoundError("stop after capture")

        api._FEED_CHECK_CACHE.update({"at": 0.0, "result": None})
        with mock.patch("importlib.util.spec_from_file_location", spy):
            with self.assertRaises(FileNotFoundError):
                api._feed_check_payload()
        self.assertEqual(captured["path"].name, "probe_feeds.py")
        self.assertTrue(captured["path"].exists(),
                        f"probe script path does not exist: {captured['path']}")


if __name__ == "__main__":
    unittest.main()
