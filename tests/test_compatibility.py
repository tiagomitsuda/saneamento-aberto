import tempfile
import unittest
from pathlib import Path
from saneamento_aberto.core import analyze_csv


class TestCSVCompatibility(unittest.TestCase):

    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.path = Path(directory.name) / "sample.csv"

    def test_utf8_bom(self):
        self.path.write_text(
            "orgao;modalidade;valor\nA;Pregao;100,50\n",
            encoding="utf-8-sig",
        )
        self.assertEqual(analyze_csv(self.path)["total_value"], 100.50)

    def test_windows_cp1252(self):
        self.path.write_text(
            "\u00d3rg\u00e3o;modalidade;valor\nS\u00e3o Paulo;Preg\u00e3o;150,00\n",
            encoding="cp1252",
        )
        result = analyze_csv(self.path, encoding="cp1252")
        self.assertEqual(result["by_agency"]["S\u00e3o Paulo"], 150.0)

    def test_explicit_delimiter(self):
        self.path.write_text(
            "orgao|modalidade|valor\nA|Pregao|250,50\n",
            encoding="utf-8",
        )
        result = analyze_csv(self.path, delimiter="|")
        self.assertEqual(result["total_value"], 250.50)

    def test_windows_line_endings(self):
        self.path.write_bytes(
            b"orgao;modalidade;valor\r\nA;Pregao;100,00\r\n"
        )
        self.assertEqual(analyze_csv(self.path)["records_analyzed"], 1)

    def test_blank_lines(self):
        self.path.write_text(
            "orgao;modalidade;valor\nA;Pregao;100,00\n\nB;Dispensa;200,00\n",
            encoding="utf-8",
        )
        result = analyze_csv(self.path)
        self.assertEqual(result["records_analyzed"], 2)
        self.assertEqual(result["total_value"], 300.0)

    def test_quoted_delimiter(self):
        self.path.write_text(
            'orgao;modalidade;valor\n"Secretaria; Unidade A";Pregao;100,00\n',
            encoding="utf-8",
        )
        result = analyze_csv(self.path)
        self.assertEqual(result["by_agency"]["Secretaria; Unidade A"], 100.0)

    def test_multiline_quoted_field(self):
        self.path.write_text(
            'orgao;modalidade;valor\n"Secretaria\nUnidade A";Pregao;100,00\n',
            encoding="utf-8",
        )
        result = analyze_csv(self.path)
        self.assertEqual(result["records_analyzed"], 1)
        self.assertEqual(result["total_value"], 100.0)

    def test_large_csv(self):
        content = "orgao;modalidade;valor\n"
        content += "A;Pregao;0,01\n" * 10000
        self.path.write_text(content, encoding="utf-8")
        result = analyze_csv(self.path)
        self.assertEqual(result["records_analyzed"], 10000)
        self.assertEqual(result["total_value"], 100.0)

    def test_invalid_encoding(self):
        self.path.write_bytes(b"orgao;valor\n\xff;100\n")
        with self.assertRaises(ValueError):
            analyze_csv(self.path)

    def test_invalid_delimiter(self):
        self.path.write_text("orgao;valor\nA;100\n", encoding="utf-8")
        with self.assertRaises(ValueError):
            analyze_csv(self.path, delimiter=";;")


if __name__ == "__main__":
    unittest.main()
