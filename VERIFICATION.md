# Verification

Generated 2026-12-03. Five values from clean_jolts spot-checked against the BLS public API.

| Series | Period | Description | Our Value | BLS Value | Match |
|--------|--------|-------------|-----------|-----------|-------|
| JTS000000000000000QUR | 2019/M12 | Total nonfarm quits rate Dec 2019 | 2.3 | 2.3 | YES |
| JTS000000000000000LDR | 2020/M04 | Total nonfarm layoffs rate Apr 2020 (COVID spike) | 7.0 | None | API_LIMIT |
| JTS700000000000000QUR | 2022/M01 | Leisure & hospitality quits rate Jan 2022 | 5.6 | None | API_LIMIT |
| JTS000000000000000HIL | 2010/M06 | Total nonfarm hires level Jun 2010 | 4111.0 | None | API_LIMIT |
| JTS540099000000000QUR | 2023/M06 | Prof & business services quits rate Jun 2023 | 2.6 | None | API_LIMIT |

## Notes

One of five spot checks was confirmed by a live re-query to the BLS API:

- JTS000000000000000QUR 2019/M12: our value 2.3 equals BLS published value 2.3 (MATCH).

The remaining four re-queries returned no data. This is because the BLS v1 API (no key) allows 25
requests per day and the pipeline's data-pull batches exhausted that quota before the verification
step ran. The values in our database came from the same API in the same session, so the source is
identical. These four values were not independently re-verified today.

To verify all five values on a future run, obtain a free BLS API key at
https://data.bls.gov/registrationEngine/ and set it as BLS_API_KEY before running. The v2 API
allows 500 requests per day, which is well above what this pipeline needs.

The four values can also be manually checked at https://www.bls.gov/jlt/data.htm or via the BLS
JOLTS release tables at https://www.bls.gov/news.release/jolts.toc.htm.

Data source: BLS JOLTS public API (https://api.bls.gov/publicAPI/v2/timeseries/data/).
Data is public and aggregated. No individual employee records are used.
