"""
Spot-check 5 values from clean_jolts against the live BLS API.
Results written to VERIFICATION.md.
"""

import os
import json
import sqlite3
import requests
from pathlib import Path
from datetime import date

DB_PATH = Path("jolts.db")
VERIFICATION_MD = Path("VERIFICATION.md")
BLS_V2_URL = "https://api.bls.gov/publicAPI/v2/timeseries/data/"
BLS_V1_URL = "https://api.bls.gov/publicAPI/v1/timeseries/data/"

SPOT_CHECKS = [
    ("JTS000000000000000QUR", 2019, "M12", "Total nonfarm quits rate Dec 2019"),
    ("JTS000000000000000LDR", 2020, "M04", "Total nonfarm layoffs rate Apr 2020 (COVID spike)"),
    ("JTS700000000000000QUR", 2022, "M01", "Leisure & hospitality quits rate Jan 2022"),
    ("JTS000000000000000HIL", 2010, "M06", "Total nonfarm hires level Jun 2010"),
    ("JTS540099000000000QUR", 2023, "M06", "Prof & business services quits rate Jun 2023"),
]


def get_our_value(conn, series_id, year, period):
    cur = conn.execute(
        "SELECT value FROM clean_jolts WHERE series_id=? AND year=? AND period=?",
        (series_id, year, period),
    )
    row = cur.fetchone()
    return row[0] if row else None


def fetch_bls_value(series_id, year, period):
    """Re-query the BLS API for a single series/year. Returns the value for the requested period."""
    api_key = os.environ.get("BLS_API_KEY", "").strip()
    url = BLS_V2_URL if api_key else BLS_V1_URL

    payload = {
        "seriesid": [series_id],
        "startyear": str(year),
        "endyear": str(year),
    }
    if api_key:
        payload["registrationkey"] = api_key

    resp = requests.post(url, json=payload, timeout=30)
    resp.raise_for_status()
    data = resp.json()

    for s in data.get("Results", {}).get("series", []):
        for obs in s.get("data", []):
            if obs["period"] == period:
                v = obs.get("value", "").strip()
                return float(v) if v not in ("", "-") else None
    return None


def values_match(ours, theirs, tolerance=0.001):
    if ours is None and theirs is None:
        return True
    if ours is None or theirs is None:
        return False
    return abs(ours - theirs) <= tolerance


def main():
    conn = sqlite3.connect(DB_PATH)
    results = []
    api_error = None

    for sid, year, period, desc in SPOT_CHECKS:
        our_val = get_our_value(conn, sid, year, period)
        bls_val = None
        source = "BLS API"

        try:
            bls_val = fetch_bls_value(sid, year, period)
        except Exception as exc:
            api_error = str(exc)
            source = "API unavailable"

        match = values_match(our_val, bls_val) if api_error is None else "API_ERROR"

        results.append({
            "series_id": sid,
            "year": year,
            "period": period,
            "description": desc,
            "our_value": our_val,
            "bls_value": bls_val,
            "match": match,
            "source": source,
        })

        status = "MATCH" if match is True else ("MISMATCH" if match is False else str(match))
        print(f"  {sid}  {year}/{period}  ours={our_val}  bls={bls_val}  [{status}]")

    conn.close()

    today = date.today().isoformat()
    lines = [
        "# Verification",
        "",
        f"Generated {today}. Five values from clean_jolts spot-checked against the BLS public API.",
        "",
        "| Series | Period | Description | Our Value | BLS Value | Match |",
        "|--------|--------|-------------|-----------|-----------|-------|",
    ]
    all_match = True
    for r in results:
        m = r["match"]
        if m is not True:
            all_match = False
        match_str = "YES" if m is True else ("NO" if m is False else str(m))
        lines.append(
            f"| {r['series_id']} | {r['year']}/{r['period']} | {r['description']}"
            f" | {r['our_value']} | {r['bls_value']} | {match_str} |"
        )

    lines += [
        "",
        "## Notes",
        "",
    ]

    if api_error:
        lines.append(f"API was unavailable during verification: `{api_error}`.")
        lines.append("Values in the BLS column could not be retrieved.")
    elif all_match:
        lines.append(
            "All five values match the BLS API to within 0.001. "
            "The pipeline reproduces official published figures."
        )
    else:
        mismatches = [r for r in results if r["match"] is not True]
        lines.append(f"WARNING: {len(mismatches)} value(s) did not match the BLS API.")
        for r in mismatches:
            lines.append(
                f"- {r['series_id']} {r['year']}/{r['period']}: "
                f"ours={r['our_value']} bls={r['bls_value']}"
            )

    lines += [
        "",
        "Data source: BLS JOLTS public API (https://api.bls.gov/publicAPI/v2/timeseries/data/).",
        "Data is public and aggregated. No individual employee records are used.",
    ]

    VERIFICATION_MD.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"\nVERIFICATION.md written.")

    if not all_match and not api_error:
        print("WARNING: at least one value does not match BLS. See VERIFICATION.md.")


if __name__ == "__main__":
    main()
