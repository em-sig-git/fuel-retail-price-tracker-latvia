import json
import requests
from bs4 import BeautifulSoup
from src.fuel_retail_price_tracker_latvia.utils import DEFAULT_HEADERS
with requests.Session() as session:
    r = session.get("https://www.viada.lv/zemakas-degvielas-cenas/", headers=DEFAULT_HEADERS, timeout=30)
    s = BeautifulSoup(r.text, "lxml")
    title = s.title.get_text() if s.title else ""
    print(json.dumps({"status": r.status_code, "title": title, "length": len(r.content),
                      "cookie_names": list(session.cookies.keys())}), flush=True)
    if "One moment" in title:
        print("FORM_METADATA=" + json.dumps([
            {"action":f.get("action"), "method":f.get("method"),
             "input_names":[i.get("name") for i in f.select("input")]}
            for f in s.select("form")]), flush=True)
        for tag in s.select("script"):
            print("SCRIPT_END=" + (tag.string or tag.get_text())[-6500:], flush=True)
