import csv
import json
import re
import unicodedata
from collections import defaultdict
from decimal import Decimal, InvalidOperation


def normalize_text(value):
    """Normalize text for consistent column matching."""
    value = unicodedata.normalize("NFKD", value or "")
    value = "".join(
        char for char in value
        if not unicodedata.combining(char)
    )
    value = value.strip().lower()
    return re.sub(r"[^a-z0-9]+", "_", value).strip("_")


def parse_value(value):
    """Convert Brazilian monetary values to Decimal."""
    value = (value or "").strip()
    value = value.replace("R$", "").replace(" ", "")

    if not value:
        raise ValueError("Empty monetary value.")

    if "," in value:
        value = value.replace(".", "").replace(",", ".")

    try:
        amount = Decimal(value)
    except InvalidOperation as error:
        raise ValueError(
            f"Invalid monetary value: {value!r}"
        ) from error

    if not amount.is_finite():
        raise ValueError(f"Invalid monetary value: {value!r}")

    return amount


def find_column(columns, aliases):
    """Find the first matching column from a list of aliases."""
    for alias in aliases:
        if alias in columns:
            return alias
    return None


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

        columns = {
            normalize_text(name)
            for name in reader.fieldnames
            if name
        }

        agency_column = find_column(
            columns,
            ["orgao", "nome_orgao", "orgao_entidade", "nome_do_orgao"],
        )
        modality_column = find_column(
            columns,
            ["modalidade", "modalidade_licitacao", "tipo_licitacao"],
        )
        value_column = find_column(
            columns,
            [
                "valor",
                "valor_estimado",
                "valor_total",
                "valor_contratado",
                "valor_homologado",
            ],
        )

        if not value_column:
            raise ValueError(
                "Required column not found: valor."
            )

        total = Decimal("0")
        by_agency = defaultdict(Decimal)
        by_modality = defaultdict(int)
        records_analyzed = 0

        for line_number, original in enumerate(reader, start=2):
            row = {
                normalize_text(key): (value or "").strip()
                for key, value in original.items()
                if key is not None
            }

            try:
                amount = parse_value(row.get(value_column, ""))
            except ValueError as error:
                raise ValueError(
                    f"Line {line_number}: {error}"
                ) from error

            agency = (
                row.get(agency_column, "Não informado")
                if agency_column
                else "Não informado"
            ) or "Não informado"

            modality = (
                row.get(modality_column, "Não informada")
                if modality_column
                else "Não informada"
            ) or "Não informada"

            total += amount
            by_agency[agency] += amount
            by_modality[modality] += 1
            records_analyzed += 1

    return {
        "records_analyzed": records_analyzed,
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
