# Official CPI series

This folder holds the official CPI (Base: 2024 = 100) All India index for the item Airfare (07.3.3.1.2.01), shown on the Method page. `cpi2024_airfare_all_india.json` and `cpi2024_airfare_all_india.csv` are saved unchanged by `python fetch_cpi_official.py`; see `SOURCE.md` for the source and terms. Other files placed here are not tracked.

- The reader takes one `.csv` or `.xlsx` file (macro-enabled `.xlsm` workbooks are not read), up to 5 MB, with columns `year`, `month` (name or number), `sector`, `index` and `inflation`. Notes and the JSON are not read.
- Only sector `Combined` forms the series; the Method table also shows Rural and Urban.
- Run `python export_snapshot.py` (or the pipeline) to refresh the published snapshot.

The series is shown alone. AIRIX's figures are demonstration data, so the two are not compared as levels.
