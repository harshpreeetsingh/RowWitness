# RowWitness

RowWitness compares two CSV snapshots by a unique key and reports inserts, deletes, changed rows, and which shared columns differ. It prints counts and column names only, so a migration check does not dump cell values into the terminal or the report.

Equal row counts can hide a deleted record replaced by a new one, or a value rewritten during export (`13` becoming `1300`). Use it before switching databases or after a transform, when you need a keyed reconciliation rather than a raw diff.

## Run

Python 3.9+ and the standard library are enough. There are no third-party runtime dependencies.

```sh
python3 witness.py old.csv new.csv --key id
```

The sample [source](old.csv) and [destination](new.csv) files each have three rows. Destination row `02` has `amount` `1300` instead of `13`, key `03` is gone, and key `04` is new. Column order differs. The command prints the same JSON as [report.json](report.json) and exits with `1`.

```json
{
  "added_columns": [],
  "removed_columns": [],
  "inserted": 1,
  "deleted": 1,
  "changed": 1,
  "unchanged": 1,
  "changed_cells": {
    "amount": 1,
    "currency": 0
  }
}
```

Comparing a file with itself exits `0`. Invalid input, unreadable paths, or a storage failure exits `2` and writes a short error to stderr.

Write an offline HTML report with:

```sh
python3 witness.py old.csv new.csv --key id --html -o review.html
```

`--html` without `-o` writes the same document to stdout. The page uses no external resources. Column names appear in the HTML, so treat that file as private if headings themselves are sensitive.

Run the tests with `python3 -m unittest test_witness.py`.

## Design

Each run draws a random 32-byte key and fingerprints cells with keyed BLAKE2b. SQLite stores those fingerprints, not the original values. A temporary on-disk database holds one table of source keys and shared-cell digests, plus a second table that rejects duplicate destination keys. Matching destination rows delete the source entry as they stream in; leftover source keys are deletions. The 8 MiB page-cache target keeps RAM bounded; SQLite may spill to disk. Budget temporary space for both indexes and 32 bytes per shared cell, plus SQLite overhead.

Fingerprints are not stable across runs, so two reports cannot be joined on hash values. Column order and row order are ignored. Added and removed columns are listed separately from shared-cell changes. The primary key is used only for matching.

Exit status is `1` when any row or shared schema change is present, including inserts, deletes, and added or removed columns.

## Input rules

- UTF-8 CSV, with an optional BOM. The CLI opens files as UTF-8 with BOM stripping.
- Unique, non-blank header names. Header text is otherwise exact, including surrounding spaces.
- Unique, non-blank keys. Keys and cell values compare as exact strings, including whitespace and leading zeros (`01` and `1` are different).
- Every data row must have the same number of fields as the header.
- Quoted newlines inside fields are allowed.

The default CSV field-size cap is raised for the process so large text or JSON cells can be compared. Memory still grows with the size of a single field.

## Limitations

- The report does not list which keys changed. That is intentional: keys are often customer identifiers.
- There is no type coercion, numeric tolerance, or Unicode normalization. `café` and `cafe` differ; so do `1` and `1.0`.
- Dialect is the default comma-separated Excel style. Semicolon-separated files are not detected.
- Source files stay on disk in plaintext. This tool does not encrypt them.
- A hash collision is possible in principle and ignored in practice at 256-bit keyed digests.
- Duplicate-key errors name the file side and row number, not the key value.

## Support

Questions: [Discord](https://discord.gg/yzRuSd8bgT). Mention RowWitness in `#app-support`. Use GitHub Issues for reproducible bugs, and report security concerns privately.

## License

MIT. See [LICENSE](LICENSE).
