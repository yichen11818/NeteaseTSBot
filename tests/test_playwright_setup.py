import unittest
from unittest.mock import patch

from backend import main, playwright_setup


class PlaywrightStatusTests(unittest.TestCase):
    def setUp(self):
        playwright_setup.reset_browser_cache()
        playwright_setup._set_state(
            state="idle",
            message="",
            log_tail="",
            returncode=None,
            started_at=0.0,
            finished_at=0.0,
        )

    def tearDown(self):
        playwright_setup._set_state(
            state="idle",
            message="",
            log_tail="",
            returncode=None,
            started_at=0.0,
            finished_at=0.0,
        )

    def test_status_payload_has_optional_dependency_fields(self):
        with patch.object(playwright_setup, "dependency_installed", return_value=True), patch.object(
            playwright_setup, "browser_installed", return_value=False
        ):
            payload = playwright_setup.status_payload()
        self.assertTrue(payload["playwright_dependency_installed"])
        self.assertFalse(payload["playwright_browser_installed"])
        self.assertEqual("idle", payload["playwright_install_state"])
        self.assertFalse(payload["playwright_install_running"])

    def test_install_state_reports_running(self):
        playwright_setup._set_state(state="running", message="downloading")
        state = playwright_setup.install_state()
        self.assertTrue(state["running"])
        self.assertEqual("running", state["state"])

    def test_start_install_without_package_fails_fast(self):
        with patch.object(playwright_setup, "dependency_installed", return_value=False):
            state = playwright_setup.start_install()
        self.assertEqual("failed", state["state"])
        self.assertFalse(state["running"])
        self.assertIn("requirements-optional", str(state["message"]))

    def test_reset_browser_cache_clears_probe(self):
        playwright_setup._browser_cache = (10**12, True)
        playwright_setup.reset_browser_cache()
        self.assertIsNone(playwright_setup._browser_cache)

    def test_browser_installed_reads_executable_path(self):
        class FakeChromium:
            executable_path = __file__

        class FakePlaywright:
            chromium = FakeChromium()

            def __enter__(self):
                return self

            def __exit__(self, *exc_info):
                return False

        # playwright is an optional dependency; the probe must work without it.
        with patch.object(playwright_setup, "dependency_installed", return_value=True), patch.object(
            playwright_setup, "_load_sync_playwright", return_value=lambda: FakePlaywright()
        ):
            self.assertTrue(playwright_setup.browser_installed())

    def test_browser_installed_is_false_without_optional_package(self):
        with patch.object(playwright_setup, "dependency_installed", return_value=False):
            self.assertFalse(playwright_setup.browser_installed())


class _FakeSession:
    def __init__(self):
        self.rows = {}
        self.committed = 0

    def get(self, model, key):
        return self.rows.get(key)

    def add(self, row):
        self.rows[row.key] = row

    def commit(self):
        self.committed += 1

    def close(self):
        pass


class PlaywrightFallbackFlagTests(unittest.TestCase):
    def tearDown(self):
        main._bilibili_playwright_fallback_enabled = False

    def test_flag_defaults_to_disabled(self):
        session = _FakeSession()
        with patch.object(main, "new_session", return_value=session):
            enabled = main._load_bilibili_playwright_fallback_flag()
        self.assertFalse(enabled)
        self.assertFalse(main._bilibili_playwright_fallback_enabled)

    def test_flag_roundtrip(self):
        session = _FakeSession()
        main._set_bilibili_playwright_fallback_flag(session, True)
        self.assertTrue(main._bilibili_playwright_fallback_enabled)
        self.assertEqual("1", session.rows[main._BILIBILI_PLAYWRIGHT_FALLBACK_KEY].value)

        main._set_bilibili_playwright_fallback_flag(session, False)
        self.assertFalse(main._bilibili_playwright_fallback_enabled)
        self.assertEqual("0", session.rows[main._BILIBILI_PLAYWRIGHT_FALLBACK_KEY].value)

    def test_loaded_flag_is_read_from_stored_row(self):
        session = _FakeSession()
        main._set_bilibili_playwright_fallback_flag(session, True)
        main._bilibili_playwright_fallback_enabled = False
        with patch.object(main, "new_session", return_value=session):
            enabled = main._load_bilibili_playwright_fallback_flag()
        self.assertTrue(enabled)
        self.assertTrue(main._bilibili_playwright_fallback_enabled)


if __name__ == "__main__":
    unittest.main()
