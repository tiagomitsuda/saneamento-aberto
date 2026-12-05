import csv
import tempfile
import unittest
from pathlib import Path

from saneamento_aberto.core import analyze_csv, parse_value


class TestSaneamentoAberto(unittest.TestCase):

    def test_parse_brazilian_value(self):
        self.assertEqual(
            parse_value("R$ 1.250,50"),
            1250.50
        )

    def test_analyze_csv(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "sample.csv"

            with path.open("w", encoding="utf-8", newline="") as file:
                writer = csv.writer(file, delimiter=";")
                writer.writerow(["orgao", "modalidade", "valor"])
                writer.writerow(["Secretaria A", "Pregao", "100,00"])
                writer.writerow(["Secretaria B", "Dispensa", "200,00"])

            result = analyze_csv(path)

            self.assertEqual(result["records_analyzed"], 2)
            self.assertEqual(result["total_value"], 300.0)
            self.assertEqual(result["by_modality"]["Pregao"], 1)


if __name__ == "__main__":
    unittest.main()
