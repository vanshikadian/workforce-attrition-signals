"""
Pull JOLTS data from the BLS public API, save raw JSON to raw/.
Falls back to the BLS flat file if the API is unavailable.

Series IDs are 21 chars: JT + seasonal(1) + industry(6) + state(2) + area(5) + sizeclass(2) + element(2) + ratelevel(1).
All series here are seasonally adjusted, national, all sizes.
"""

import os
import json
import time
import sys
import requests
from pathlib import Path

RAW_DIR = Path("raw")
RAW_DIR.mkdir(exist_ok=True)

INDUSTRIES = [
    ("000000", "Total nonfarm"),
    ("100000", "Total private"),
    ("110099", "Mining and logging"),
    ("230000", "Construction"),
    ("300000", "Manufacturing"),
    ("320000", "Durable goods manufacturing"),
    ("340000", "Nondurable goods manufacturing"),
    ("400000", "Trade, transportation, and utilities"),
    ("420000", "Wholesale trade"),
    ("440000", "Retail trade"),
    ("480099", "Transportation, warehousing, and utilities"),
    ("510000", "Information"),
    ("510099", "Financial activities"),
    ("520000", "Finance and insurance"),
    ("530000", "Real estate and rental and leasing"),
    ("540099", "Professional and business services"),
    ("600000", "Private education and health services"),
    ("610000", "Private educational services"),
    ("620000", "Health care and social assistance"),
    ("700000", "Leisure and hospitality"),
    ("710000", "Arts, entertainment, and recreation"),
    ("720000", "Accommodation and food services"),
    ("810000", "Other services"),
    ("900000", "Government"),
    ("910000", "Federal"),
    ("920000", "State and local"),
    ("923000", "State and local government education"),
    ("929000", "State and local government, excluding education"),
]

ELEMENTS = ["JO", "HI", "QU", "LD", "TS"]
RATELEVELS = ["R", "L"]

TIME_WINDOWS = [("2005", "2014"), ("2015", "2024"), ("2025", "2026")]

FLAT_FILE_URL = "https://download.bls.gov/pub/time.series/jt/jt.data.0.Current"
BLS_V1_URL = "https://api.bls.gov/publicAPI/v1/timeseries/data/"
BLS_V2_URL = "https://api.bls.gov/publicAPI/v2/timeseries/data/"


def build_series_ids():
    ids = []
    for ind_code, _ in INDUSTRIES:
        for elem in ELEMENTS:
            for rl in RATELEVELS:
                sid = f"JTS{ind_code}000000000{elem}{rl}"
                assert len(sid) == 21, f"ID length wrong: {sid}"
                ids.append(sid)
    return ids


def pull_via_api(all_series):
    api_key = os.environ.get("BLS_API_KEY", "").strip()
    if api_key:
        url = BLS_V2_URL
        batch_size = 50
        print(f"BLS_API_KEY found, using v2 (up to 50 series/request)")
    else:
        url = BLS_V1_URL
        batch_size = 25
        print("No BLS_API_KEY, using v1 (up to 25 series/request)")

    batch_num = 0
    total_rows = 0
    errors = []

    for start_year, end_year in TIME_WINDOWS:
        batches = [all_series[i:i + batch_size] for i in range(0, len(all_series), batch_size)]
        for batch in batches:
            batch_num += 1
            payload = {"seriesid": batch, "startyear": start_year, "endyear": end_year}
            if api_key:
                payload["registrationkey"] = api_key

            try:
                resp = requests.post(url, json=payload, timeout=60)
                resp.raise_for_status()
            except requests.RequestException as exc:
                errors.append(f"batch {batch_num}: {exc}")
                print(f"  ERROR batch {batch_num}: {exc}")
                continue

            out_file = RAW_DIR / f"batch_{batch_num:03d}_{start_year}_{end_year}.json"
            out_file.write_text(resp.text, encoding="utf-8")

            data = resp.json()
            status = data.get("status", "UNKNOWN")
            series_returned = len(data.get("Results", {}).get("series", []))
            rows_in_batch = sum(len(s.get("data", [])) for s in data.get("Results", {}).get("series", []))
            total_rows += rows_in_batch

            print(
                f"  batch {batch_num:03d}  window={start_year}-{end_year}"
                f"  status={status}  series={series_returned}  rows={rows_in_batch}"
                f"  -> {out_file.name}"
            )

            for msg in data.get("message", []):
                print(f"    API message: {msg}")

            if not api_key:
                time.sleep(1)

    return batch_num, total_rows, errors


def pull_via_flat_file(all_series):
    """Download the BLS flat file and filter to our series. Saves as raw/flat_file.tsv."""
    print(f"Downloading flat file from {FLAT_FILE_URL}")
    print("(This file is ~50-100 MB and covers all JOLTS series. Please wait.)")

    out_file = RAW_DIR / "flat_file.tsv"
    target_set = set(all_series)

    with requests.get(FLAT_FILE_URL, stream=True, timeout=120) as resp:
        resp.raise_for_status()
        total_bytes = 0
        with out_file.open("wb") as fh:
            for chunk in resp.iter_content(chunk_size=65536):
                fh.write(chunk)
                total_bytes += len(chunk)
                if total_bytes % (10 * 1024 * 1024) < 65536:
                    print(f"  downloaded {total_bytes // (1024*1024)} MB so far")

    print(f"Saved {total_bytes // (1024*1024)} MB to {out_file}")

    # Filter lines for our series
    filtered_file = RAW_DIR / "flat_file_filtered.tsv"
    kept = 0
    with out_file.open("r", encoding="utf-8") as fin, filtered_file.open("w", encoding="utf-8") as fout:
        header = fin.readline()
        fout.write(header)
        for line in fin:
            sid = line.split()[0] if line.strip() else ""
            if sid in target_set:
                fout.write(line)
                kept += 1

    print(f"Filtered to {kept} rows matching our {len(target_set)} series -> {filtered_file}")
    return kept


def main():
    all_series = build_series_ids()
    print(f"Series to pull: {len(all_series)}")
    print(f"Time windows: {TIME_WINDOWS}")
    print()

    batch_num, total_rows, errors = pull_via_api(all_series)

    if errors:
        print(f"\n{len(errors)} batch(es) failed via API.")
        if input("Fall back to BLS flat file download? (y/n): ").strip().lower() == "y":
            pull_via_flat_file(all_series)
        else:
            print("Stopping. Fix API errors above and re-run.")
            sys.exit(1)

    print()
    print(f"Done. {batch_num} batches saved to raw/. Total data rows returned: {total_rows:,}")
    print(f"Raw files in raw/: {len(list(RAW_DIR.iterdir()))} files")


if __name__ == "__main__":
    main()
