import csv
import json
import math
import re
import unicodedata
from collections import defaultdict
from decimal import Decimal, DecimalException, InvalidOperation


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
    """Convert Brazilian monetary values to finite Decimal."""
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
        raise ValueError(f"Non-finite monetary value: {value!r}")

    return amount


def find_column(columns, aliases):
    """Find the first matching column from a list of aliases."""
    for alias in aliases:
        if alias in columns:
            return alias
    return None


def finite_float(value):
    """Reject amounts outside the finite JSON number range."""
    try:
        result = float(value)
    except (OverflowError, ValueError) as error:
        raise ValueError("Monetary value out of range.") from error

    if not math.isfinite(result):
        raise ValueError("Monetary value out of range.")

    return result


def analyze_csv(file_path):
    """Read and validate a procurement CSV, then summarize it."""
    with open(file_path, "r", encoding="utf-8-sig", newline="") as file:
        sample = file.read(2048)
        file.seek(0)

        try:
            dialect = csv.Sniffer().sniff(sample, delimiters=";,\t")
        except csv.Error:
            try:
                dialect = csv.Sniffer().sniff(
                    sample.splitlines()[0] if sample else "",
                    delimiters=";,\t",
                )
            except csv.Error:
                dialect = csv.excel

        reader = csv.reader(file, dialect=dialect, strict=True)

        try:
            headers = next(reader, None)
            if not headers:
                raise ValueError("CSV file has no header.")

            columns = [normalize_text(name) for name in headers]

            if not all(columns):
                raise ValueError("CSV has an empty column name.")

            if len(columns) != len(set(columns)):
                raise ValueError("CSV has duplicate column names.")

            agency_column = find_column(
                columns,
                ["orgao", "nome_orgao", "nome_do_orgao", "orgao_entidade"],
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
                raise ValueError("Required column not found: valor.")

            total = Decimal("0")
            by_agency = defaultdict(Decimal)
            by_modality = defaultdict(int)
            records_analyzed = 0

            for fields in reader:
                line_number = reader.line_num

                if not fields:
                    continue

                if len(fields) != len(columns):
                    raise ValueError(
                        f"Line {line_number}: Expected {len(columns)} "
                        f"fields, got {len(fields)}."
                    )

                row = dict(zip(columns, (v.strip() for v in fields)))

                try:
                    amount = parse_value(row[value_column])
                    finite_float(amount)
                    agency = row.get(agency_column) or "N\u00e3o informado"
                    modality = row.get(modality_column) or "N\u00e3o informada"

                    total += amount
                    by_agency[agency] += amount
                    by_modality[modality] += 1
                    records_analyzed += 1
                except (ValueError, DecimalException) as error:
                    raise ValueError(
                        f"Line {line_number}: {error}"
                    ) from error

        except csv.Error as error:
            raise ValueError(
                f"Line {reader.line_num}: Invalid CSV: {error}"
            ) from error

    return {
        "records_analyzed": records_analyzed,
        "total_value": finite_float(total),
        "by_agency": {
            key: finite_float(value)
            for key, value in sorted(by_agency.items())
        },
        "by_modality": dict(sorted(by_modality.items())),
    }


def save_summary(summary, output_path):
    """Save a strict JSON document after validating its contents."""
    content = json.dumps(
        summary, ensure_ascii=False, indent=2, allow_nan=False
    )
    with open(output_path, "w", encoding="utf-8") as file:
        file.write(content)
