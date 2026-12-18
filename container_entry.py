"""Read explicitly mounted API secrets, then replace this process with the command."""
import os
import sys
from pathlib import Path

for key in ("GEMINI_API_KEY", "OPENAI_API_KEY", "ANTHROPIC_API_KEY"):
    path = Path("/run/secrets") / key.lower()
    if path.is_file() and path.read_text().strip():
        os.environ[key] = path.read_text().strip()
if len(sys.argv) < 2:
    raise SystemExit("No container command specified")
os.execvp(sys.argv[1], sys.argv[1:])
