import argparse
import json

from saneamento_aberto.core import analyze_csv, save_summary


def main():
    parser = argparse.ArgumentParser(
        description="Analyze public procurement CSV data."
    )

    parser.add_argument("input", help="Input CSV file")
    parser.add_argument(
        "-o",
        "--output",
        default="resumo.json",
        help="Output JSON file (default: resumo.json)",
    )

    args = parser.parse_args()

    try:
        summary = analyze_csv(args.input)
        save_summary(summary, args.output)

        print(json.dumps(summary, ensure_ascii=False, indent=2))
        print(f"\nSummary saved to: {args.output}")

    except (OSError, ValueError) as error:
        parser.error(str(error))


if __name__ == "__main__":
    main()
