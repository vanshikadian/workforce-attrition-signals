"""Load raw BLS API responses (or flat file) into SQLite."""

import json
import sqlite3
from pathlib import Path

RAW_DIR = Path("raw")
DB_PATH = Path("jolts.db")


def parse_series_id(sid):
    """Split a 21-char JOLTS series ID into its components."""
    return {
        "seasonal":        sid[2],
        "industry_code":   sid[3:9],
        "state_code":      sid[9:11],
        "area_code":       sid[11:16],
        "sizeclass_code":  sid[16:18],
        "dataelement_code": sid[18:20],
        "ratelevel_code":  sid[20],
    }


def footnote_text(footnotes):
    """Flatten BLS footnote list to a single string of codes."""
    if not footnotes:
        return ""
    codes = [f.get("code", "") for f in footnotes if f.get("code")]
    return ",".join(c for c in codes if c)


def create_schema(conn):
    conn.executescript("""
        CREATE TABLE IF NOT EXISTS raw_jolts (
            series_id       TEXT NOT NULL,
            year            INTEGER NOT NULL,
            period          TEXT NOT NULL,
            value           REAL,
            footnote_codes  TEXT,
            batch_file      TEXT
        );

        CREATE TABLE IF NOT EXISTS series_meta (
            series_id       TEXT PRIMARY KEY,
            seasonal        TEXT,
            industry_code   TEXT,
            state_code      TEXT,
            area_code       TEXT,
            sizeclass_code  TEXT,
            dataelement_code TEXT,
            ratelevel_code  TEXT
        );
    """)
    conn.commit()


def load_json_batches(conn):
    """Load all batch_*.json files from raw/."""
    rows_loaded = 0
    series_seen = set()

    json_files = sorted(RAW_DIR.glob("batch_*.json"))
    if not json_files:
        return 0, 0

    for jf in json_files:
        data = json.loads(jf.read_text(encoding="utf-8"))
        for series in data.get("Results", {}).get("series", []):
            sid = series["seriesID"]
            if sid not in series_seen:
                parts = parse_series_id(sid)
                conn.execute(
                    "INSERT OR IGNORE INTO series_meta VALUES (?,?,?,?,?,?,?,?)",
                    (sid, parts["seasonal"], parts["industry_code"], parts["state_code"],
                     parts["area_code"], parts["sizeclass_code"], parts["dataelement_code"],
                     parts["ratelevel_code"]),
                )
                series_seen.add(sid)

            for obs in series.get("data", []):
                val_str = obs.get("value", "").strip()
                val = float(val_str) if val_str not in ("", "-") else None
                fn = footnote_text(obs.get("footnotes", []))
                conn.execute(
                    "INSERT INTO raw_jolts VALUES (?,?,?,?,?,?)",
                    (sid, int(obs["year"]), obs["period"], val, fn, jf.name),
                )
                rows_loaded += 1

    conn.commit()
    return rows_loaded, len(series_seen)


def load_flat_file(conn):
    """Load from raw/flat_file_filtered.tsv if API batches are absent."""
    flat = RAW_DIR / "flat_file_filtered.tsv"
    if not flat.exists():
        raise FileNotFoundError(f"Neither batch JSON files nor {flat} found in raw/. Run 00_pull.py first.")

    rows_loaded = 0
    series_seen = set()

    with flat.open("r", encoding="utf-8") as fh:
        header = fh.readline()  # series_id year period value footnote_codes
        for line in fh:
            parts = line.rstrip("\n").split("\t")
            if len(parts) < 4:
                continue
            sid, year_str, period, val_str = parts[0], parts[1], parts[2], parts[3]
            fn = parts[4].strip() if len(parts) > 4 else ""
            val = float(val_str.strip()) if val_str.strip() not in ("", "-") else None

            if sid not in series_seen:
                meta = parse_series_id(sid)
                conn.execute(
                    "INSERT OR IGNORE INTO series_meta VALUES (?,?,?,?,?,?,?,?)",
                    (sid, meta["seasonal"], meta["industry_code"], meta["state_code"],
                     meta["area_code"], meta["sizeclass_code"], meta["dataelement_code"],
                     meta["ratelevel_code"]),
                )
                series_seen.add(sid)

            conn.execute(
                "INSERT INTO raw_jolts VALUES (?,?,?,?,?,?)",
                (sid, int(year_str), period, val, fn, "flat_file_filtered.tsv"),
            )
            rows_loaded += 1

    conn.commit()
    return rows_loaded, len(series_seen)


def main():
    if DB_PATH.exists():
        DB_PATH.unlink()
        print(f"Removed existing {DB_PATH}")

    conn = sqlite3.connect(DB_PATH)
    create_schema(conn)

    json_files = list(RAW_DIR.glob("batch_*.json"))
    if json_files:
        print(f"Loading {len(json_files)} JSON batch files...")
        rows, n_series = load_json_batches(conn)
    else:
        print("No JSON batches found, trying flat file...")
        rows, n_series = load_flat_file(conn)

    cur = conn.execute("SELECT COUNT(*) FROM raw_jolts")
    db_count = cur.fetchone()[0]

    print()
    print(f"Series loaded into series_meta: {n_series}")
    print(f"Rows inserted:                  {rows:,}")
    print(f"Rows confirmed in raw_jolts:    {db_count:,}")

    # Quick sanity check - show row counts by data element
    print()
    print("Rows by dataelement_code:")
    for row in conn.execute(
        "SELECT sm.dataelement_code, COUNT(*) "
        "FROM raw_jolts r JOIN series_meta sm ON r.series_id = sm.series_id "
        "GROUP BY sm.dataelement_code ORDER BY sm.dataelement_code"
    ):
        print(f"  {row[0]}  {row[1]:>8,}")

    conn.close()
    print(f"\nDatabase saved to {DB_PATH}")


if __name__ == "__main__":
    main()
