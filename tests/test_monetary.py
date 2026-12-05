import csv
import json
import tempfile
import unittest
from decimal import Decimal
from pathlib import Path

from saneamento_aberto.core import (
    analyze_csv,
    parse_value,
    save_summary,
)


class TestMonetaryPrecision(unittest.TestCase):

    def test_invalid_thousands_separator(self):
        for value in ("1.2.3,45", "12.34,56", "1..250,50"):
            with self.subTest(value=value):
                with self.assertRaises(ValueError):
                    parse_value(value)

    def test_mixed_numeric_formats(self):
        for value in ("1,234.56", "1,25.50", "1.234,5.6"):
            with self.subTest(value=value):
                with self.assertRaises(ValueError):
                    parse_value(value)

    def test_invalid_monetary_characters(self):
        for value in ("1_000", "12 34", "10R$00", "R$R$100"):
            with self.subTest(value=value):
                with self.assertRaises(ValueError):
                    parse_value(value)

    def test_negative_value(self):
        self.assertEqual(
            parse_value("-1.250,50"),
            Decimal("-1250.50"),
        )

    def test_exact_cent_aggregation(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "sample.csv"
            output = Path(directory) / "summary.json"

            with path.open("w", encoding="utf-8", newline="") as file:
                writer = csv.writer(file, delimiter=";")
                writer.writerow(["orgao", "modalidade", "valor"])

                for _ in range(100):
                    writer.writerow(["A", "Pregao", "0,01"])

            result = analyze_csv(path)
            save_summary(result, output)

            saved = json.loads(
                output.read_text(encoding="utf-8"),
                parse_float=Decimal,
            )

            self.assertEqual(result["records_analyzed"], 100)
            self.assertEqual(saved["total_value"], Decimal("1.00"))
            self.assertEqual(saved["by_agency"]["A"], Decimal("1.00"))

    def test_reject_silent_precision_loss(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "sample.csv"

            path.write_text(
                "orgao;modalidade;valor\n"
                "A;Pregao;9007199254740992,01\n",
                encoding="utf-8",
            )

            with self.assertRaises(ValueError):
                analyze_csv(path)


if __name__ == "__main__":
    unittest.main()
