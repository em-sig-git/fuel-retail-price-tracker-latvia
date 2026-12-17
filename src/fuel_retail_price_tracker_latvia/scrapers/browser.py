from __future__ import annotations

import logging

from playwright.sync_api import Error as PlaywrightError, sync_playwright

from ..utils import ScrapeError


def fetch_rendered_html(url: str, *, selector: str) -> str:
    """Load a public page and wait for its price table to render."""
    failures = []
    try:
        with sync_playwright() as playwright:
            for name in ("chromium", "webkit"):
                browser = None
                page = None
                try:
                    browser = getattr(playwright, name).launch(headless=name == "webkit")
                    page = browser.new_page()
                    page.goto(url, wait_until="domcontentloaded", timeout=45_000)
                    page.wait_for_selector(selector, state="attached", timeout=30_000)
                    html = page.content()
                    logging.info("Rendered %s with %s", url, name)
                    return html
                except PlaywrightError as exc:
                    try:
                        title = page.title() if page else "(no page)"
                    except PlaywrightError:
                        title = "(unavailable)"
                    failure = f"{name}: title={title!r}: {exc}"
                    failures.append(failure)
                    logging.warning("Browser source failed for %s: %s", url, failure)
                finally:
                    if browser is not None:
                        try:
                            browser.close()
                        except PlaywrightError:
                            logging.warning("Could not close the %s browser", name)
    except PlaywrightError as exc:
        raise ScrapeError(f"Browser could not load prices from {url}: {exc}") from exc
    raise ScrapeError(f"Browser could not load prices from {url}; {'; '.join(failures)}")
