import io, unittest, sqlite3
from witness import compare


def diff(a, b):
    return compare(io.StringIO(a), io.StringIO(b), "id")


class Witness(unittest.TestCase):
    def test_order(self):
        self.assertEqual(diff("id,x\na,2\nb,3", "x,id\n3,b\n2,a")["unchanged"], 2)

    def test_drift(self):
        r = diff("id,x,y\na,1,2\nb,2,3", "id,x,z\na,01,5\nc,1,2")
        self.assertEqual([r[k] for k in ("changed", "inserted", "deleted")], [1, 1, 1])
        self.assertEqual(r["changed_cells"], {"x": 1})
        self.assertEqual(r["removed_columns"], ["y"])
        self.assertEqual(r["added_columns"], ["z"])

    def test_multiline(self):
        a = 'id,x\na,"secret\nvalue"'
        self.assertNotIn("secret", str(diff(a, "id,x\na,x")))
        self.assertEqual(diff(a, a)["unchanged"], 1)

    def test_duplicate(self):
        for a, b in [("id\na\na", "id"), ("id", "id\na\na")]:
            with self.assertRaises(sqlite3.IntegrityError):
                diff(a, b)

    def test_invalid(self):
        for a in ["", "x", "id,id", "id,x\n,1", "id,x\na"]:
            with self.assertRaises(ValueError):
                diff(a, "id")

    def test_key_only(self):
        result = diff("id\na\nb", "id\nb\nc")
        self.assertEqual(
            [result[k] for k in ("inserted", "deleted", "unchanged")], [1, 1, 1]
        )

    def test_header_only(self):
        self.assertEqual(diff("id,x", "id,x")["unchanged"], 0)


class Report(unittest.TestCase):
    def test_header(self):
        from report import render

        html = render(diff("id,<script>\na,secret", "id,<script>\na,other"))
        self.assertIn("&lt;script&gt;", html)
        self.assertNotIn("<script>", html)
        self.assertNotIn("secret", html)
