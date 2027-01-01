"""Compare CSV exports by unique key with a temporary SQLite index."""

import argparse
import csv
import hashlib
import json
import secrets
import sqlite3
import sys
from contextlib import closing

DIGEST_SIZE = 32


def _raise_csv_field_limit():
    try:
        csv.field_size_limit(sys.maxsize)
    except OverflowError:
        csv.field_size_limit(2**31 - 1)


def _strip_bom(header):
    if header and header[0].startswith("\ufeff"):
        header = list(header)
        header[0] = header[0][1:]
    return header


def _check_header(header, key, label):
    if not header:
        raise ValueError(f"{label}: missing header row")
    if any(not name.strip() for name in header):
        raise ValueError(f"{label}: blank header names")
    if len(set(header)) != len(header):
        raise ValueError(f"{label}: duplicate header names")
    if key not in header:
        raise ValueError(f"{label}: key column {key!r} not found")


def compare(before, after, key):
    if not isinstance(key, str) or not key.strip():
        raise ValueError("key column name must be a non-empty string")

    _raise_csv_field_limit()
    salt = secrets.token_bytes(32)

    def digest(text):
        return hashlib.blake2b(
            text.encode("utf-8"), key=salt, digest_size=DIGEST_SIZE
        ).digest()

    left, right = (csv.reader(f, strict=True) for f in (before, after))
    source_header = _strip_bom(next(left, []))
    dest_header = _strip_bom(next(right, []))
    _check_header(source_header, key, "source")
    _check_header(dest_header, key, "destination")

    cols = sorted((set(source_header) & set(dest_header)) - {key})
    result = dict(
        added_columns=sorted(set(dest_header) - set(source_header)),
        removed_columns=sorted(set(source_header) - set(dest_header)),
        inserted=0,
        deleted=0,
        changed=0,
        unchanged=0,
        changed_cells={c: 0 for c in cols},
    )

    with closing(sqlite3.connect("")) as db:
        db.execute("PRAGMA cache_size=-8192")
        db.execute("CREATE TABLE old(id BLOB PRIMARY KEY, cells BLOB) WITHOUT ROWID")
        db.execute("CREATE TABLE seen(id BLOB PRIMARY KEY) WITHOUT ROWID")
        for reader, header, label, first in (
            (left, source_header, "source", True),
            (right, dest_header, "destination", False),
        ):
            idx = header.index(key)
            positions = [header.index(c) for c in cols]
            expected = len(header)
            for row in reader:
                line = reader.line_num
                if len(row) != expected:
                    raise ValueError(
                        f"{label}: row {line} has {len(row)} fields, expected {expected}"
                    )
                if not row[idx].strip():
                    raise ValueError(f"{label}: row {line} has a blank key")
                uid = digest(row[idx])
                cells = b"".join(digest(row[i]) for i in positions)
                try:
                    if first:
                        db.execute("INSERT INTO old VALUES(?,?)", (uid, cells))
                        continue
                    db.execute("INSERT INTO seen VALUES(?)", (uid,))
                except sqlite3.IntegrityError:
                    raise ValueError(f"{label}: duplicate key on row {line}") from None
                found = db.execute(
                    "SELECT cells FROM old WHERE id=?", (uid,)
                ).fetchone()
                if found is None:
                    result["inserted"] += 1
                    continue
                changed = found[0] != cells
                result["changed" if changed else "unchanged"] += 1
                if changed:
                    for pos, col in enumerate(cols):
                        part = slice(pos * DIGEST_SIZE, pos * DIGEST_SIZE + DIGEST_SIZE)
                        result["changed_cells"][col] += int(
                            found[0][part] != cells[part]
                        )
                db.execute("DELETE FROM old WHERE id=?", (uid,))
        result["deleted"] = db.execute("SELECT count(*) FROM old").fetchone()[0]
    return result


def _has_drift(result):
    return any(
        result[k]
        for k in (
            "changed",
            "deleted",
            "inserted",
            "added_columns",
            "removed_columns",
        )
    )


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("before")
    parser.add_argument("after")
    parser.add_argument("--key", required=True)
    parser.add_argument(
        "--html",
        action="store_true",
        help="emit an offline HTML report instead of JSON",
    )
    parser.add_argument(
        "-o",
        "--output",
        help="write the report to this file instead of stdout",
    )
    args = parser.parse_args(argv)

    try:
        with open(args.before, newline="", encoding="utf-8-sig") as source, open(
            args.after, newline="", encoding="utf-8-sig"
        ) as dest:
            result = compare(source, dest, args.key)
    except FileNotFoundError as exc:
        print(f"File not found: {exc.filename}", file=sys.stderr)
        return 2
    except PermissionError as exc:
        print(f"Cannot read {exc.filename}", file=sys.stderr)
        return 2
    except UnicodeDecodeError:
        print("Input must be UTF-8 CSV.", file=sys.stderr)
        return 2
    except IsADirectoryError as exc:
        print(f"Not a file: {exc.filename}", file=sys.stderr)
        return 2
    except csv.Error as exc:
        print(f"CSV parse error: {exc}", file=sys.stderr)
        return 2
    except ValueError as exc:
        print(str(exc) or "Invalid CSV input.", file=sys.stderr)
        return 2
    except (OSError, sqlite3.Error) as exc:
        print(f"Storage or I/O failure: {exc}", file=sys.stderr)
        return 2

    if args.html:
        from report import render

        report = render(result)
    else:
        report = json.dumps(result, indent=2) + "\n"

    try:
        if args.output:
            with open(args.output, "w", encoding="utf-8", newline="\n") as out:
                out.write(report)
        else:
            sys.stdout.write(report)
    except OSError as exc:
        print(f"Cannot write report: {exc}", file=sys.stderr)
        return 2

    return int(_has_drift(result))


if __name__ == "__main__":
    sys.exit(main())
