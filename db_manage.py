"""Database init/import/list/check and review-history export; no external LLM calls."""
import argparse
import json
import os
from pathlib import Path
from database import Database

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("init")
    sub.add_parser("list")
    load = sub.add_parser("import")
    load.add_argument("folder", type=Path)
    load.add_argument("--run-id")
    load.add_argument("--name")
    check = sub.add_parser("check")
    check.add_argument("--run-id")
    history = sub.add_parser("history")
    history.add_argument("--run-id")
    args = parser.parse_args()
    db = Database()
    try:
        db.initialize()
        if args.command == "init":
            result = {"schema": 1, "status": "ready"}
        elif args.command == "list":
            result = db.list_runs()
        elif args.command == "import":
            result = {"run_id": db.import_package(args.folder, args.run_id, args.name), "status": "complete"}
        else:
            rid = db.resolve(args.run_id or os.getenv("MEDALERT_RUN_ID"))
            result = {"run_id": rid, "counts": db.counts(rid)} if args.command == "check" else db.history(rid)
        print(json.dumps(result, indent=2, default=str))
    finally:
        db.close()

if __name__ == "__main__":
    main()
