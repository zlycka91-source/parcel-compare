"""Reproduce the example and check the matching and safety guarantees."""

import io
import json
import unittest
from contextlib import redirect_stderr, redirect_stdout
from decimal import localcontext
from pathlib import Path
from tempfile import TemporaryDirectory

from parcel_compare import compare, main, normalized_id, read_table, square_metres


ROOT = Path(__file__).resolve().parent
LEFT = ROOT / "source_a.csv"
RIGHT = ROOT / "source_b.csv"


class NormalizationTests(unittest.TestCase):
    def test_colons_and_leading_zeroes(self):
        self.assertEqual(normalized_id(" DEMO : 01 : 002 "), "DEMO:01:002")
        for other in ("demo:01:002", "DEMO:01:2", "DE MO:01:002"):
            self.assertNotEqual(normalized_id(other), "DEMO:01:002")

    def test_reject_empty_components(self):
        for s in ("", " :X", "A: :B", "A:"):
            with self.subTest(s=s), self.assertRaises(ValueError):
                normalized_id(s)

    def test_equivalent_measurements(self):
        for value, unit in (("0.12", "ha"), ("12", "a"), ("1200.00", "m²"),
                            ("0,0012", "km2"), ("12", "соток"), ("0,12", " ГА ")):
            with self.subTest(value=value, unit=unit):
                self.assertEqual(square_metres(value, unit), "1200")

    def test_exact_conversion_even_with_low_decimal_precision(self):
        with localcontext() as ctx:
            ctx.prec = 3
            self.assertEqual(square_metres("123456789.123456789012", "ha"),
                             "1234567891234.56789012")
            self.assertEqual(square_metres("0.000000000001", "m2"), "0.000000000001")

    def test_invalid_measurements(self):
        for value in ("", "0", "-1", "1.2.3", "1e2", "1 000", "NaN", "inf", "1,23.4"):
            with self.subTest(value=value), self.assertRaises(ValueError):
                square_metres(value, "m2")
        with self.assertRaisesRegex(ValueError, "unsupported unit"):
            square_metres("10", "meters")


class TableTests(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.directory = Path(tmp.name)

    def table(self, content):
        path = self.directory / "fixture.csv"
        path.write_text(content, encoding="utf-8")
        return read_table(path)

    def test_real_example_files(self):
        report = compare(read_table(LEFT), read_table(RIGHT))
        self.assertEqual(report["total_ids"], 5)
        self.assertEqual(report["needs_review"], 4)
        self.assertEqual([r["status"] for r in report["results"]],
                         ["match", "area_conflict", "duplicate", "left_only", "right_only"])
        match, conflict, duplicate = report["results"][:3]
        self.assertEqual(match["right"][0]["parcel_id"], "DEMO : 01 : 001")
        self.assertEqual(conflict["right"][0]["area"], "0,086")
        self.assertEqual(conflict["right"][0]["area_m2"], "860")
        self.assertEqual([row["line"] for row in duplicate["left"]], [4, 5])
        self.assertIn("conflicting", duplicate["reason"])

    def test_bom_extra_fields_and_tab_separator(self):
        table = self.table("\ufeffunit\tparcel_id\tnotes\tarea\nha\tA:01\tprivate\t0.5\n")
        self.assertEqual(table["A:01"][0]["area_m2"], "5000")
        self.assertNotIn("private", str(table))

    def test_identical_duplicates_also_require_review(self):
        table = self.table('parcel_id,area,unit\nA,"0,01",ha\n A ,100,m2\n')
        row = compare(table, {})["results"][0]
        self.assertEqual(row["status"], "duplicate")
        self.assertIn("identical", row["reason"])

    def test_bad_headers(self):
        for content in ("", "id,area,unit\n", "parcel_id,area,unit,area\n"):
            with self.subTest(content=content), self.assertRaises(ValueError):
                self.table(content)

    def test_row_errors_report_file_and_line(self):
        for row in ("X,10", "X,1,2,ha", "X,0,m2", ",10,ha", 'X,"1,m2'):
            with self.subTest(row=row), self.assertRaisesRegex(ValueError, r"fixture\.csv:3:"):
                self.table("parcel_id,area,unit\n\n" + row + "\n")

    def test_review_filter_keeps_counts_and_exit_code(self):
        output = io.StringIO()
        with redirect_stdout(output):
            code = main([str(LEFT), str(RIGHT), "--review-only", "--fail-on-review"])
        self.assertEqual(code, 1)
        report = json.loads(output.getvalue())
        self.assertEqual(report["counts"]["match"], 1)
        self.assertEqual(len(report["results"]), 4)
        self.assertNotIn("match", [r["status"] for r in report["results"]])

    def test_clean_run_and_no_overwrite(self):
        target = self.directory / "result.json"
        args = [str(RIGHT), str(RIGHT), "-o", str(target), "--fail-on-review"]
        self.assertEqual(main(args), 0)
        before = target.read_bytes()
        self.assertEqual(json.loads(before)["needs_review"], 0)
        with redirect_stderr(io.StringIO()):
            self.assertEqual(main(args), 2)
        self.assertEqual(target.read_bytes(), before)

    def test_invalid_input_creates_no_report(self):
        target = self.directory / "result.json"
        with redirect_stderr(io.StringIO()):
            self.assertEqual(main([str(LEFT), str(self.directory / "missing.csv"),
                                   "-o", str(target)]), 2)
        self.assertFalse(target.exists())


if __name__ == "__main__":
    unittest.main()
