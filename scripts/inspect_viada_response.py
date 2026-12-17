import json
from urllib.parse import urlparse, parse_qs
import requests
from bs4 import BeautifulSoup
from playwright.sync_api import sync_playwright, Error
from src.fuel_retail_price_tracker_latvia.scrapers.latvia import ViadaScraper
from src.fuel_retail_price_tracker_latvia.utils import DEFAULT_HEADERS, timestamp_now_iso
from src.fuel_retail_price_tracker_latvia.validation import validate_brand_records

with requests.Session() as session:
    for url in (ViadaScraper.source_url, ViadaScraper.api_url):
        response = session.get(url, headers=DEFAULT_HEADERS, timeout=30)
        soup = BeautifulSoup(response.text, "lxml")
        print(json.dumps({"client":"requests","url":url,"status":response.status_code,
                          "title":soup.title.get_text() if soup.title else None}), flush=True)

with sync_playwright() as pw:
    for name in ("chromium","webkit"):
        browser = getattr(pw,name).launch(headless=name == "webkit")
        page = browser.new_page()
        failed_checks = []
        def observe(request):
            failed_checks.extend(parse_qs(urlparse(request.url).query).get("failedChecks",[]))
        page.on("request",observe)
        try:
            page.goto(ViadaScraper.source_url, wait_until="domcontentloaded", timeout=45000)
            page.wait_for_selector(".fuel-table > .fuel-table__row", state="attached", timeout=30000)
            with requests.Session() as session:
                rows = ViadaScraper(session)._parse_html(page.content(), timestamp_now_iso(), ViadaScraper.source_url)
            validate_brand_records("Viada",[row.to_dict() for row in rows])
            print(json.dumps({"browser":name,"valid_rows":len(rows),
                              "prices":[[r.fuel_code,r.price_eur_l] for r in rows]}), flush=True)
        except Error as exc:
            print(json.dumps({"browser":name,"title":page.title(),
                              "failed_checks":failed_checks,"error":str(exc)[:180]}), flush=True)
        finally:
            browser.close()
