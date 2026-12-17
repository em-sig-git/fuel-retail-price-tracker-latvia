from __future__ import annotations
 
import json
import logging
import time
from typing import Iterable, List
 
import requests
from bs4 import BeautifulSoup, Tag
 
from ..models import FuelRecord
from ..utils import (
    ScrapeError,
    clean_text,
    extract_first_decimal,
    fetch_html,
    normalize_address,
    soupify,
)
from ..validation import validate_brand_records
from .base import BaseBrandScraper
from .browser import fetch_rendered_html
 
 
class CircleKScraper(BaseBrandScraper):
    brand = "Circle K"
    source_url = "https://www.circlek.lv/degviela-miles/degvielas-cenas"
    fuel_map = {
        "95miles": "E95",
        "98miles+": "E98",
        "Dmiles": "DD",
        "Dmiles+": "DD+",
        "Autogāze": "LPG",
    }
 
    def scrape(self, timestamp: str) -> Iterable[FuelRecord]:
        html = fetch_html(self.source_url, session=self.session)
        soup = soupify(html)
        records: List[FuelRecord] = []
        for row in soup.select("table tr"):
            cells = [clean_text(cell.get_text(" ", strip=True)) for cell in row.select("th, td")]
            if len(cells) < 3:
                continue
            raw_name = cells[0]
            fuel_code = self.fuel_map.get(raw_name)
            if not fuel_code:
                continue
            price = extract_first_decimal(cells[1])
            if price is None:
                continue
            address = normalize_address(cells[2])
            records.append(
                FuelRecord(
                    timestamp=timestamp,
                    country=self.country,
                    brand=self.brand,
                    fuel_code=fuel_code,
                    fuel_name_raw=raw_name,
                    price_eur_l=price,
                    dus_address=address,
                    source_url=self.source_url,
                    note="",
                )
            )
        return records
 
 
class VirsiScraper(BaseBrandScraper):
    brand = "Virši"
    source_url = "https://www.virsi.lv/lv/privatpersonam/degviela/degvielas-un-elektrouzlades-cenas"
    fallback_url = "https://www.virsi.lt/lv/privatpersonam/degviela/degvielas-un-elektrouzlades-cenas"
    fuel_map = {
        "95E": "E95",
        "98E": "E98",
        "DD": "DD",
        "CNG": "CNG",
        "LPG": "LPG",
    }
 
    def scrape(self, timestamp: str) -> Iterable[FuelRecord]:
        failures = []
        for url in (self.source_url, self.fallback_url):
            try:
                html = fetch_html(url, session=self.session)
                soup = soupify(html)
                if url == self.fallback_url:
                    title = clean_text(soup.title.get_text()) if soup.title else ""
                    if "Latvijā" not in title or "Virši" not in title:
                        raise ScrapeError(
                            "Official alternate domain did not return the Latvian price page"
                        )
                records = self._parse_price_cards(soup, timestamp, url)
                validate_brand_records(self.brand, [record.to_dict() for record in records])
                if url == self.fallback_url:
                    logging.info("%s: collected Latvian prices from %s", self.brand, url)
                return records
            except (requests.RequestException, ScrapeError) as exc:
                failures.append(f"{url}: {exc}")
                logging.warning("%s price source failed: %s: %s", self.brand, url, exc)
        raise ScrapeError("Virši price collection failed; " + "; ".join(failures))

    def _parse_price_cards(
        self, soup: BeautifulSoup, timestamp: str, source_url: str
    ) -> List[FuelRecord]:
        records: List[FuelRecord] = []
        for card in soup.select(".price-card"):
            spans = card.select("p.price span")
            if len(spans) < 2:
                continue
            raw_name = clean_text(spans[0].get_text())
            fuel_code = self.fuel_map.get(raw_name)
            if not fuel_code:
                continue
            price = extract_first_decimal(spans[1].get_text())
            if price is None:
                continue
            address_node = card.select_one("p.address")
            address = normalize_address(address_node.get_text(" ", strip=True)) if address_node else ""
            records.append(
                FuelRecord(
                    timestamp=timestamp,
                    country=self.country,
                    brand=self.brand,
                    fuel_code=fuel_code,
                    fuel_name_raw=raw_name,
                    price_eur_l=price,
                    dus_address=address,
                    source_url=source_url,
                    note="",
                )
            )
        return records
 
 
class ViadaScraper(BaseBrandScraper):
    brand = "Viada"
    source_url = "https://www.viada.lv/zemakas-degvielas-cenas/"
    api_url = "https://www.viada.lv/wp-json/wp/v2/pages/8830"
    api_headers = {
        "Accept": "application/json",
        "User-Agent": "LatviaFuelPriceTracker/0.1 (+https://github.com/em-sig-git/fuel-retail-price-tracker-latvia)",
    }
    retry_delays = (0, 5, 15)
    # Keep the historical CSV codes and record the current label separately.
    fuel_label_map = {
        "95 multi fx": "Ecto-95",
        "95 multi fx plus": "Ecto-95+",
        "95 multi fx +": "Ecto-95+",
        "98 multi fx": "E98",
        "d": "DD",
        "d multi fx": "Ecto-DD",
        "gāze": "LPG",
        "e85": "E85",
    }
    fuel_map = {
        "petrol_95ecto_new.png": "Ecto-95",
        "petrol_95ectoplus_new.png": "Ecto-95+",
        "petrol_98_new.png": "E98",
        "petrol_d_new.png": "DD",
        "petrol_d_ecto_new.png": "Ecto-DD",
        "petrol_e85_new.png": "E85",
        "GAZE.png": "LPG",
    }
 
    def scrape(self, timestamp: str) -> Iterable[FuelRecord]:
        for attempt, delay in enumerate(self.retry_delays, start=1):
            if delay:
                logging.info("Viada: retrying both official sources in %s seconds", delay)
                time.sleep(delay)
            try:
                return self._scrape_once(timestamp)
            except ScrapeError as exc:
                logging.warning("Viada attempt %s/%s failed: %s", attempt, len(self.retry_delays), exc)
                last_error = exc

        logging.warning("Viada: HTTP sources exhausted; trying the official price page in Chromium")
        try:
            html = fetch_rendered_html(
                self.source_url, selector=".fuel-table > .fuel-table__row, table tr"
            )
            records = self._parse_html(html, timestamp, self.source_url)
            validate_brand_records(self.brand, [record.to_dict() for record in records])
            logging.info("Viada: collected %s price rows with Chromium", len(records))
            return records
        except ScrapeError as exc:
            raise ScrapeError(
                f"Viada price collection failed after {len(self.retry_delays)} attempts "
                f"({last_error}); browser fallback failed ({exc})"
            ) from exc

    def _scrape_once(self, timestamp: str) -> List[FuelRecord]:
        try:
            html = fetch_html(self.source_url, session=self.session)
            records = self._parse_html(html, timestamp, self.source_url)
            if records:
                validate_brand_records(self.brand, [record.to_dict() for record in records])
                return records
            title_tag = soupify(html).title
            title = clean_text(title_tag.get_text())[:120] if title_tag else "(no title)"
            raise ScrapeError(f"Viada price page has no recognized rows; title={title!r}")
        except (requests.RequestException, ScrapeError) as exc:
            primary_error = str(exc)
            logging.warning("Viada price page failed: %s; trying official page API", exc)

        try:
            api_text = fetch_html(self.api_url, session=self.session, headers=self.api_headers)
            try:
                payload = json.loads(api_text)
            except ValueError as exc:
                title_tag = soupify(api_text).title
                title = clean_text(title_tag.get_text())[:120] if title_tag else "(no title)"
                raise ScrapeError(
                    f"Viada API returned non-JSON content; title={title!r}, "
                    f"length={len(api_text)}"
                ) from exc
            if not isinstance(payload, dict) or (
                payload.get("id") != 8830
                or payload.get("link") != self.source_url
                or payload.get("slug") != "zemakas-degvielas-cenas"
            ):
                raise ScrapeError("Viada API did not return the official Latvian price page")
            content = payload.get("content")
            html = content.get("rendered") if isinstance(content, dict) else None
            if not isinstance(html, str) or not html.strip():
                raise ScrapeError("Viada API returned no rendered price content")
            records = self._parse_html(html, timestamp, self.api_url)
            validate_brand_records(self.brand, [record.to_dict() for record in records])
            logging.info("Viada: collected %s price rows from official page API", len(records))
            return records
        except (requests.RequestException, ValueError, ScrapeError) as exc:
            raise ScrapeError(
                f"Viada price page failed ({primary_error}); official page API failed ({exc})"
            ) from exc

    def _parse_html(self, html: str, timestamp: str, source_url: str) -> List[FuelRecord]:
        soup = soupify(html)
        new_rows = soup.select(".fuel-table > .fuel-table__row")
        if new_rows:
            return list(self._parse_fuel_table(new_rows, timestamp, source_url))

        records: List[FuelRecord] = []
        for row in soup.select("table tr"):
            cells = row.select("td")
            if len(cells) < 3:
                continue
            img = cells[0].select_one("img")
            if not img:
                continue
            src = img.get("src", "")
            key = src.rsplit("/", 1)[-1]
            fuel_code = self.fuel_map.get(key)
            if not fuel_code:
                continue
            price = extract_first_decimal(cells[1].get_text(" ", strip=True))
            if price is None:
                continue
            raw_name = fuel_code
            address = normalize_address(clean_text(cells[2].get_text(" ", strip=True)))
            records.append(
                FuelRecord(
                    timestamp=timestamp,
                    country=self.country,
                    brand=self.brand,
                    fuel_code=fuel_code,
                    fuel_name_raw=raw_name,
                    price_eur_l=price,
                    dus_address=address,
                    source_url=source_url,
                    note="Multiple DUS may share one price row",
                )
            )
        return records

    def _parse_fuel_table(
        self, rows: Iterable[Tag], timestamp: str, source_url: str
    ) -> Iterable[FuelRecord]:
        for row in rows:
            label = row.select_one(".fuel-table__fuel > span")
            raw_name = clean_text(label.get_text(" ", strip=True)) if label else ""
            fuel_code = self.fuel_label_map.get(raw_name.casefold())
            if not fuel_code:
                logging.warning("Viada: unrecognized fuel label %r", raw_name)
                continue

            price_tag = row.select_one(".fuel-table__price")
            price_text = price_tag.get_text(" ", strip=True) if price_tag else ""
            price = extract_first_decimal(price_text)
            stations = []
            for station in row.select(".fuel-table__stations > li"):
                name_tag = station.select_one(".fuel-table__station")
                address_tag = station.select_one(".fuel-table__address")
                name = clean_text(name_tag.get_text(" ", strip=True)) if name_tag else ""
                address_text = address_tag.get_text(" ", strip=True) if address_tag else ""
                address = normalize_address(address_text)
                if not name or not address:
                    raise ScrapeError(f"Viada: incomplete station for {raw_name}")
                stations.append(f"{name} : {address}")
            if price is None or not stations:
                raise ScrapeError(f"Viada: missing price or stations for {raw_name}")

            yield FuelRecord(
                timestamp=timestamp,
                country=self.country,
                brand=self.brand,
                fuel_code=fuel_code,
                fuel_name_raw=raw_name,
                price_eur_l=price,
                dus_address=", ".join(stations),
                source_url=source_url,
                note="Multiple DUS may share one price row",
            )
 
 
class LatvijasNaftaScraper(BaseBrandScraper):
    brand = "Latvijas Nafta"
    source_url = "https://www.lnafta.lv/lv/start/dus-tikls"
    fuel_map = {
        "95 E": "E95",
        "98 E": "E98",
        "DD Eiro": "DD",
        "DDL**": "DD+",
        "Auto gāze": "LPG",
    }
 
    def scrape(self, timestamp: str) -> Iterable[FuelRecord]:
        html = fetch_html(self.source_url, session=self.session)
        soup = soupify(html)
        records: List[FuelRecord] = []
 
        for table in soup.select("table.dusRegion"):
            header_cells = [clean_text(th.get_text(" ", strip=True)) for th in table.select("tr:first-child th")]
            if not header_cells:
                continue
            fuel_indexes = {
                idx: self.fuel_map[header]
                for idx, header in enumerate(header_cells)
                if header in self.fuel_map
            }
            if not fuel_indexes:
                continue
 
            rows = table.select("tr")[1:]
            for row in rows:
                cells = row.select("td")
                if len(cells) < len(header_cells):
                    continue
                address = normalize_address(clean_text(cells[0].get_text(" ", strip=True)))
                for idx, fuel_code in fuel_indexes.items():
                    raw_value = clean_text(cells[idx].get_text(" ", strip=True))
                    price = extract_first_decimal(raw_value)
                    if price is None:
                        continue
                    raw_name = header_cells[idx]
                    records.append(
                        FuelRecord(
                            timestamp=timestamp,
                            country=self.country,
                            brand=self.brand,
                            fuel_code=fuel_code,
                            fuel_name_raw=raw_name,
                            price_eur_l=price,
                            dus_address=address,
                            source_url=self.source_url,
                            note="Only rows with numeric values are recorded",
                        )
                    )
        return records
 
 
LATVIA_SCRAPERS = [
    CircleKScraper,
    VirsiScraper,
    ViadaScraper,
    LatvijasNaftaScraper,
]
