import json
import tempfile
import unittest
from pathlib import Path

from saneamento_aberto.core import analyze_csv, save_summary


class TestStrictValidation(unittest.TestCase):

    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.path = Path(directory.name) / "sample.csv"
        self.output = Path(directory.name) / "summary.json"

    def analyze(self, content):
        self.path.write_text(content, encoding="utf-8")
        return analyze_csv(self.path)

    def test_duplicate_columns(self):
        with self.assertRaises(ValueError):
            self.analyze("orgao,valor,valor\nA,100,200\n")

    def test_duplicate_normalized_columns(self):
        with self.assertRaises(ValueError):
            self.analyze("orgao,Valor Total,valor_total\nA,100,200\n")

    def test_extra_fields(self):
        with self.assertRaises(ValueError):
            self.analyze("orgao,modalidade,valor\nA,B,100,extra\n")

    def test_missing_fields(self):
        with self.assertRaises(ValueError):
            self.analyze("valor,orgao,modalidade\n100,A\n")

    def test_empty_column_name(self):
        with self.assertRaises(ValueError):
            self.analyze("orgao,,valor\nA,B,100\n")

    def test_malformed_quotes(self):
        with self.assertRaises(ValueError):
            self.analyze('orgao,modalidade,valor\nA,B,"100\n')

    def test_numeric_overflow(self):
        with self.assertRaises(ValueError):
            self.analyze("valor\n1e309\n")

    def test_json_non_finite(self):
        for value in (float("nan"), float("inf"), float("-inf")):
            with self.subTest(value=value):
                with self.assertRaises(ValueError):
                    save_summary({"total_value": value}, self.output)

    def test_valid_json(self):
        summary = {
            "records_analyzed": 1,
            "total_value": 100.50,
            "by_agency": {"Secretaria A": 100.50},
            "by_modality": {"Pregao": 1},
        }

        save_summary(summary, self.output)

        result = json.loads(
            self.output.read_text(encoding="utf-8")
        )

        self.assertEqual(result, summary)


if __name__ == "__main__":
    unittest.main()
