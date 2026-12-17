import json
import requests
from bs4 import BeautifulSoup
from src.fuel_retail_price_tracker_latvia.scrapers.latvia import ViadaScraper
from src.fuel_retail_price_tracker_latvia.utils import DEFAULT_HEADERS, timestamp_now_iso
from src.fuel_retail_price_tracker_latvia.validation import validate_brand_records

with requests.Session() as session:
    cases = [
        ("page", ViadaScraper.source_url, DEFAULT_HEADERS),
        ("existing_api", ViadaScraper.api_url, DEFAULT_HEADERS),
        ("json_api", ViadaScraper.api_url, {**DEFAULT_HEADERS, **ViadaScraper.api_headers}),
    ]
    for name, url, headers in cases:
        response = session.get(url, headers=headers, timeout=45)
        soup = BeautifulSoup(response.text, "lxml")
        report = {"client": name, "status": response.status_code,
                  "content_type": response.headers.get("Content-Type"),
                  "title": soup.title.get_text() if soup.title else None}
        try:
            html = response.json()["content"]["rendered"] if name != "page" else response.text
            records = ViadaScraper(session)._parse_html(html, timestamp_now_iso(), url)
            validate_brand_records("Viada", [row.to_dict() for row in records])
            report["valid_rows"] = len(records)
        except (ValueError, KeyError, TypeError, RuntimeError) as exc:
            report["error"] = str(exc)[:180]
        print(json.dumps(report), flush=True)
