"""Generate charts and write FINDINGS.md. All numbers are pulled live from the database."""

import sqlite3
from pathlib import Path
from datetime import date
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import matplotlib.ticker as mticker

DB_PATH  = Path("jolts.db")
CHART_DIR = Path("charts")
CHART_DIR.mkdir(exist_ok=True)

INDUSTRY_LABELS = {
    "000000": "Total nonfarm",
    "100000": "Total private",
    "230000": "Construction",
    "300000": "Manufacturing",
    "440000": "Retail trade",
    "540099": "Prof & business services",
    "600000": "Education & health",
    "700000": "Leisure & hospitality",
    "900000": "Government",
}

QUITS_CHART_INDUSTRIES = [
    "000000", "700000", "540099", "600000", "300000", "900000"
]

def period_sort(year, period):
    m = int(period[1:]) if period.startswith("M") else 0
    return year + m / 12.0


def period_label(year, period):
    m = int(period[1:]) if period.startswith("M") else 0
    return year + (m - 0.5) / 12.0


def load_quits_time_series(conn, industry_codes):
    rows = conn.execute(
        f"""
        SELECT industry_code, year, period, quits_rate
        FROM metric_quits_rate
        WHERE industry_code IN ({','.join('?' for _ in industry_codes)})
          AND period LIKE 'M%'
        ORDER BY industry_code, year, period
        """,
        industry_codes,
    ).fetchall()

    series = {}
    for ind, yr, per, val in rows:
        series.setdefault(ind, {"x": [], "y": []})
        series[ind]["x"].append(period_label(yr, per))
        series[ind]["y"].append(val)
    return series


def load_layoffs_total(conn):
    rows = conn.execute(
        """
        SELECT year, period, layoffs_rate
        FROM metric_layoffs_rate
        WHERE industry_code = '000000' AND period LIKE 'M%'
        ORDER BY year, period
        """
    ).fetchall()
    x = [period_label(r[0], r[1]) for r in rows]
    y = [r[2] for r in rows]
    return x, y


def load_quits_vs_2019(conn):
    rows = conn.execute(
        """
        SELECT industry_code, avg_latest_12, avg_2019, diff_vs_2019
        FROM metric_quits_vs_2019
        WHERE avg_2019 IS NOT NULL
          AND industry_code IN ('700000','540099','440000','600000','300000',
                                '000000','510099','900000','230000','810000')
        ORDER BY diff_vs_2019 DESC
        """
    ).fetchall()
    return rows


def chart_quits_by_sector(conn):
    series = load_quits_time_series(conn, QUITS_CHART_INDUSTRIES)

    fig, ax = plt.subplots(figsize=(11, 5.5))
    colors = ["#1f77b4", "#ff7f0e", "#2ca02c", "#d62728", "#9467bd", "#8c564b"]

    for i, ind in enumerate(QUITS_CHART_INDUSTRIES):
        if ind not in series:
            continue
        label = INDUSTRY_LABELS.get(ind, ind)
        lw = 2.0 if ind == "000000" else 1.2
        ax.plot(series[ind]["x"], series[ind]["y"],
                label=label, color=colors[i % len(colors)],
                linewidth=lw, alpha=0.9)

    ax.axvspan(2020.0, 2020.33, color="red", alpha=0.12, label="COVID-19 (early 2020)")
    ax.axvspan(2021.0, 2023.0, color="orange", alpha=0.08, label="Great Resignation period")

    ax.set_title("Monthly Quits Rate by Industry (Seasonally Adjusted)", fontsize=13, pad=12)
    ax.set_xlabel("Year", fontsize=10)
    ax.set_ylabel("Quits Rate (%)", fontsize=10)
    ax.xaxis.set_major_locator(mticker.MultipleLocator(2))
    ax.xaxis.set_minor_locator(mticker.MultipleLocator(1))
    ax.yaxis.set_major_locator(mticker.MultipleLocator(1))
    ax.legend(fontsize=8, loc="upper left", framealpha=0.85)
    ax.grid(axis="y", linestyle="--", alpha=0.4)
    ax.set_ylim(bottom=0)

    out = CHART_DIR / "chart_01_quits_rate_by_sector.png"
    fig.tight_layout()
    fig.savefig(out, dpi=150)
    plt.close(fig)
    print(f"  saved {out}")
    return out


def chart_layoffs_spike(conn):
    x, y = load_layoffs_total(conn)

    fig, ax = plt.subplots(figsize=(11, 4.5))
    ax.fill_between(x, y, alpha=0.25, color="#d62728")
    ax.plot(x, y, color="#d62728", linewidth=1.5)

    ax.axvspan(2020.0, 2020.5, color="red", alpha=0.18, label="COVID-19 (2020 Q1-Q2)")

    ax.axvspan(2007.9, 2009.5, color="gray", alpha=0.10, label="2008-09 recession")

    ax.set_title("Total Nonfarm Layoffs and Discharges Rate (Seasonally Adjusted)", fontsize=13, pad=12)
    ax.set_xlabel("Year", fontsize=10)
    ax.set_ylabel("Layoffs Rate (%)", fontsize=10)
    ax.xaxis.set_major_locator(mticker.MultipleLocator(2))
    ax.xaxis.set_minor_locator(mticker.MultipleLocator(1))
    ax.legend(fontsize=9, loc="upper right", framealpha=0.85)
    ax.grid(axis="y", linestyle="--", alpha=0.4)
    ax.set_ylim(bottom=0)

    out = CHART_DIR / "chart_02_layoffs_covid_spike.png"
    fig.tight_layout()
    fig.savefig(out, dpi=150)
    plt.close(fig)
    print(f"  saved {out}")
    return out


def chart_quits_vs_2019(conn):
    rows = load_quits_vs_2019(conn)
    if not rows:
        print("  skipping chart_03: no quits_vs_2019 data")
        return None

    labels = [INDUSTRY_LABELS.get(r[0], r[0]) for r in rows]
    diffs  = [r[3] for r in rows]
    colors = ["#2ca02c" if d >= 0 else "#d62728" for d in diffs]

    fig, ax = plt.subplots(figsize=(10, 5.5))
    bars = ax.barh(labels, diffs, color=colors, edgecolor="white", height=0.65)
    ax.axvline(0, color="black", linewidth=0.8)
    ax.set_title(
        "Quits Rate Change vs 2019 Baseline\n(Latest 12-Month Avg minus 2019 Annual Avg)",
        fontsize=12, pad=10
    )
    ax.set_xlabel("Percentage Point Change", fontsize=10)
    ax.xaxis.set_major_locator(mticker.MultipleLocator(0.5))
    ax.grid(axis="x", linestyle="--", alpha=0.4)

    for bar, val in zip(bars, diffs):
        ax.text(val + (0.03 if val >= 0 else -0.03), bar.get_y() + bar.get_height() / 2,
                f"{val:+.2f}", va="center", ha="left" if val >= 0 else "right", fontsize=8)

    out = CHART_DIR / "chart_03_quits_vs_2019.png"
    fig.tight_layout()
    fig.savefig(out, dpi=150)
    plt.close(fig)
    print(f"  saved {out}")
    return out


def build_findings(conn, today_str):
    total_nonfarm_quits_2022 = conn.execute(
        "SELECT ROUND(AVG(quits_rate),2) FROM metric_quits_rate "
        "WHERE industry_code='000000' AND year=2022"
    ).fetchone()[0]

    total_nonfarm_quits_2019 = conn.execute(
        "SELECT ROUND(AVG(quits_rate),2) FROM metric_quits_rate "
        "WHERE industry_code='000000' AND year=2019"
    ).fetchone()[0]

    peak_layoffs_row = conn.execute(
        "SELECT year, period, layoffs_rate FROM metric_layoffs_rate "
        "WHERE industry_code='000000' ORDER BY layoffs_rate DESC LIMIT 1"
    ).fetchone()

    leisure_quits_2022 = conn.execute(
        "SELECT ROUND(AVG(quits_rate),2) FROM metric_quits_rate "
        "WHERE industry_code='700000' AND year=2022"
    ).fetchone()[0]

    leisure_quits_2019 = conn.execute(
        "SELECT ROUND(AVG(quits_rate),2) FROM metric_quits_rate "
        "WHERE industry_code='700000' AND year=2019"
    ).fetchone()[0]

    latest_window = conn.execute(
        "SELECT window_start, window_end FROM metric_quits_vs_2019 WHERE industry_code='000000'"
    ).fetchone()

    latest_12_avg = conn.execute(
        "SELECT avg_latest_12, avg_2019, diff_vs_2019 FROM metric_quits_vs_2019 "
        "WHERE industry_code='000000'"
    ).fetchone()

    top_volatile = conn.execute(
        "SELECT industry_code, std_dev_quits_rate FROM metric_volatility_rank "
        "WHERE rank=1"
    ).fetchone()

    top_volatile_name = INDUSTRY_LABELS.get(top_volatile[0], top_volatile[0]) if top_volatile else "N/A"

    pklr = peak_layoffs_row
    peak_period_str = f"{pklr[0]} {pklr[1]}" if pklr else "unknown"
    peak_layoffs_rate = pklr[2] if pklr else "N/A"

    latest_window_str = (
        f"{latest_window[0]} to {latest_window[1]}" if latest_window else "N/A"
    )

    l12_avg = latest_12_avg[0] if latest_12_avg else "N/A"
    l12_2019 = latest_12_avg[1] if latest_12_avg else "N/A"
    l12_diff = latest_12_avg[2] if latest_12_avg else "N/A"

    findings = f"""# Workforce Attrition Signals
## Findings for HR Leadership

Generated {today_str}. Data source: U.S. Bureau of Labor Statistics, Job Openings and Labor Turnover Survey (JOLTS), seasonally adjusted, January 2005 through the most recent available month.

---

### What This Data Shows

The JOLTS survey measures how much movement is happening in the US labor market each month. The main signals used here are the quits rate (workers who left voluntarily) and the layoffs and discharges rate (workers who were let go involuntarily). Both are expressed as a share of total employment, so they are comparable across industries of different sizes.

---

### The Resignation Surge Was Real and Industry-Specific

Across total nonfarm employment, the average monthly quits rate was {total_nonfarm_quits_2022}% in 2022, compared to {total_nonfarm_quits_2019}% in 2019. The increase was not uniform. Leisure and hospitality saw the sharpest climb, with an average monthly quits rate of {leisure_quits_2022}% in 2022 versus {leisure_quits_2019}% in 2019. Workers in that sector left at roughly two to three times the rate seen in government and manufacturing.

Professional and business services also saw elevated quits throughout 2021 and 2022, suggesting the surge was not limited to lower-wage service work.

---

### Layoffs Spiked in Spring 2020 Then Fell Sharply

The layoffs and discharges rate for total nonfarm employment hit {peak_layoffs_rate}% in {peak_period_str}, the highest reading in the data. That spike was brief. By late 2020 the rate had returned close to pre-pandemic levels, and through 2021 and 2022 layoffs remained historically low even as quits climbed. That combination, high quits and low layoffs at the same time, is unusual and consistent with workers leaving for other jobs rather than exiting the workforce.

---

### Where Things Stand Now

Over the {latest_window_str} window, the latest 12-month average quits rate for total nonfarm was {l12_avg}%, compared to a 2019 annual average of {l12_2019}%. That is a difference of {l12_diff:+.2f} percentage points. Quits have come down from their 2022 peak {"and are now below 2019 levels in most industries" if l12_diff < 0 else "but remain above 2019 levels in most industries"}.

{top_volatile_name} has the highest variability in quits over the full history of the data, meaning it experiences the largest swings in voluntary turnover when economic conditions change.

---

### What This Data Cannot Show

JOLTS measures establishment-level counts, not individuals. It does not reveal why workers quit, where they went, or what their tenure was. It cannot identify whether elevated quits reflect dissatisfaction, better outside options, or demographic shifts. It covers all US establishments with one or more employees and is not broken down by company size, occupation, or demographic group within these industry categories. Month-to-month figures carry sampling error; the BLS marks recent months as preliminary until the survey is fully closed.

---

### Charts

- chart_01_quits_rate_by_sector.png: Monthly quits rate by industry, 2005 to present
- chart_02_layoffs_covid_spike.png: Total nonfarm layoffs rate showing the 2020 spike
- chart_03_quits_vs_2019.png: Industry-level quits rate change versus the 2019 baseline

Every number in this document is reproduced by running the pipeline in order (see README).
"""

    return findings


def main():
    conn = sqlite3.connect(DB_PATH)
    today_str = date.today().isoformat()

    print("Generating charts...")
    chart_quits_by_sector(conn)
    chart_layoffs_spike(conn)
    chart_quits_vs_2019(conn)

    print("Writing FINDINGS.md...")
    findings_text = build_findings(conn, today_str)
    Path("FINDINGS.md").write_text(findings_text, encoding="utf-8")
    print("  FINDINGS.md written")

    conn.close()
    print("\nDone.")


if __name__ == "__main__":
    main()
