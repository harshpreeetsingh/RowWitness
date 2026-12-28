"""Compare CSV exports by unique key with a temporary SQLite index."""

import argparse, csv, hashlib, json, secrets, sqlite3, sys
from contextlib import closing


def compare(before, after, key):
    salt = secrets.token_bytes(32)

    def digest(text):
        return hashlib.blake2b(text.encode(), key=salt, digest_size=32).digest()

    left, right = (csv.reader(f, strict=True) for f in (before, after))
    a, b = next(left, []), next(right, [])
    for header in (a, b):
        if (
            key not in header
            or len(set(header)) != len(header)
            or any(not x.strip() for x in header)
        ):
            raise ValueError()
    cols = sorted((set(a) & set(b)) - {key})
    result = dict(
        added_columns=sorted(set(b) - set(a)),
        removed_columns=sorted(set(a) - set(b)),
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
        for source, header, first in [(left, a, True), (right, b, False)]:
            idx = header.index(key)
            positions = [header.index(c) for c in cols]
            for row in source:
                if len(row) != len(header) or not row[idx].strip():
                    raise ValueError()
                uid = digest(row[idx])
                cells = b"".join(digest(row[i]) for i in positions)
                if first:
                    db.execute("INSERT INTO old VALUES(?,?)", (uid, cells))
                    continue
                db.execute("INSERT INTO seen VALUES(?)", (uid,))
                found = db.execute(
                    "SELECT cells FROM old WHERE id=?", (uid,)
                ).fetchone()
                if found is None:
                    result["inserted"] += 1
                    continue
                result["changed" if found[0] != cells else "unchanged"] += 1
                if found[0] != cells:
                    for pos, col in enumerate(cols):
                        part = slice(pos * 32, pos * 32 + 32)
                        result["changed_cells"][col] += int(
                            found[0][part] != cells[part]
                        )
                db.execute("DELETE FROM old WHERE id=?", (uid,))
        result["deleted"] = db.execute("SELECT count(*) FROM old").fetchone()[0]
    return result


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("before")
    p.add_argument("after")
    p.add_argument("--key", required=True)
    p.add_argument(
        "--html",
        action="store_true",
        help="emit an offline HTML report instead of JSON",
    )
    args = p.parse_args()
    try:
        with open(args.before, newline="", encoding="utf-8-sig") as a, open(
            args.after, newline="", encoding="utf-8-sig"
        ) as b:
            out = compare(a, b, args.key)
    except (ValueError, csv.Error, OSError, sqlite3.Error):
        p.error(
            "Check CSV structure, unique nonblank keys and available temporary storage."
        )
    if args.html:
        from report import render

        print(render(out))
    else:
        print(json.dumps(out, indent=2))
    return int(
        any(
            out[k]
            for k in (
                "changed",
                "deleted",
                "inserted",
                "added_columns",
                "removed_columns",
            )
        )
    )


if __name__ == "__main__":
    sys.exit(main())
