"""
Five checks on raw_jolts: missing months, duplicate periods, out-of-range rates,
mixed seasonal codes, and preliminary footnotes. Bad rows go to quarantine;
preliminary rows are quarantine-logged but kept in clean_jolts with is_preliminary=1.
"""

import sqlite3
from pathlib import Path

DB_PATH = Path("jolts.db")

EXPECTED_MONTHS_PER_YEAR = 12  # M01-M12; M13 annual averages excluded from count


def setup(conn):
    conn.executescript("""
        DROP TABLE IF EXISTS quarantine;
        CREATE TABLE quarantine (
            series_id      TEXT,
            year           INTEGER,
            period         TEXT,
            value          REAL,
            footnote_codes TEXT,
            check_name     TEXT,
            reason         TEXT
        );
    """)
    conn.commit()


def check_a_missing_months(conn):
    """Flag series that are missing at least one calendar month in a year they otherwise have data."""
    # Build expected coverage: for each (series_id, year) find how many M01-M12 rows exist
    cur = conn.execute("""
        SELECT series_id, year, COUNT(*) AS n_months
        FROM raw_jolts
        WHERE period LIKE 'M%' AND period != 'M13'
        GROUP BY series_id, year
        HAVING n_months < ?
    """, (EXPECTED_MONTHS_PER_YEAR,))
    gaps = cur.fetchall()

    # Quarantine: insert a placeholder row (no specific observation, so we log at year level)
    flagged = 0
    for sid, year, n in gaps:
        # Insert one quarantine row per (series, year) gap
        conn.execute(
            "INSERT INTO quarantine(series_id, year, period, check_name, reason) "
            "VALUES (?,?,?,?,?)",
            (sid, year, "YEAR_SUMMARY", "missing_months",
             f"only {n} of {EXPECTED_MONTHS_PER_YEAR} months present"),
        )
        flagged += 1

    conn.commit()
    return flagged


def check_b_duplicates(conn):
    """Flag duplicate (series_id, year, period) rows."""
    cur = conn.execute("""
        SELECT r.series_id, r.year, r.period, r.value, r.footnote_codes
        FROM raw_jolts r
        INNER JOIN (
            SELECT series_id, year, period
            FROM raw_jolts
            GROUP BY series_id, year, period
            HAVING COUNT(*) > 1
        ) dup ON r.series_id = dup.series_id AND r.year = dup.year AND r.period = dup.period
    """)
    rows = cur.fetchall()

    for sid, year, period, val, fn in rows:
        conn.execute(
            "INSERT INTO quarantine VALUES (?,?,?,?,?,?,?)",
            (sid, year, period, val, fn, "duplicate_period",
             "duplicate (series_id, year, period)"),
        )

    conn.commit()
    return len(rows)


def check_c_rate_out_of_range(conn):
    """Flag rate rows with value outside 0-100."""
    cur = conn.execute("""
        SELECT r.series_id, r.year, r.period, r.value, r.footnote_codes
        FROM raw_jolts r
        JOIN series_meta sm ON r.series_id = sm.series_id
        WHERE sm.ratelevel_code = 'R'
          AND r.value IS NOT NULL
          AND (r.value < 0 OR r.value > 100)
    """)
    rows = cur.fetchall()

    for sid, year, period, val, fn in rows:
        conn.execute(
            "INSERT INTO quarantine VALUES (?,?,?,?,?,?,?)",
            (sid, year, period, val, fn, "rate_out_of_range",
             f"rate value {val} is outside [0, 100]"),
        )

    conn.commit()
    return len(rows)


def check_d_mixed_seasonal(conn):
    """Flag series IDs in raw_jolts that have both S and U seasonal codes - should not exist."""
    cur = conn.execute("""
        SELECT sm.industry_code, sm.dataelement_code, sm.ratelevel_code,
               GROUP_CONCAT(DISTINCT sm.seasonal) AS seasonal_codes
        FROM series_meta sm
        GROUP BY sm.industry_code, sm.dataelement_code, sm.ratelevel_code
        HAVING COUNT(DISTINCT sm.seasonal) > 1
    """)
    rows = cur.fetchall()

    # Insert a marker row per conflict group (not per observation)
    for ind, elem, rl, seas in rows:
        conn.execute(
            "INSERT INTO quarantine(series_id, check_name, reason) VALUES (?,?,?)",
            (f"IND={ind}_ELEM={elem}_RL={rl}", "mixed_seasonal",
             f"seasonal codes {seas} in same industry/element/ratelevel"),
        )

    conn.commit()
    return len(rows)


def check_e_preliminary(conn):
    """Flag rows with footnote code P (preliminary). These are kept in clean tables but marked."""
    cur = conn.execute("""
        SELECT series_id, year, period, value, footnote_codes
        FROM raw_jolts
        WHERE footnote_codes LIKE '%P%'
    """)
    rows = cur.fetchall()

    for sid, year, period, val, fn in rows:
        conn.execute(
            "INSERT INTO quarantine VALUES (?,?,?,?,?,?,?)",
            (sid, year, period, val, fn, "preliminary",
             "latest estimate, subject to revision (kept in clean tables)"),
        )

    conn.commit()
    return len(rows)


def print_summary(counts):
    print()
    print("Validation summary")
    print("-" * 50)
    header = f"{'Check':<25}  {'Flagged':>10}"
    print(header)
    print("-" * 50)
    for name, n in counts.items():
        note = ""
        if name == "preliminary":
            note = "  (kept in clean)"
        if name == "missing_months":
            note = "  (year-level gaps)"
        print(f"  {name:<23}  {n:>10,}{note}")
    print("-" * 50)
    total_quarantined = sum(
        v for k, v in counts.items() if k not in ("preliminary",)
    )
    print(f"  {'Rows quarantined (excl preliminary)':<23}  {total_quarantined:>10,}")
    print()


def main():
    conn = sqlite3.connect(DB_PATH)
    setup(conn)

    total_raw = conn.execute("SELECT COUNT(*) FROM raw_jolts").fetchone()[0]
    print(f"raw_jolts rows: {total_raw:,}")
    print()
    print("Running checks...")

    counts = {}
    counts["a_missing_months"]    = check_a_missing_months(conn)
    counts["b_duplicate_period"]  = check_b_duplicates(conn)
    counts["c_rate_out_of_range"] = check_c_rate_out_of_range(conn)
    counts["d_mixed_seasonal"]    = check_d_mixed_seasonal(conn)
    counts["preliminary"]         = check_e_preliminary(conn)

    for name, n in counts.items():
        status = "FLAGGED" if n > 0 else "clean"
        print(f"  check {name}: {n} rows flagged  [{status}]")

    print_summary(counts)

    quarantine_total = conn.execute("SELECT COUNT(*) FROM quarantine").fetchone()[0]
    print(f"Total rows in quarantine table: {quarantine_total:,}")
    print("(preliminary rows are quarantine-logged but will be included in clean tables)")

    conn.close()


if __name__ == "__main__":
    main()
