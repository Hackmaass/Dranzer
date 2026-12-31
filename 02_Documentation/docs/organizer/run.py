"""Print the master prompt, isolate ownership and run reproducible offline checks."""
import argparse
from pathlib import Path
import re
import subprocess
import tempfile

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
PREFIX = {"claude": "C", "gpt": "G"}
DEFAULT_BASE = "origin/feat/nivaran-organizer-first"
PATHS = {
    "claude": ("frontend/admin-web/", "frontend/citizen-app/", "docs/organizer/claude/"),
    "gpt": ("backend/", "database/migrations/", "docs/organizer/gpt/"),
}


def git(*args):
    return subprocess.check_output(["git", *args], cwd=ROOT, text=True)


def scope(role, base):
    start = git("merge-base", base, "HEAD").strip()
    # Includes committed work plus staged and unstaged changes. No rename shortcuts.
    paths = set(git("diff", "--no-renames", "--name-only", "-z", start).split("\0"))
    paths.update(git("ls-files", "-o", "--exclude-standard", "-z").split("\0"))
    bad = sorted(p for p in paths if p and not p.startswith(PATHS[role]))
    if bad:
        raise SystemExit("Review out-of-scope paths before continuing\n" + "\n".join(bad))
    print(f"{role} scope OK against {start[:12]}", flush=True)


def prompt(role, packet):
    doc = (HERE / (role.upper() + ".md")).read_text(encoding="utf-8")
    if packet:
        parts = re.split(r"(?m)(?=^## [CG]\d+ )", doc)
        selected = [x for x in parts if x.startswith("## " + packet.upper() + " ")]
        if len(selected) != 1 or not packet.upper().startswith(PREFIX[role]):
            raise SystemExit("Unknown packet for this agent")
        doc = parts[0] + "\nExecute only the selected packet in this run.\n\n" + selected[0]
    print((HERE / "CONTRACT.md").read_text(encoding="utf-8"), doc, sep="\n")


def run(folder, *args):
    print(f"[{folder}] " + " ".join(args), flush=True)
    subprocess.run(list(args), cwd=ROOT / folder, check=True)


def check(role):
    if role == "claude":
        run("frontend/admin-web", "npm", "run", "build")
        run("frontend/citizen-app", "npx", "--no-install", "tsc", "--noEmit")
        print("Build checks only. Record device and browser tests separately.")
        return
    with tempfile.TemporaryDirectory() as temp:
        prefix = ("uv", "run", "--frozen", "python")
        commands = [
            ("-m", "pytest", "-q", "--basetemp", str(Path(temp) / "pytest")),
            ("scripts/run_migrations.py", "--check"),
            ("scripts/preflight_check.py",),
            ("-m", "evals.eval_suite", "--strict", "--json-out", str(Path(temp) / "gates.json")),
            ("-m", "evals.field_check"),
            ("-m", "evals.routing_replay"),
        ]
        for cmd in commands:
            run("backend", *prefix, *cmd)
    print("Local checks only. Read the abstentions. Hardware, cloud and Postgres remain separate.")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", choices=("prompt", "scope", "check"))
    parser.add_argument("agent", choices=tuple(PATHS))
    parser.add_argument("packet", nargs="?")
    parser.add_argument("--base", default=DEFAULT_BASE)
    args = parser.parse_args()
    if args.command == "prompt":
        prompt(args.agent, args.packet)
        return
    if args.packet:
        parser.error("Only prompts accept a packet ID")
    scope(args.agent, args.base)
    if args.command == "check":
        check(args.agent)
        scope(args.agent, args.base)


if __name__ == "__main__":
    main()
