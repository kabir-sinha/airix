# Official CPI series

Place one file here to show the CPI 2024 all-India Airfare item index (07.3.3.1.2.01) beside the AIRIX monthly values on the Method Validation page. Files in this folder, other than this note, are not tracked.

- Format: `.csv` or `.xlsx` (macro-enabled `.xlsm` workbooks are not read), up to 5 MB.
- Columns: `month` (YYYY-MM) or `date` (any day in the month), and `value` (or `index`). An optional `source` column names the publication; otherwise the file name is shown.
- One row per month. Run `python export_snapshot.py` (or the pipeline) to refresh the published snapshot.

The values are shown as published, beside AIRIX; no error metric is computed between them.
