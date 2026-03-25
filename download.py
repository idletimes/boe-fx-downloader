#!/usr/bin/env python3
"""
Bank of England FX Rate Downloader

Scrapes daily spot exchange rates from the Bank of England website
and saves them as CSV files per currency pair.
"""

import csv
import json
import os
import re
import sys
import time
from datetime import date, datetime, timedelta
from pathlib import Path

import requests
from bs4 import BeautifulSoup

BASE_URL = "https://www.bankofengland.co.uk/boeapps/database/Rates.asp"
SCRIPT_DIR = Path(__file__).parent
MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun",
          "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]


def load_config():
    config_path = SCRIPT_DIR / "config.json"
    with open(config_path) as f:
        return json.load(f)


def get_output_path(config, code):
    output_dir = SCRIPT_DIR / config["output_dir"]
    output_dir.mkdir(parents=True, exist_ok=True)
    return output_dir / f"{code}_GBP.csv"


def get_raw_cache_path(config, d):
    cache_dir = SCRIPT_DIR / config["raw_cache_dir"]
    cache_dir.mkdir(parents=True, exist_ok=True)
    return cache_dir / f"{d.isoformat()}.json"


def load_existing_dates(csv_path):
    """Load dates already present in a CSV file."""
    dates = set()
    if csv_path.exists():
        with open(csv_path) as f:
            reader = csv.DictReader(f)
            for row in reader:
                dates.add(row["date"])
    return dates


def load_cached_raw(config, d):
    """Load raw data from cache for a given date."""
    cache_path = get_raw_cache_path(config, d)
    if cache_path.exists():
        with open(cache_path) as f:
            return json.load(f)
    return None


def save_raw_cache(config, d, data):
    """Save raw scraped data to cache."""
    cache_path = get_raw_cache_path(config, d)
    with open(cache_path, "w") as f:
        json.dump(data, f, indent=2)


def fetch_rates_for_date(d, session, delay):
    """Fetch all exchange rates for a given date from BoE."""
    params = {
        "TD": d.day,
        "TM": MONTHS[d.month - 1],
        "TY": d.year,
        "into": "GBP",
        "rateview": "D",
    }

    time.sleep(delay)
    resp = session.get(BASE_URL, params=params, timeout=30)
    resp.raise_for_status()

    soup = BeautifulSoup(resp.text, "html.parser")

    # Check for "No data found" error (weekends/holidays)
    error = soup.find("p", class_="error")
    if error and "No data found" in error.text:
        return None

    # Parse the rates table - look for rows with currency links
    rates = {}
    for link in soup.find_all("a", title=re.compile(r"^XUDL")):
        currency_name = link.text.strip()
        # The rate is in the next td sibling
        td = link.find_parent("td")
        if td:
            rate_td = td.find_next_sibling("td")
            if rate_td:
                rate_text = rate_td.text.strip()
                try:
                    rate = float(rate_text)
                    rates[currency_name] = rate
                except ValueError:
                    continue

    if not rates:
        return None

    return rates


def generate_business_days(start_date, end_date):
    """Generate all weekdays between start and end date."""
    d = start_date
    while d <= end_date:
        if d.weekday() < 5:  # Monday=0 to Friday=4
            yield d
        d += timedelta(days=1)


def ensure_csv_header(csv_path):
    """Create CSV file with header if it doesn't exist."""
    if not csv_path.exists():
        with open(csv_path, "w", newline="") as f:
            writer = csv.writer(f)
            writer.writerow(["date", "currency", "rate_per_gbp"])


def append_to_csv(csv_path, d, currency_code, rate):
    """Append a single rate row to a CSV file."""
    with open(csv_path, "a", newline="") as f:
        writer = csv.writer(f)
        writer.writerow([d.isoformat(), currency_code, rate])


def main():
    config = load_config()
    delay = config.get("request_delay_seconds", 0.5)

    # Map currency names (as they appear on BoE) to config entries
    currency_map = {}
    for pair in config["currency_pairs"]:
        currency_map[pair["currency"]] = pair

    # Determine the overall date range we need
    today = date.today()

    # Find the earliest min_date across all pairs
    earliest = min(
        datetime.strptime(p["min_date"], "%Y-%m-%d").date()
        for p in config["currency_pairs"]
    )

    # Load existing dates per currency pair
    existing = {}
    for pair in config["currency_pairs"]:
        code = pair["code"]
        csv_path = get_output_path(config, code)
        ensure_csv_header(csv_path)
        existing[code] = load_existing_dates(csv_path)

    # Find dates we need to fetch:
    # A date needs fetching if ANY configured currency is missing it
    # (and it's within that currency's min_date range)
    dates_to_fetch = set()
    for d in generate_business_days(earliest, today):
        d_str = d.isoformat()
        for pair in config["currency_pairs"]:
            pair_min = datetime.strptime(pair["min_date"], "%Y-%m-%d").date()
            if d >= pair_min and d_str not in existing[pair["code"]]:
                dates_to_fetch.add(d)
                break

    dates_to_fetch = sorted(dates_to_fetch)

    if not dates_to_fetch:
        print("All data is up to date. Nothing to download.")
        return

    print(f"Need to fetch {len(dates_to_fetch)} dates "
          f"({dates_to_fetch[0]} to {dates_to_fetch[-1]})")

    session = requests.Session()
    session.headers.update({
        "User-Agent": "Mozilla/5.0 (compatible; BoE-FX-Downloader/1.0)"
    })

    fetched = 0
    skipped = 0
    errors = 0

    for i, d in enumerate(dates_to_fetch):
        d_str = d.isoformat()

        # Check raw cache first
        rates = load_cached_raw(config, d)
        from_cache = rates is not None

        if not from_cache:
            try:
                rates = fetch_rates_for_date(d, session, delay)
            except Exception as e:
                print(f"  ERROR fetching {d_str}: {e}")
                errors += 1
                continue

        if rates is None:
            # Non-business day or holiday
            skipped += 1
            if (i + 1) % 100 == 0:
                print(f"  Progress: {i + 1}/{len(dates_to_fetch)} "
                      f"(fetched={fetched}, skipped={skipped}, errors={errors})")
            continue

        # Cache the raw data
        if not from_cache:
            save_raw_cache(config, d, rates)

        # Write rates to per-currency CSVs
        for pair in config["currency_pairs"]:
            pair_min = datetime.strptime(pair["min_date"], "%Y-%m-%d").date()
            code = pair["code"]
            name = pair["currency"]

            if d < pair_min:
                continue
            if d_str in existing[code]:
                continue
            if name in rates:
                csv_path = get_output_path(config, code)
                append_to_csv(csv_path, d, code, rates[name])
                existing[code].add(d_str)

        fetched += 1
        source = "cache" if from_cache else "web"
        if fetched % 50 == 0 or (i + 1) == len(dates_to_fetch):
            print(f"  Progress: {i + 1}/{len(dates_to_fetch)} "
                  f"(fetched={fetched}, skipped={skipped}, errors={errors}) "
                  f"[last: {d_str} from {source}]")

    print(f"\nDone! Fetched={fetched}, Skipped={skipped}, Errors={errors}")

    # Print summary of CSV files
    for pair in config["currency_pairs"]:
        csv_path = get_output_path(config, pair["code"])
        count = len(load_existing_dates(csv_path))
        print(f"  {csv_path.name}: {count} rows")


if __name__ == "__main__":
    main()
