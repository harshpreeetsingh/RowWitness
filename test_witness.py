import io
import json
import subprocess
import sys
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path

from report import render
from witness import compare, main

ROOT = Path(__file__).resolve().parent


def diff(a, b, key="id"):
    return compare(io.StringIO(a), io.StringIO(b), key)


def run_cli(args, cwd=None):
    return subprocess.run(
        [sys.executable, str(ROOT / "witness.py"), *args],
        cwd=cwd or ROOT,
        capture_output=True,
        text=True,
    )


class Witness(unittest.TestCase):
    def test_order(self):
        self.assertEqual(diff("id,x\na,2\nb,3", "x,id\n3,b\n2,a")["unchanged"], 2)

    def test_drift(self):
        result = diff("id,x,y\na,1,2\nb,2,3", "id,x,z\na,01,5\nc,1,2")
        self.assertEqual(
            [result[k] for k in ("changed", "inserted", "deleted")], [1, 1, 1]
        )
        self.assertEqual(result["changed_cells"], {"x": 1})
        self.assertEqual(result["removed_columns"], ["y"])
        self.assertEqual(result["added_columns"], ["z"])

    def test_multiline(self):
        source = 'id,x\na,"secret\nvalue"'
        self.assertNotIn("secret", str(diff(source, "id,x\na,x")))
        self.assertEqual(diff(source, source)["unchanged"], 1)

    def test_duplicate(self):
        for source, dest in [("id\na\na", "id"), ("id", "id\na\na")]:
            with self.assertRaises(ValueError) as raised:
                diff(source, dest)
            self.assertIn("duplicate key", str(raised.exception))
            self.assertNotRegex(str(raised.exception), r"\ba\b")

    def test_invalid(self):
        for source in ["", "x", "id,id", "id,x\n,1", "id,x\na"]:
            with self.assertRaises(ValueError):
                diff(source, "id")

    def test_key_only(self):
        result = diff("id\na\nb", "id\nb\nc")
        self.assertEqual(
            [result[k] for k in ("inserted", "deleted", "unchanged")], [1, 1, 1]
        )

    def test_header_only(self):
        self.assertEqual(diff("id,x", "id,x")["unchanged"], 0)

    def test_blank_key_message(self):
        with self.assertRaises(ValueError) as raised:
            diff("id,x\n,1", "id,x\na,1")
        self.assertIn("blank key", str(raised.exception))

    def test_missing_key_column(self):
        with self.assertRaises(ValueError) as raised:
            diff("id,x\na,1", "uid,x\na,1")
        self.assertIn("destination", str(raised.exception))
        self.assertIn("'id'", str(raised.exception))

    def test_ragged_row(self):
        with self.assertRaises(ValueError) as raised:
            diff("id,x\na,1,extra", "id,x\na,1")
        self.assertIn("expected 2", str(raised.exception))

    def test_whitespace_is_significant(self):
        result = diff("id,x\na,1", "id,x\na,1 ")
        self.assertEqual(result["changed"], 1)
        padded = diff("id\na", "id\n a")
        self.assertEqual([padded[k] for k in ("inserted", "deleted")], [1, 1])

    def test_schema_only_change(self):
        result = diff("id,x\na,1", "id,x,y\na,1,2")
        self.assertEqual(result["unchanged"], 1)
        self.assertEqual(result["added_columns"], ["y"])
        self.assertEqual(result["changed"], 0)

    def test_values_stay_out_of_result(self):
        result = diff("id,note\nk,classified-value", "id,note\nk,other-secret")
        dumped = json.dumps(result)
        self.assertNotIn("classified-value", dumped)
        self.assertNotIn("other-secret", dumped)
        self.assertEqual(result["changed_cells"], {"note": 1})

    def test_large_field(self):
        payload = "n" * 200_000
        source = f"id,blob\na,{payload}"
        self.assertEqual(diff(source, source)["unchanged"], 1)
        changed = diff(source, f"id,blob\na,{payload}x")
        self.assertEqual(changed["changed"], 1)

    def test_bom_in_header(self):
        result = diff("\ufeffid,x\na,1", "id,x\na,1")
        self.assertEqual(result["unchanged"], 1)

    def test_empty_key_name(self):
        with self.assertRaises(ValueError):
            diff("id,x\na,1", "id,x\na,1", key="  ")

    def test_crlf_and_unicode(self):
        self.assertEqual(diff("id,x\r\na,café\r\n", "id,x\na,café")["unchanged"], 1)
        self.assertEqual(diff("id,x\na,café", "id,x\na,cafe")["changed"], 1)


class Report(unittest.TestCase):
    def test_header(self):
        html = render(diff("id,<script>\na,secret", "id,<script>\na,other"))
        self.assertIn("&lt;script&gt;", html)
        self.assertNotIn("<script>", html)
        self.assertNotIn("secret", html)

    def test_match_heading(self):
        html = render(diff("id,x\na,1", "id,x\na,1"))
        self.assertIn("Snapshots match", html)
        self.assertNotIn("Differences found", html)

    def test_share_without_matched_rows(self):
        html = render(
            {
                "unchanged": 0,
                "changed": 0,
                "inserted": 1,
                "deleted": 1,
                "added_columns": [],
                "removed_columns": [],
                "changed_cells": {"amount": 1},
            }
        )
        self.assertIn("n/a", html)
        self.assertIn("Differences found", html)

    def test_schema_only_html(self):
        html = render(diff("id,x\na,1", "id,x,y\na,1,2"))
        self.assertIn("Differences found", html)
        self.assertIn("Added · y", html)


class Cli(unittest.TestCase):
    def test_sample_migration(self):
        proc = run_cli(["old.csv", "new.csv", "--key", "id"])
        self.assertEqual(proc.returncode, 1)
        report = json.loads(proc.stdout)
        expected = json.loads((ROOT / "report.json").read_text(encoding="utf-8"))
        self.assertEqual(report, expected)
        self.assertNotIn("1300", proc.stdout)
        self.assertNotIn("USD", proc.stdout)

    def test_identical_files_exit_zero(self):
        proc = run_cli(["old.csv", "old.csv", "--key", "id"])
        self.assertEqual(proc.returncode, 0)
        self.assertEqual(json.loads(proc.stdout)["unchanged"], 3)

    def test_missing_file(self):
        proc = run_cli(["missing.csv", "new.csv", "--key", "id"])
        self.assertEqual(proc.returncode, 2)
        self.assertIn("File not found", proc.stderr)
        self.assertEqual(proc.stdout, "")

    def test_invalid_csv_exit(self):
        with tempfile.TemporaryDirectory() as tmp:
            bad = Path(tmp) / "bad.csv"
            bad.write_text("id,x\na\n", encoding="utf-8")
            proc = run_cli([str(bad), str(bad), "--key", "id"])
        self.assertEqual(proc.returncode, 2)
        self.assertIn("expected 2", proc.stderr)

    def test_latin1_rejected(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "latin.csv"
            path.write_bytes("id,x\na,café\n".encode("latin-1"))
            proc = run_cli([str(path), str(path), "--key", "id"])
        self.assertEqual(proc.returncode, 2)
        self.assertIn("UTF-8", proc.stderr)

    def test_html_and_output_file(self):
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / "review.html"
            proc = run_cli(
                ["old.csv", "new.csv", "--key", "id", "--html", "-o", str(out)]
            )
            html = out.read_text(encoding="utf-8")
        self.assertEqual(proc.returncode, 1)
        self.assertEqual(proc.stdout, "")
        self.assertIn("Differences found", html)
        self.assertNotIn("1300", html)
        self.assertIn("Content-Security-Policy", html)

    def test_utf8_bom_files(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "bom.csv"
            path.write_bytes(b"\xef\xbb\xbfid,x\na,1\n")
            proc = run_cli([str(path), str(path), "--key", "id"])
        self.assertEqual(proc.returncode, 0)

    def test_main_returns_codes(self):
        with redirect_stdout(io.StringIO()):
            self.assertEqual(main(["old.csv", "old.csv", "--key", "id"]), 0)
            self.assertEqual(main(["old.csv", "new.csv", "--key", "id"]), 1)

    def test_directory_input(self):
        proc = run_cli([str(ROOT), "new.csv", "--key", "id"])
        self.assertEqual(proc.returncode, 2)
        self.assertTrue(proc.stderr)


if __name__ == "__main__":
    unittest.main()
