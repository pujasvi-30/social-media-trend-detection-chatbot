"""Host-side launcher: Python standard library + Docker Compose v2. No pip required."""
import argparse
import json
import os
import re
import secrets
import shutil
import subprocess
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent


def run(*args, **kwargs):
    return subprocess.run(["docker", "compose", *args], cwd=ROOT, check=True, **kwargs)


def prepare():
    if not shutil.which("docker"):
        raise RuntimeError("Install and start Docker Desktop/Engine with Compose v2 first. Ask IT if installation is restricted.")
    subprocess.run(["docker", "compose", "version"], check=True)
    subprocess.run(["docker", "info"], stdout=subprocess.DEVNULL, check=True)
    state_path = ROOT / "setup-state.json"
    if state_path.exists():
        for path in (ROOT / ".env", ROOT / "secrets" / "db_password.txt"):
            if not path.is_file():
                raise RuntimeError("Existing setup is missing its configuration/password. Restore those files; do not generate a new password over an existing database.")
        return
    if (ROOT / ".env").exists() or (ROOT / "secrets" / "db_password.txt").exists():
        raise RuntimeError("Configuration already exists without setup-state.json. Preserve it and use Docker Compose directly or restore the matching setup-state.json.")
    secret_dir = ROOT / "secrets"
    secret_dir.mkdir(exist_ok=True, mode=0o700)
    os.chmod(secret_dir, 0o700)
    for name in ("db_password", "openai_api_key", "anthropic_api_key", "gemini_api_key"):
        path = secret_dir / (name + ".txt")
        with path.open("x", encoding="utf-8") as f:
            f.write(secrets.token_urlsafe(40) if name == "db_password" else "")
        # Parent 0700 protects host access; Docker bind-mounted files must be
        # readable by the non-root service user (Compose file uid is not remapped).
        os.chmod(path, 0o644)
    project = "medalert-" + secrets.token_hex(5)
    with (ROOT / ".env").open("x", encoding="utf-8") as f:
        f.write(f"COMPOSE_PROJECT_NAME={project}\nMEDALERT_PROVIDER=gemini\nMEDALERT_MODEL=\nMEDALERT_RUN_ID=\nMEDALERT_DATABASE=medalert\nMEDALERT_ENABLE_CHAT=false\nMEDALERT_REVIEWER=local-analyst\n")
    for name in ("inputs", "imports", "backups"):
        (ROOT / name).mkdir(exist_ok=True)
    with state_path.open("x", encoding="utf-8") as f:
        json.dump({"project": project, "version": 1}, f)
    print("Created a unique local setup and database password; keep secrets/ and setup-state.json private.")


def local_child(directory, name):
    path = (ROOT / directory / name).resolve()
    if not path.is_relative_to((ROOT / directory).resolve()) or not path.exists():
        raise ValueError(f"Place the file/folder inside {directory}/ and use its relative name")
    return "/" + directory + "/" + path.relative_to(ROOT / directory).as_posix()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    for command in ("start", "stop", "status", "list", "check", "backup"):
        sub.add_parser(command)
    imp = sub.add_parser("import")
    imp.add_argument("folder")
    imp.add_argument("--run-id")
    proc = sub.add_parser("process")
    proc.add_argument("file")
    proc.add_argument("--run-name", default="study1")
    proc.add_argument("--inspect", action="store_true")
    proc.add_argument("--approve-external-processing", action="store_true")
    restore = sub.add_parser("restore")
    restore.add_argument("backup", type=Path)
    args = parser.parse_args()
    if args.command == "process" and not (args.inspect or args.approve_external_processing):
        parser.error("Inspect first, then use --approve-external-processing only with company data approval.")
    prepare()
    if args.command == "start":
        run("up", "-d", "--build", "--wait", "--wait-timeout", "180", "web")
        print("Open http://127.0.0.1:8000 — the bundled insulin analysis is loaded on first launch.")
    elif args.command == "stop":
        run("down")
        print("Stopped. Database and processing volumes have been preserved.")
    elif args.command == "status":
        run("ps")
    elif args.command in ("list", "check"):
        run("run", "--rm", "--build", "web", "python", "db_manage.py", args.command)
    elif args.command == "import":
        command = ["run", "--rm", "--build", "web", "python", "db_manage.py", "import", local_child("imports", args.folder)]
        if args.run_id:
            command.extend(["--run-id", args.run_id])
        run(*command)
        run("up", "-d", "--force-recreate", "--wait", "web")
    elif args.command == "process":
        if not re.fullmatch(r"[A-Za-z0-9_-]{1,60}", args.run_name):
            parser.error("run-name must be 1-60 letters, numbers, underscores or hyphens")
        command = ["run", "--rm", "--build", "worker", "python", "pipeline.py", local_child("inputs", args.file),
                   "--out", "/app/work/" + args.run_name]
        command.append("--inspect" if args.inspect else "--approve-external-processing")
        run(*command)
        if not args.inspect:
            run("up", "-d", "--force-recreate", "--wait", "web")
    elif args.command == "backup":
        run("up", "-d", "--wait", "db")
        configured = dict(line.split("=", 1) for line in (ROOT / ".env").read_text().splitlines() if "=" in line)
        database = os.getenv("MEDALERT_DATABASE") or configured.get("MEDALERT_DATABASE", "medalert")
        folder = ROOT / "backups"
        folder.mkdir(exist_ok=True)
        path = folder / ("medalert-" + datetime.now(timezone.utc).strftime("%Y%m%d-%H%M%S") + "-" + secrets.token_hex(3) + ".dump")
        partial = path.with_suffix(".partial")
        with partial.open("xb") as f:
            run("exec", "-T", "db", "pg_dump", "-U", "medalert", "-d", database, "-Fc", stdout=f)
        partial.rename(path)
        print("Database backup saved: " + str(path))
    elif args.command == "restore":
        if not args.backup.is_file():
            parser.error("Backup file not found")
        run("up", "-d", "--wait", "db")
        name = "medalert_restore_" + secrets.token_hex(6)
        run("exec", "-T", "db", "createdb", "-U", "medalert", name)
        with args.backup.open("rb") as f:
            run("exec", "-T", "db", "pg_restore", "-U", "medalert", "--no-owner", "--no-acl", "--exit-on-error", "-d", name, stdin=f)
        print("Restored into NEW database " + name + "; original database unchanged. Set MEDALERT_DATABASE=" + name + " in .env, then run start.")


if __name__ == "__main__":
    try:
        main()
    except (RuntimeError, ValueError, subprocess.CalledProcessError) as exc:
        raise SystemExit(str(exc))
