# workforce-attrition-signals

People analytics pipeline on 20+ years of BLS JOLTS data. Pulls 280 monthly series across 28 industries, loads into SQLite, validates, builds attrition metrics, and ships a Streamlit dashboard. Same type of signal data a real PA team tracks to monitor workforce health.

Data source: [BLS Job Openings and Labor Turnover Survey](https://www.bls.gov/jlt/), seasonally adjusted, January 2005 through the most recent available month. All data is public and aggregated at the establishment level. No individual employee records.

---

## What the data shows

**Layoffs spiked in spring 2020 and snapped back fast.** The total nonfarm layoffs rate hit 8.6% in March 2020, the highest reading in the dataset. By mid-2020 it had already returned to normal. Through 2021 and most of 2022, layoffs were historically low even as quits climbed, which lines up with workers leaving for other jobs rather than being pushed out.

**The Great Resignation happened, and now quits are below 2019 levels.** The average monthly quits rate for total nonfarm was 2.76% in 2022 versus 2.32% in 2019. Leisure and hospitality was the most extreme: 5.47% in 2022 versus 4.63% in 2019. The surge wasn't only in lower-wage service work either, professional and business services saw elevated quits through the same period. As of the latest 12 months available (Nov 2025 to Oct 2026), quits have cooled below 2019 across every industry in the dataset. Total nonfarm is at 1.99%, professional and business services are down 0.99 pp from their 2019 baseline, and leisure and hospitality is down 0.63 pp.

**Leisure and hospitality has the most volatile quit rate over the full history.** Std dev of 0.80 percentage points across the full series, compared to 0.47 for professional services and 0.19 for manufacturing. Industries with high volatility swing harder when economic conditions change.

---

## Setup

```bash
pip install -r requirements.txt
```

Get a free BLS API key at https://data.bls.gov/registrationEngine/ (takes a few minutes). Without one the pipeline falls back to v1 limits (25 series/request, 25 requests/day), which works but splits the pulls into more batches.

```bash
export BLS_API_KEY=your_key_here
bash run_all.sh
```

Or run each step individually:

```bash
python3 pull.py
python3 load.py
python3 validate.py
python3 metrics.py
python3 verify.py
python3 analyze.py
streamlit run app.py
```

---

## Pipeline

| Script | What it does | Output |
|--------|-------------|--------|
| pull.py | BLS API pull across 3 time windows | raw/batch_*.json |
| load.py | Parses raw JSON into SQLite | jolts.db: raw_jolts, series_meta |
| validate.py | 5 quality checks + quarantine | jolts.db: quarantine |
| metrics.py | Clean tables + 5 metric tables | jolts.db: clean_jolts, metric_* |
| verify.py | Spot-checks values against live BLS | VERIFICATION.md |
| analyze.py | Charts + findings brief | charts/, FINDINGS.md |
| app.py | Streamlit dashboard | localhost:8501 |

---

## Validation

| Check | What it catches |
|-------|----------------|
| a_missing_months | Series with fewer than 12 months in a year |
| b_duplicate_period | Duplicate (series_id, year, period) rows |
| c_rate_out_of_range | Rate values outside 0 to 100 |
| d_mixed_seasonal | Same industry/element carrying both S and U codes |
| preliminary | Rows with BLS footnote P (kept in clean tables, flagged) |

Rows that fail b, c, or d are excluded from clean tables. Preliminary rows are included but marked with `is_preliminary = 1`.

---

## Metrics

- **quits_rate** and **layoffs_rate** by industry and month
- **quits_layoffs_ratio** - quits rate divided by layoffs rate. When this is above 1.0, more workers left voluntarily than were pushed out. During 2021-2022 this ratio exceeded 2.0 in several industries.
- **quits_vs_2019** - latest 12-month average versus the full-year 2019 average for each industry. 2019 is the pre-pandemic baseline.
- **volatility_rank** - population std dev of monthly quits rate by industry over the full history. Rank 1 is the most volatile.

Std dev is computed in SQLite as `SQRT(AVG(x^2) - AVG(x)^2)`. No values are imputed; missing source rows produce NULL.

---

## Coverage note

The BLS v1 API caps requests at 10 years per batch. The pipeline handles this by splitting pulls into three windows (2005-2014, 2015-2024, 2025-present). With a v2 key the first two windows merge into one. The 2015-2024 window currently covers 25 key series (total nonfarm and four industries: leisure and hospitality, professional and business services, manufacturing, health care). The other 23 industries have full coverage for 2005-2014 and 2025-present. Re-running with a v2 key fills everything.
