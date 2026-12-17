import json
import re
import requests
from bs4 import BeautifulSoup
from src.fuel_retail_price_tracker_latvia.scrapers.latvia import ViadaScraper
from src.fuel_retail_price_tracker_latvia.utils import DEFAULT_HEADERS, timestamp_now_iso
from src.fuel_retail_price_tracker_latvia.validation import validate_brand_records

urls = [
    ViadaScraper.source_url,
    ViadaScraper.api_url,
    "https://www.viada.lv/?rest_route=/wp/v2/pages/8830",
]
with requests.Session() as session:
    scraper = ViadaScraper(session)
    for url in urls:
        info = {"url": url}
        try:
            r = session.get(url, headers=DEFAULT_HEADERS, timeout=45)
            soup = BeautifulSoup(r.text, "lxml")
            info = {"url": url, "status": r.status_code,
                    "type": r.headers.get("content-type"),
                    "server": r.headers.get("server"),
                    "title": soup.title.get_text() if soup.title else None,
                    "scripts": [s.get("src") for s in soup.select("script[src]")],
                    "length": len(r.content)}
            if "One moment" in (info["title"] or ""):
                info["visible_text"] = soup.get_text(" ", strip=True)[:500]
                info["vendor_markers"] = sorted(set(re.findall(
                    r"(?i)ddos.guard|ddos.guardian|cloudflare|imunify360|sucuri|blazingfast|anubis|datadome",
                    r.text)))
            if url != ViadaScraper.source_url:
                p = r.json()
                assert p["id"] == 8830 and p["link"] == ViadaScraper.source_url
                assert p["slug"] == "zemakas-degvielas-cenas"
                html = p["content"]["rendered"]
                info["api_id"] = p["id"]
            else:
                html = r.text
            records = scraper._parse_html(html, timestamp_now_iso(), url)
            validate_brand_records("Viada", [row.to_dict() for row in records])
            info["valid_prices"] = [(row.fuel_code, row.price_eur_l) for row in records]
        except Exception as e:
            info["error"] = str(e)[:250]
        print(json.dumps(info, ensure_ascii=False), flush=True)
