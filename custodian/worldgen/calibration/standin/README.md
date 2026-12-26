# Calibration stand-in

Every value in `companies.csv` and `workforce.csv` is invented. Counts and salary medians are arbitrary test values, unrelated to real inputs. The declared-format file holds invented minimums and a rounding unit.

Companies have national area and the four outlet-register bands. Workforce cells use section letters or pooled activity; a pooled band requires pooled activity, and no workforce row uses no_payroll. Classification and declared format are explicit inputs. The launcher reads these files and hands their bytes to the reader.
