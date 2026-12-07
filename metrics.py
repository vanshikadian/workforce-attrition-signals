"""Build clean_jolts and five metric tables from validated JOLTS data. Missing source rows produce NULL."""

import sqlite3
from pathlib import Path

DB_PATH = Path("jolts.db")

INDUSTRY_NAMES = {
    "000000": "Total nonfarm",
    "100000": "Total private",
    "110099": "Mining and logging",
    "230000": "Construction",
    "300000": "Manufacturing",
    "320000": "Durable goods",
    "340000": "Nondurable goods",
    "400000": "Trade, transportation, and utilities",
    "420000": "Wholesale trade",
    "440000": "Retail trade",
    "480099": "Transportation, warehousing, and utilities",
    "510000": "Information",
    "510099": "Financial activities",
    "520000": "Finance and insurance",
    "530000": "Real estate and rental and leasing",
    "540099": "Professional and business services",
    "600000": "Private education and health services",
    "610000": "Private educational services",
    "620000": "Health care and social assistance",
    "700000": "Leisure and hospitality",
    "710000": "Arts, entertainment, and recreation",
    "720000": "Accommodation and food services",
    "810000": "Other services",
    "900000": "Government",
    "910000": "Federal",
    "920000": "State and local",
    "923000": "State and local govt education",
    "929000": "State and local govt excl education",
}


def build_clean_tables(conn):
    """
    Build clean_jolts from raw_jolts excluding true-quarantine rows.
    Preliminary rows are included but marked with is_preliminary = 1.
    Annual averages (M13) are excluded.
    """
    # Rows quarantined for real quality problems (not preliminary)
    bad_checks = ("b_duplicate_period", "c_rate_out_of_range", "d_mixed_seasonal")
    placeholders = ",".join("?" for _ in bad_checks)

    conn.executescript(f"""
        DROP TABLE IF EXISTS clean_jolts;
        CREATE TABLE clean_jolts (
            series_id        TEXT NOT NULL,
            year             INTEGER NOT NULL,
            period           TEXT NOT NULL,
            value            REAL,
            footnote_codes   TEXT,
            is_preliminary   INTEGER NOT NULL DEFAULT 0,
            seasonal         TEXT,
            industry_code    TEXT,
            dataelement_code TEXT,
            ratelevel_code   TEXT
        );
    """)

    conn.execute(f"""
        INSERT INTO clean_jolts
        SELECT
            r.series_id,
            r.year,
            r.period,
            r.value,
            r.footnote_codes,
            CASE WHEN r.footnote_codes LIKE '%P%' THEN 1 ELSE 0 END AS is_preliminary,
            sm.seasonal,
            sm.industry_code,
            sm.dataelement_code,
            sm.ratelevel_code
        FROM raw_jolts r
        JOIN series_meta sm ON r.series_id = sm.series_id
        WHERE r.period != 'M13'
          AND NOT EXISTS (
              SELECT 1 FROM quarantine q
              WHERE q.series_id = r.series_id
                AND q.year = r.year
                AND q.period = r.period
                AND q.check_name IN ({placeholders})
          )
    """, bad_checks)

    conn.commit()
    n = conn.execute("SELECT COUNT(*) FROM clean_jolts").fetchone()[0]
    return n


def metric_a_quits_rate(conn):
    """Quits rate by industry and month."""
    conn.executescript("""
        DROP TABLE IF EXISTS metric_quits_rate;
        CREATE TABLE metric_quits_rate AS
        SELECT
            c.industry_code,
            c.year,
            c.period,
            c.value AS quits_rate,
            c.is_preliminary
        FROM clean_jolts c
        WHERE c.dataelement_code = 'QU'
          AND c.ratelevel_code = 'R'
          AND c.value IS NOT NULL
        ORDER BY c.industry_code, c.year, c.period;
    """)
    n = conn.execute("SELECT COUNT(*) FROM metric_quits_rate").fetchone()[0]
    return n


def metric_b_layoffs_rate(conn):
    """Layoffs and discharges rate by industry and month."""
    conn.executescript("""
        DROP TABLE IF EXISTS metric_layoffs_rate;
        CREATE TABLE metric_layoffs_rate AS
        SELECT
            c.industry_code,
            c.year,
            c.period,
            c.value AS layoffs_rate,
            c.is_preliminary
        FROM clean_jolts c
        WHERE c.dataelement_code = 'LD'
          AND c.ratelevel_code = 'R'
          AND c.value IS NOT NULL
        ORDER BY c.industry_code, c.year, c.period;
    """)
    n = conn.execute("SELECT COUNT(*) FROM metric_layoffs_rate").fetchone()[0]
    return n


def metric_c_quits_layoffs_ratio(conn):
    """
    Quits-to-layoffs ratio by industry and month.
    A ratio above 1.0 means more workers left voluntarily than were let go.
    NULL when layoffs_rate is 0 or missing.
    """
    conn.executescript("""
        DROP TABLE IF EXISTS metric_quits_layoffs_ratio;
        CREATE TABLE metric_quits_layoffs_ratio AS
        SELECT
            q.industry_code,
            q.year,
            q.period,
            q.quits_rate,
            l.layoffs_rate,
            CASE
                WHEN l.layoffs_rate IS NULL OR l.layoffs_rate = 0 THEN NULL
                ELSE ROUND(q.quits_rate / l.layoffs_rate, 3)
            END AS ratio
        FROM metric_quits_rate q
        JOIN metric_layoffs_rate l
          ON q.industry_code = l.industry_code
          AND q.year = l.year
          AND q.period = l.period
        ORDER BY q.industry_code, q.year, q.period;
    """)
    n = conn.execute("SELECT COUNT(*) FROM metric_quits_layoffs_ratio").fetchone()[0]
    return n


def metric_d_quits_vs_2019(conn):
    """
    Latest 12-month average quits rate vs 2019 average, by industry.
    Latest 12 months = the 12 most recent months available for each industry.
    """
    conn.executescript("""
        DROP TABLE IF EXISTS metric_quits_vs_2019;
        CREATE TABLE metric_quits_vs_2019 AS
        WITH avg_2019 AS (
            SELECT
                industry_code,
                ROUND(AVG(quits_rate), 2) AS avg_2019
            FROM metric_quits_rate
            WHERE year = 2019
            GROUP BY industry_code
        ),
        latest_12 AS (
            SELECT
                q.industry_code,
                q.year,
                q.period,
                q.quits_rate,
                ROW_NUMBER() OVER (
                    PARTITION BY q.industry_code
                    ORDER BY q.year DESC, q.period DESC
                ) AS rn
            FROM metric_quits_rate q
        ),
        avg_latest AS (
            SELECT
                industry_code,
                ROUND(AVG(quits_rate), 2) AS avg_latest_12,
                MIN(year || '-' || period) AS window_start,
                MAX(year || '-' || period) AS window_end
            FROM latest_12
            WHERE rn <= 12
            GROUP BY industry_code
        )
        SELECT
            al.industry_code,
            al.avg_latest_12,
            a9.avg_2019,
            ROUND(al.avg_latest_12 - a9.avg_2019, 2) AS diff_vs_2019,
            al.window_start,
            al.window_end
        FROM avg_latest al
        LEFT JOIN avg_2019 a9 ON al.industry_code = a9.industry_code
        ORDER BY diff_vs_2019 DESC;
    """)
    n = conn.execute("SELECT COUNT(*) FROM metric_quits_vs_2019").fetchone()[0]
    return n


def metric_e_volatility_rank(conn):
    """Standard deviation of monthly quits rate by industry over full history."""
    conn.executescript("""
        DROP TABLE IF EXISTS metric_volatility_rank;
        CREATE TABLE metric_volatility_rank AS
        SELECT
            industry_code,
            COUNT(*) AS n_months,
            ROUND(AVG(quits_rate), 3) AS mean_quits_rate,
            ROUND(
                SQRT(AVG(quits_rate * quits_rate) - AVG(quits_rate) * AVG(quits_rate)),
                3
            ) AS std_dev_quits_rate
        FROM metric_quits_rate
        GROUP BY industry_code
        ORDER BY std_dev_quits_rate DESC;
    """)
    # Add rank column
    rows = conn.execute(
        "SELECT industry_code, n_months, mean_quits_rate, std_dev_quits_rate "
        "FROM metric_volatility_rank ORDER BY std_dev_quits_rate DESC"
    ).fetchall()

    conn.executescript("DROP TABLE IF EXISTS metric_volatility_rank;")
    conn.execute("""
        CREATE TABLE metric_volatility_rank (
            rank             INTEGER,
            industry_code    TEXT,
            n_months         INTEGER,
            mean_quits_rate  REAL,
            std_dev_quits_rate REAL
        )
    """)
    for i, (ind, n, mean, std) in enumerate(rows, 1):
        conn.execute(
            "INSERT INTO metric_volatility_rank VALUES (?,?,?,?,?)",
            (i, ind, n, mean, std),
        )
    conn.commit()
    return len(rows)


# --- tests ---

def _run_tests(conn):
    """Small tests for each metric. Raise AssertionError if any fail."""

    # Test metric_a: every row in metric_quits_rate traces to a QU/R row in clean_jolts
    bad = conn.execute("""
        SELECT COUNT(*) FROM metric_quits_rate m
        LEFT JOIN clean_jolts c
            ON c.industry_code = m.industry_code
            AND c.year = m.year
            AND c.period = m.period
            AND c.dataelement_code = 'QU'
            AND c.ratelevel_code = 'R'
        WHERE c.value IS NULL
    """).fetchone()[0]
    assert bad == 0, f"metric_a: {bad} metric_quits_rate rows have no matching QU/R row in clean_jolts"

    # Test metric_b: no layoffs rate values should be negative
    neg = conn.execute("SELECT COUNT(*) FROM metric_layoffs_rate WHERE layoffs_rate < 0").fetchone()[0]
    assert neg == 0, f"metric_b: found {neg} negative layoffs rate values"

    # Test metric_c: ratio should be NULL when layoffs_rate is 0
    bad_ratio = conn.execute("""
        SELECT COUNT(*) FROM metric_quits_layoffs_ratio
        WHERE layoffs_rate = 0 AND ratio IS NOT NULL
    """).fetchone()[0]
    assert bad_ratio == 0, f"metric_c: {bad_ratio} rows have ratio set when layoffs_rate=0"

    # Test metric_d: diff_vs_2019 = avg_latest_12 - avg_2019
    bad_diff = conn.execute("""
        SELECT COUNT(*) FROM metric_quits_vs_2019
        WHERE avg_2019 IS NOT NULL
          AND ABS((avg_latest_12 - avg_2019) - diff_vs_2019) > 0.01
    """).fetchone()[0]
    assert bad_diff == 0, f"metric_d: {bad_diff} rows have incorrect diff_vs_2019"

    # Test metric_e: ranks are unique integers starting at 1
    n = conn.execute("SELECT COUNT(*) FROM metric_volatility_rank").fetchone()[0]
    max_rank = conn.execute("SELECT MAX(rank) FROM metric_volatility_rank").fetchone()[0]
    assert max_rank == n, f"metric_e: max rank {max_rank} != row count {n}"
    min_rank = conn.execute("SELECT MIN(rank) FROM metric_volatility_rank").fetchone()[0]
    assert min_rank == 1, f"metric_e: min rank {min_rank} != 1"

    print("All metric tests passed.")


def main():
    conn = sqlite3.connect(DB_PATH)

    print("Building clean_jolts...")
    n_clean = build_clean_tables(conn)
    print(f"  clean_jolts rows: {n_clean:,}")

    print("Building metric tables...")
    na = metric_a_quits_rate(conn)
    nb = metric_b_layoffs_rate(conn)
    nc = metric_c_quits_layoffs_ratio(conn)
    nd = metric_d_quits_vs_2019(conn)
    ne = metric_e_volatility_rank(conn)
    conn.commit()

    print(f"  a) metric_quits_rate:          {na:,} rows")
    print(f"  b) metric_layoffs_rate:         {nb:,} rows")
    print(f"  c) metric_quits_layoffs_ratio:  {nc:,} rows")
    print(f"  d) metric_quits_vs_2019:        {nd:,} rows")
    print(f"  e) metric_volatility_rank:      {ne:,} rows")

    print()
    print("Running tests...")
    _run_tests(conn)

    print()
    print("Top 5 industries by quits rate volatility (full history):")
    for row in conn.execute(
        "SELECT rank, industry_code, mean_quits_rate, std_dev_quits_rate "
        "FROM metric_volatility_rank LIMIT 5"
    ):
        name = INDUSTRY_NAMES.get(row[1], row[1])
        print(f"  #{row[0]}  {name:<45}  mean={row[2]}  std={row[3]}")

    print()
    print("Industries with biggest quits rate increase vs 2019 (top 5):")
    for row in conn.execute(
        "SELECT industry_code, avg_latest_12, avg_2019, diff_vs_2019 "
        "FROM metric_quits_vs_2019 WHERE avg_2019 IS NOT NULL LIMIT 5"
    ):
        name = INDUSTRY_NAMES.get(row[0], row[0])
        print(f"  {name:<45}  latest_12={row[1]}  2019_avg={row[2]}  diff={row[3]:+.2f}")

    conn.close()


if __name__ == "__main__":
    main()
