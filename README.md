# RowWitness

Compare two CSV snapshots by primary key before switching databases. Equal row counts can hide deletions, inserts and corrupted values. RowWitness reports how many rows changed and which columns differ without printing customer values.

## Try a migration

Python 3.9+ with the standard SQLite module is sufficient.

```sh
python3 witness.py old.csv new.csv --key id
```

Both [source](old.csv) and [destination](new.csv) have three rows. One amount changed by a factor of 100, one record disappeared and a new record replaced it. The [report](report.json) catches all three and the command exits with 1. Comparing a file with itself exits with 0. Invalid input or a storage failure exits with 2.

## How it works

A temporary SQLite table indexes keyed fingerprints of each source key and shared cell. A second table enforces uniqueness on the destination. Matching rows are consumed as the destination streams in. Remaining source keys count as deletions. A fresh random key per run prevents stable fingerprints across reports. SQLite uses an 8 MiB page cache target and may spill to disk. Budget temporary space for both indexes and 32 bytes per shared cell plus overhead.

Reports reveal schema names and aggregate counts. Use trusted column headings. Source files remain on disk. This tool does not encrypt those files. Input must be UTF-8 CSV with unique nonempty headers and unique nonblank keys. Values compare as exact strings, including whitespace and leading zeros. Column order and row order are ignored. Added and removed columns are reported separately from shared-cell changes.

Run `python3 -m unittest` for the regression suite.

## Offline visual report

Run `python3 witness.py old.csv new.csv --key id --html > review.html` and open the file in a browser. The report uses no external resources. Exit codes are unchanged. Treat labels in the report as private.

## Community

[Join the Discord](https://discord.gg/yzRuSd8bgT) for setup help, troubleshooting and ideas. Mention **RowWitness** in **#app-support**. Use GitHub Issues for reproducible bugs and report security concerns privately.
