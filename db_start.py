"""Initialize the schema and serve the selected completed database-backed run."""
import os
import sys
from pathlib import Path
from database import Database

def main():
    db = Database()
    db.initialize()
    if not any(r["status"] == "complete" for r in db.list_runs()):
        db.import_package(Path(__file__).parent / "runs" / "demo", run_id="demo", name="SYNTHETIC DEMO")
    selected = db.resolve(os.getenv("MEDALERT_RUN_ID"))
    db.close()
    os.environ["MEDALERT_BACKEND"] = "postgres"
    os.environ["MEDALERT_RUN_ID"] = selected
    if os.getenv("MEDALERT_ENABLE_CHAT", "false").lower() != "true":
        for key in ("GEMINI_API_KEY", "GOOGLE_API_KEY", "OPENAI_API_KEY", "ANTHROPIC_API_KEY"):
            os.environ.pop(key, None)
    import app
    if app.REPO.load_error:
        raise RuntimeError(app.REPO.load_error)
    print("Database-backed MedAlert, run: " + selected, flush=True)
    sys.argv = ["app.py", "--host", "0.0.0.0" if os.getenv("MEDALERT_CONTAINER") else "127.0.0.1", "--port", "8000"]
    app.main()

if __name__ == "__main__":
    main()
