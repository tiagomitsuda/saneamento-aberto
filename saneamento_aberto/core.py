
import csv
import json
import unicodedata
from collections import defaultdict
from decimal import Decimal, InvalidOperation


def normalize_text(value):
    """Normalize text for consistent column matching."""
    value = unicodedata.normalize("NFKD", value or "")
    value = "".join(c for c in value if not unicodedata.combining(c))
    return value.strip().lower().replace(" ", "_")


def parse_value(value):
    """Convert Brazilian or international numeric values to Decimal."""
    value = (value or "").strip().replace("R$", "").replace(" ", "")

    if not value:
        return Decimal("0")

    if "," in value:
        value = value.replace(".", "").replace(",", ".")

    try:
        return Decimal(value)
    except InvalidOperation:
        return Decimal("0")


def analyze_csv(file_path):
    """Read a public procurement CSV and generate a summary."""
    with open(file_path, "r", encoding="utf-8-sig", newline="") as file:
        sample = file.read(2048)
        file.seek(0)

        try:
            dialect = csv.Sniffer().sniff(sample, delimiters=";,\t")
        except csv.Error:
            dialect = csv.excel

        reader = csv.DictReader(file, dialect=dialect)

        if not reader.fieldnames:
            raise ValueError("CSV file has no header.")

        rows = []
        for original in reader:
            row = {
                normalize_text(key): (value or "").strip()
                for key, value in original.items()
                if key is not None
            }
            rows.append(row)

    total = Decimal("0")
    by_agency = defaultdict(Decimal)
    by_modality = defaultdict(int)

    for row in rows:
        agency = row.get("orgao", "Não informado")
        modality = row.get("modalidade", "Não informada")
        amount = parse_value(row.get("valor", "0"))

        total += amount
        by_agency[agency] += amount
        by_modality[modality] += 1

    return {
        "records_analyzed": len(rows),
        "total_value": float(total),
        "by_agency": {
            key: float(value)
            for key, value in sorted(by_agency.items())
        },
        "by_modality": dict(sorted(by_modality.items())),
    }


def save_summary(summary, output_path):
    """Save the analysis as a JSON file."""
    with open(output_path, "w", encoding="utf-8") as file:
        json.dump(summary, file, ensure_ascii=False, indent=2)
