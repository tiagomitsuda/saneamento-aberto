import codecs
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
    """Parse money with up to two decimal places, without guessing formats."""
    value = (value or "").strip()
    if not value:
        raise ValueError("Empty monetary value.")

    # Allow a single currency prefix and an optional sign.
    if value.startswith("R$"):
        value = value[2:].lstrip()
    elif value.startswith(("-R$", "+R$")):
        value = value[0] + value[3:].lstrip()

    brazilian = r"[+-]?(?:[0-9]+|[0-9]{1,3}(?:\.[0-9]{3})+),[0-9]{1,2}"
    decimal = r"[+-]?[0-9]+(?:\.[0-9]{1,2})?"

    if re.fullmatch(brazilian, value):
        value = value.replace(".", "").replace(",", ".")
    elif not re.fullmatch(decimal, value):
        raise ValueError(f"Invalid monetary value: {value!r}")

    try:
        amount = Decimal(value)
    except InvalidOperation as error:
        raise ValueError(f"Invalid monetary value: {value!r}") from error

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

    if Decimal(str(result)) != value:
        raise ValueError("Monetary value loses precision in JSON conversion.")

    return result


def to_cents(amount):
    """Convert a Decimal amount to integer cents without context rounding."""
    numerator, denominator = amount.as_integer_ratio()
    cents, remainder = divmod(numerator * 100, denominator)
    if remainder:
        raise ValueError("Monetary value has more than two decimal places.")
    return cents


def cents_to_float(cents):
    """Preserve the exact decimal total when producing a JSON number."""
    whole, fraction = divmod(abs(cents), 100)
    sign = "-" if cents < 0 else ""
    return finite_float(Decimal(f"{sign}{whole}.{fraction:02d}"))


def analyze_csv(file_path, *, encoding="utf-8-sig", delimiter=None):
    """Read and validate a procurement CSV, then summarize it.

    Encoding defaults to UTF-8 with optional BOM. Set encoding explicitly
    for legacy files. Delimiters are detected unless explicitly supplied.
    """
    if not isinstance(encoding, str) or not encoding:
        raise ValueError("Encoding must be a non-empty string.")
    try:
        codecs.lookup(encoding)
    except LookupError as error:
        raise ValueError(f"Unknown encoding: {encoding!r}") from error

    if delimiter is not None and (
        not isinstance(delimiter, str)
        or len(delimiter) != 1
        or delimiter in ('\r', '\n', '\x00', '"')
    ):
        raise ValueError("Delimiter must be one valid character.")

    with open(file_path, "r", encoding=encoding, newline="") as file:
        if delimiter is None:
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
        else:
            reader = csv.reader(file, delimiter=delimiter, strict=True)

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

            total = 0
            by_agency = defaultdict(int)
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
                    cents = to_cents(amount)
                    agency = row.get(agency_column) or "N\u00e3o informado"
                    modality = row.get(modality_column) or "N\u00e3o informada"

                    total += cents
                    by_agency[agency] += cents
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
        "total_value": cents_to_float(total),
        "by_agency": {
            key: cents_to_float(value)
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
