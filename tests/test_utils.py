from unittest import TestCase
from unittest.mock import Mock

from src.fuel_retail_price_tracker_latvia.utils import DEFAULT_HEADERS, fetch_html


class FetchTests(TestCase):
    def test_api_headers_do_not_change_subsequent_page_requests(self):
        session = Mock()
        session.get.return_value.text = "response"
        original_headers = DEFAULT_HEADERS.copy()
        api_headers = {"Accept": "application/json", "User-Agent": "PriceTracker/0.1"}

        self.assertEqual(fetch_html("https://example.test/api", session=session,
                                    headers=api_headers), "response")
        session.get.assert_called_once_with("https://example.test/api",
                                            headers=api_headers, timeout=45)
        session.get.return_value.raise_for_status.assert_called_once_with()
        self.assertEqual(DEFAULT_HEADERS, original_headers)
        fetch_html("https://example.test/page", session=session)
        session.get.assert_called_with("https://example.test/page",
                                       headers=original_headers, timeout=45)
