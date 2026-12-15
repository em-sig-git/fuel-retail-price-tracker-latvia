from __future__ import annotations

from playwright.sync_api import Error as PlaywrightError, sync_playwright

from ..utils import ScrapeError


def fetch_rendered_html(url: str, *, selector: str) -> str:
    """Load a public page and wait for its price table to render."""
    try:
        with sync_playwright() as playwright:
            browser = playwright.chromium.launch(headless=False)
            page = None
            try:
                page = browser.new_page()
                page.goto(url, wait_until="domcontentloaded", timeout=45_000)
                page.wait_for_selector(selector, state="attached", timeout=30_000)
                return page.content()
            except PlaywrightError as exc:
                try:
                    title = page.title() if page else "(no page)"
                except PlaywrightError:
                    title = "(unavailable)"
                raise ScrapeError(
                    f"Browser could not load prices from {url}; title={title!r}: {exc}"
                ) from exc
            finally:
                browser.close()
    except PlaywrightError as exc:
        raise ScrapeError(f"Browser could not load prices from {url}: {exc}") from exc
