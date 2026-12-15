# Latvia fuel retail price tracker

Install dependencies and the Chromium browser:

```sh
pip install -r requirements.txt
python -m playwright install --with-deps chromium
```

Run the scraper on Linux with a virtual display for the Viada browser fallback:

```sh
xvfb-run -a python -m src.fuel_retail_price_tracker_latvia.main
```

Viada first tries its official price page and WordPress API, with up to three
attempts and 5- and 15-second pauses. If both HTTP sources remain unavailable,
it loads the official price page in full Chromium. Every result is validated
before storage. Failed sources are reported while valid records from other
brands are saved; historical prices are not copied into new observations.

Run the unit tests with `python -m unittest discover -s tests -v`.
