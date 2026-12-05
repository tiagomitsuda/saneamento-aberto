
import csv
import tempfile
import unittest
from decimal import Decimal
from pathlib import Path

from saneamento_aberto.core import (
    analyze_csv,
    normalize_text,
    parse_value,
)


class TestNormalizeText(unittest.TestCase):

    def test_accents(self):
        self.assertEqual(normalize_text("Órgão"), "orgao")

    def test_spaces_and_case(self):
        self.assertEqual(
            normalize_text("  Valor Total  "),
            "valor_total",
        )

    def test_special_characters(self):
        self.assertEqual(
            normalize_text("Órgão/Entidade"),
            "orgao_entidade",
        )

    def test_empty_text(self):
        self.assertEqual(normalize_text(""), "")


class TestParseValue(unittest.TestCase):

    def test_brazilian_currency(self):
        self.assertEqual(
            parse_value("R$ 1.250,50"),
            Decimal("1250.50"),
        )

    def test_large_value(self):
        self.assertEqual(
            parse_value("R$ 1.234.567,89"),
            Decimal("1234567.89"),
        )

    def test_decimal_point(self):
        self.assertEqual(
            parse_value("1250.50"),
            Decimal("1250.50"),
        )

    def test_integer_value(self):
        self.assertEqual(
            parse_value("1000"),
            Decimal("1000"),
        )

    def test_zero(self):
        self.assertEqual(
            parse_value("0,00"),
            Decimal("0.00"),
        )

    def test_empty_value(self):
        for value in ("", " ", None, "R$"):
            with self.subTest(value=value):
                with self.assertRaises(ValueError):
                    parse_value(value)

    def test_invalid_value(self):
        for value in ("abc", "12,34,56", "R$ --"):
            with self.subTest(value=value):
                with self.assertRaises(ValueError):
                    parse_value(value)

    def test_non_finite_values(self):
        for value in (
            "NaN",
            "sNaN",
            "Infinity",
            "-Infinity",
            "Inf",
        ):
            with self.subTest(value=value):
                with self.assertRaises(ValueError):
                    parse_value(value)


class TestAnalyzeCSV(unittest.TestCase):

    def setUp(self):
        self.directory = tempfile.TemporaryDirectory()
        self.addCleanup(self.directory.cleanup)
        self.path = Path(self.directory.name) / "sample.csv"

    def write_csv(self, headers, rows, delimiter=";"):
        with self.path.open(
            "w",
            encoding="utf-8",
            newline="",
        ) as file:
            writer = csv.writer(file, delimiter=delimiter)
            writer.writerow(headers)
            writer.writerows(rows)

    def test_standard_csv(self):
        self.write_csv(
            ["orgao", "modalidade", "valor"],
            [
                ["Secretaria A", "Pregao", "100,00"],
                ["Secretaria B", "Dispensa", "200,00"],
            ],
        )

        result = analyze_csv(self.path)

        self.assertEqual(result["records_analyzed"], 2)
        self.assertEqual(result["total_value"], 300.0)
        self.assertEqual(
            result["by_agency"]["Secretaria A"], 100.0
        )
        self.assertEqual(
            result["by_modality"]["Pregao"], 1
        )

    def test_alternative_columns(self):
        self.write_csv(
            [
                "Nome do Órgão",
                "Modalidade Licitação",
                "Valor Contratado",
            ],
            [["Secretaria A", "Pregao", "1500,00"]],
        )

        result = analyze_csv(self.path)

        self.assertEqual(result["total_value"], 1500.0)
        self.assertEqual(
            result["by_agency"]["Secretaria A"], 1500.0
        )
        self.assertEqual(
            result["by_modality"]["Pregao"], 1
        )

    def test_supported_agency_alias(self):
        self.write_csv(
            ["Nome Órgão", "Tipo Licitação", "Valor Total"],
            [["Secretaria A", "Dispensa", "500,00"]],
        )

        result = analyze_csv(self.path)

        self.assertEqual(
            result["by_agency"]["Secretaria A"], 500.0
        )

    def test_aggregation(self):
        self.write_csv(
            ["orgao", "modalidade", "valor"],
            [
                ["Secretaria A", "Pregao", "100,00"],
                ["Secretaria A", "Pregao", "200,00"],
                ["Secretaria B", "Dispensa", "50,00"],
            ],
        )

        result = analyze_csv(self.path)

        self.assertEqual(result["records_analyzed"], 3)
        self.assertEqual(result["total_value"], 350.0)
        self.assertEqual(
            result["by_agency"]["Secretaria A"], 300.0
        )
        self.assertEqual(
            result["by_modality"]["Pregao"], 2
        )

    def test_comma_delimiter(self):
        self.write_csv(
            ["orgao", "modalidade", "valor"],
            [["Secretaria A", "Pregao", "100,50"]],
            delimiter=",",
        )

        result = analyze_csv(self.path)
        self.assertEqual(result["total_value"], 100.50)

    def test_tab_delimiter(self):
        self.write_csv(
            ["orgao", "modalidade", "valor"],
            [["Secretaria A", "Pregao", "250,00"]],
            delimiter="\t",
        )

        result = analyze_csv(self.path)
        self.assertEqual(result["total_value"], 250.0)

    def test_missing_value_column(self):
        self.write_csv(
            ["orgao", "modalidade"],
            [["Secretaria A", "Pregao"]],
        )

        with self.assertRaisesRegex(
            ValueError, "Required column"
        ):
            analyze_csv(self.path)

    def test_missing_optional_columns(self):
        self.write_csv(
            ["valor"],
            [["100.00"]],
        )

        result = analyze_csv(self.path)

        self.assertEqual(
            result["by_agency"]["Não informado"], 100.0
        )
        self.assertEqual(
            result["by_modality"]["Não informada"], 1
        )

    def test_empty_optional_fields(self):
        self.write_csv(
            ["orgao", "modalidade", "valor"],
            [["", "", "100,00"]],
        )

        result = analyze_csv(self.path)

        self.assertEqual(
            result["by_agency"]["Não informado"], 100.0
        )
        self.assertEqual(
            result["by_modality"]["Não informada"], 1
        )

    def test_invalid_value_reports_line(self):
        self.write_csv(
            ["orgao", "modalidade", "valor"],
            [
                ["Secretaria A", "Pregao", "100,00"],
                ["Secretaria B", "Dispensa", "invalid"],
            ],
        )

        with self.assertRaisesRegex(ValueError, "Line 3:"):
            analyze_csv(self.path)

    def test_empty_monetary_field(self):
        self.write_csv(
            ["orgao", "modalidade", "valor"],
            [["Secretaria A", "Pregao", ""]],
        )

        with self.assertRaisesRegex(ValueError, "Line 2:"):
            analyze_csv(self.path)

    def test_empty_file(self):
        self.path.write_text("", encoding="utf-8")

        with self.assertRaises(ValueError):
            analyze_csv(self.path)

    def test_header_only(self):
        self.write_csv(
            ["orgao", "modalidade", "valor"],
            [],
        )

        result = analyze_csv(self.path)

        self.assertEqual(result["records_analyzed"], 0)
        self.assertEqual(result["total_value"], 0.0)

    def test_non_finite_csv_value(self):
        self.write_csv(
            ["orgao", "modalidade", "valor"],
            [["Secretaria A", "Pregao", "NaN"]],
        )

        with self.assertRaises(ValueError):
            analyze_csv(self.path)


if __name__ == "__main__":
    unittest.main()
