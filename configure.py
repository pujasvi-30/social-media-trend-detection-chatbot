"""Interactive column mapping helper; only writes a new config, never calls APIs."""
import argparse
import json
from pathlib import Path
import pipeline


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("input", type=Path)
    parser.add_argument("--output", type=Path, default=Path("my-config.json"))
    args = parser.parse_args()
    if args.output.exists():
        parser.error("Output exists; choose a new config filename to preserve it")
    config = json.loads((pipeline.ROOT / "config.example.json").read_text())
    if args.input.suffix.lower() == ".xlsx":
        sheet = input("Excel sheet name (Enter for first sheet): ").strip()
        config["sheet"] = sheet or 0
    df = pipeline.load(args.input, config)
    print("Available columns: " + ", ".join(str(c) for c in df.columns))
    try:
        proposed = pipeline.mapping(df, {})
    except ValueError:
        proposed = {}
    for field in pipeline.ALIASES:
        default = proposed.get(field)
        value = input(f"{field} column [{default or 'none'}] (Enter accepts, - disables): ").strip()
        config["columns"][field] = None if value == "-" else (value or default)
    pipeline.mapping(df, config["columns"])
    config["date_format"] = input("Date format, e.g. %d/%m/%Y (Enter for ISO timestamps): ").strip() or None
    config["domain"] = input("Domain description (Enter for medicines): ").strip() or config["domain"]
    pipeline.write_json(args.output, config)
    print(f"Saved {args.output}. Review its category definitions and terms before external processing.")


if __name__ == "__main__":
    main()
