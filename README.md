# Bank of England FX Rate Downloader

Downloads historical daily spot exchange rates from the [Bank of England](https://www.bankofengland.co.uk/boeapps/database/Rates.asp) and saves them as CSV files.

## Setup

```bash
uv sync
cp config.example.json config.json
```

## Usage

```bash
uv run python download.py
```

The script is idempotent — re-running it only downloads missing dates. Existing data is never re-fetched.

## Configuration

Edit `config.json` to set which currency pairs to download:

```json
{
  "currency_pairs": [
    {
      "currency": "US Dollar",
      "code": "USD",
      "min_date": "2020-01-01"
    }
  ],
  "base_currency": "GBP",
  "output_dir": "data",
  "raw_cache_dir": "data/raw",
  "request_delay_seconds": 0.5
}
```

- **currency** — name as it appears on the BoE website (e.g. "US Dollar", "Euro", "Australian Dollar", "Japanese Yen")
- **code** — short code used in the output filename
- **min_date** — earliest date to download from
- **request_delay_seconds** — delay between requests to avoid hammering the BoE server

## Output

One CSV per currency pair in `data/`:

```
data/USD_GBP.csv
data/EUR_GBP.csv
data/AUD_GBP.csv
```

Each CSV has columns: `date`, `currency`, `rate_per_gbp` (units of foreign currency per 1 GBP).

Raw page data is cached in `data/raw/` as JSON files (one per date, containing all currencies). This means adding a new currency pair doesn't require re-downloading historical pages.

## Available currencies

Australian Dollar, Canadian Dollar, Chinese Yuan, Czech Koruna, Danish Krone, Euro, Hong Kong Dollar, Hungarian Forint, Indian Rupee, Israeli Shekel, Japanese Yen, Malaysian ringgit, New Zealand Dollar, Norwegian Krone, Polish Zloty, Saudi Riyal, Singapore Dollar, South African Rand, South Korean Won, Swedish Krona, Swiss Franc, Taiwan Dollar, Thai Baht, Turkish Lira, US Dollar.

## Notes

- Only business days have data — weekends and UK bank holidays are skipped automatically.
- Rates are sourced from the BoE's daily spot exchange rate page.
