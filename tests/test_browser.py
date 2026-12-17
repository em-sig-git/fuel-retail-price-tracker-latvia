from __future__ import annotations

import unittest
from unittest.mock import patch

from playwright.sync_api import TimeoutError as BrowserTimeout

from src.fuel_retail_price_tracker_latvia.scrapers.browser import fetch_rendered_html
from src.fuel_retail_price_tracker_latvia.utils import ScrapeError


class BrowserFallbackTests(unittest.TestCase):
    def setUp(self) -> None:
        factory = self.enterContext(patch(
            "src.fuel_retail_price_tracker_latvia.scrapers.browser.sync_playwright"
        ))
        self.playwright = factory.return_value.__enter__.return_value
        self.chrome = self.playwright.chromium.launch.return_value
        self.webkit = self.playwright.webkit.launch.return_value
        self.chrome_page = self.chrome.new_page.return_value
        self.webkit_page = self.webkit.new_page.return_value

    def test_successful_chromium_does_not_open_another_browser(self) -> None:
        self.chrome_page.content.return_value = "<div>prices</div>"
        self.assertEqual(fetch_rendered_html("https://example.test/", selector=".price"), "<div>prices</div>")
        self.playwright.webkit.launch.assert_not_called()
        self.chrome.close.assert_called_once()

    def test_webkit_recovers_when_chromium_stays_on_verification(self) -> None:
        self.chrome_page.title.return_value = "One moment, please..."
        self.chrome_page.wait_for_selector.side_effect = BrowserTimeout("No price table")
        self.webkit_page.content.return_value = "<div>current prices</div>"
        result = fetch_rendered_html("https://example.test/", selector=".price")
        self.assertEqual(result, "<div>current prices</div>")
        self.chrome.close.assert_called_once()
        self.webkit.close.assert_called_once()

    def test_all_browser_failures_are_reported_and_browsers_are_closed(self) -> None:
        for page in (self.chrome_page, self.webkit_page):
            page.title.return_value = "One moment, please..."
            page.wait_for_selector.side_effect = BrowserTimeout("No price table")
        with self.assertRaisesRegex(ScrapeError, "chromium:.*One moment.*webkit:.*One moment"):
            fetch_rendered_html("https://example.test/", selector=".price")
        self.chrome.close.assert_called_once()
        self.webkit.close.assert_called_once()
