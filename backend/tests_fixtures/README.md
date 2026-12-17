# Test fixtures

SAMPLE DATA FOR TESTS ONLY. These files are made up to exercise the code.
They are not real filed tariffs and are not used by the published index.

- `sample_filed_tariffs.csv`: a small filed-tariff file in the schema read by
  `adapters/filed_tariffs.py`. Lines 2 to 5 are valid. Lines 6 to 10 each break
  one check (total not equal to the parts, an unparseable date, a route
  outside the basket, a non-standard booking horizon, a negative amount).
