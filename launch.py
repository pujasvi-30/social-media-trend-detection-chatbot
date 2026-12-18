"""Choose an isolated results directory before importing the preserved dashboard."""
import argparse
import json
import os
import sys
from pathlib import Path


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--data", type=Path, default=Path(__file__).resolve().parent / "runs" / "current")
    parser.add_argument("--port", type=int, default=8000)
    parser.add_argument("--container", action="store_true", help="Bind inside Docker; map only host loopback")
    parser.add_argument("--enable-llm-chat", action="store_true", help="Approve sending retrieved context to the configured provider")
    args = parser.parse_args()
    data = args.data.resolve()
    if not (data / "knowledge.json").is_file():
        parser.error("No knowledge.json. Run pipeline.py first, or select your original prepared pipeline data folder.")
    if (data / "run.json").exists():
        state = json.loads((data / "run.json").read_text())
        if state.get("status") != "complete":
            parser.error("Run incomplete. Resume pipeline.py before opening this dataset.")
        if state.get("demo"):
            print("SYNTHETIC DEMO: not real findings or measured accuracy.")
    os.environ["MEDALERT_KNOWLEDGE_PATH"] = str(data / "knowledge.json")
    os.environ["MEDALERT_PIPELINE_DATA"] = str(data)
    if not args.enable_llm_chat:
        for name in ("GEMINI_API_KEY", "GOOGLE_API_KEY", "OPENAI_API_KEY", "ANTHROPIC_API_KEY"):
            os.environ.pop(name, None)
    import app
    sys.argv = ["app.py", "--host", "0.0.0.0" if args.container else "127.0.0.1", "--port", str(args.port)]
    app.main()


if __name__ == "__main__":
    main()
