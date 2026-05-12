#!/usr/bin/env python3
"""
daily_builder.py

Builds one app per day using Claude Code, then publishes to GitHub and emails a status report.
Cron: 0 9 * * * cd /home/martin/claude/daily-app-builder && python3 daily_builder.py >> logs/$(date +\%Y-\%m-\%d).log 2>&1
"""

import sys
import json
import datetime
import subprocess
import argparse
from pathlib import Path

BASE_DIR = Path(__file__).parent
APPS_DIR = BASE_DIR / "apps"
LOG_FILE = BASE_DIR / "builds.jsonl"
LOGS_DIR = BASE_DIR / "logs"
GITHUB_REPO = "MartinJohannessen/daily-app-builder"
NOTIFY_EMAIL = "martin.jodd@gmail.com"

CLAUDE = "claude"


def run_claude(prompt: str, allow_tools: bool = False, cwd: Path = None):
    cmd = [CLAUDE]
    if allow_tools:
        cmd.append("--dangerously-skip-permissions")
    cmd += ["-p", prompt]
    result = subprocess.run(cmd, capture_output=True, text=True, cwd=cwd, timeout=660)
    return result.returncode, result.stdout


def run(cmd: list, cwd: Path = None, check: bool = False):
    return subprocess.run(cmd, cwd=cwd, capture_output=True, text=True, check=check)


# ── Idea generation ───────────────────────────────────────────────────────────

def past_ideas() -> set:
    if not LOG_FILE.exists():
        return set()
    names = set()
    for line in LOG_FILE.read_text().splitlines():
        try:
            names.add(json.loads(line)["name"].lower())
        except (json.JSONDecodeError, KeyError):
            pass
    return names


def generate_idea(day: int, used: set) -> dict:
    avoid = "\n".join(f"- {n}" for n in list(used)[-40:]) or "None yet"
    prompt = f"""You are generating an app idea for day {day} of a 365-day daily app building challenge.

Already built (do not repeat):
{avoid}

Generate one fresh, creative, completable app idea. Rules:
- No external APIs requiring signup or auth tokens
- Fully buildable in a single automated Claude Code session (~10 min)
- Vary the type: CLI tools, terminal games, web apps, scripts, REST APIs, utilities, data tools
- Be specific — not "a todo app" but "a terminal todo app with priorities, due dates, and color-coded output"
- Prefer ideas that produce something visually interesting or genuinely useful

Reply with valid JSON only (no markdown fences, no explanation):
{{
  "name": "Short App Name",
  "type": "CLI|web|game|script|API|utility",
  "stack": ["python"],
  "description": "One clear sentence describing what it does.",
  "prompt": "Complete build prompt for Claude Code. Specify every feature, file structure, libraries to use, edge cases, and how to run it. Be exhaustive."
}}"""

    code, output = run_claude(prompt)
    if code != 0:
        raise RuntimeError(f"Idea generation failed (exit {code})")

    text = output.strip()
    if "```" in text:
        text = text.split("```")[1].lstrip("json").strip()

    return json.loads(text)


# ── Build ─────────────────────────────────────────────────────────────────────

def build_app(idea: dict, dest: Path) -> bool:
    dest.mkdir(parents=True, exist_ok=True)
    prompt = (
        idea["prompt"]
        + "\n\nAlso create a README.md with: what the app does, "
        "how to install dependencies, and how to run it."
    )
    code, _ = run_claude(prompt, allow_tools=True, cwd=dest)
    return code == 0


# ── GitHub publishing ─────────────────────────────────────────────────────────

def github_available() -> bool:
    r = run(["gh", "auth", "status"])
    return r.returncode == 0


def ensure_git_repo() -> bool:
    """Initialize git repo and set remote if not already done."""
    git_dir = BASE_DIR / ".git"
    if not git_dir.exists():
        run(["git", "init", "-b", "main"], cwd=BASE_DIR)
        run(["gh", "auth", "setup-git"], cwd=BASE_DIR)
        run(["git", "remote", "add", "origin",
             f"https://github.com/{GITHUB_REPO}.git"], cwd=BASE_DIR)
        print("  git: initialized repo")
    return True


def regenerate_index(records: list) -> None:
    """Rewrite README.md from build log."""
    total = len(records)
    successes = sum(1 for r in records if r.get("success"))
    filled = int(total / 365 * 30)
    bar = "█" * filled + "░" * (30 - filled)

    lines = [
        "# 365 Apps in 365 Days",
        "",
        f"**Progress:** `{bar}` {total}/365  ({successes} succeeded)",
        "",
        "| Day | Date | Name | Type | Stack | Status |",
        "|-----|------|------|------|-------|--------|",
    ]
    for r in reversed(records):
        status = "✓" if r.get("success") else "✗"
        stack = ", ".join(r.get("stack", []))
        app_dir = r.get("dir", "")
        name_link = f"[{r['name']}](apps/{app_dir})" if app_dir else r["name"]
        lines.append(
            f"| {r['day']} | {r['date']} | {name_link} | {r['type']} | {stack} | {status} |"
        )

    (BASE_DIR / "README.md").write_text("\n".join(lines) + "\n")


def publish_to_github(dest: Path, idea: dict, day: int) -> bool:
    ensure_git_repo()

    # Stage the new app and updated index/log
    run(["git", "add", str(dest.relative_to(BASE_DIR)),
         "README.md", "builds.jsonl"], cwd=BASE_DIR)

    msg = f"Day {day:03d}: {idea['name']} [{idea['type']}]"
    r = run(["git", "commit", "-m", msg], cwd=BASE_DIR)
    if r.returncode != 0:
        print(f"  git commit failed: {r.stderr.strip()}")
        return False

    r = run(["git", "push", "-u", "origin", "main"], cwd=BASE_DIR)
    if r.returncode != 0:
        print(f"  git push failed: {r.stderr.strip()}")
        return False

    print(f"  Published → https://github.com/{GITHUB_REPO}")
    return True


# ── Email notification ────────────────────────────────────────────────────────

def send_email(day: int, idea: dict, build_ok: bool, push_ok: bool) -> None:
    """Send build status email via claude + Gmail MCP."""
    status_word = "succeeded" if build_ok else "FAILED"
    subject = f"Day {day}/365 {'✓' if build_ok else '✗'} {idea['name']}"
    github_url = f"https://github.com/{GITHUB_REPO}/tree/main/apps" if push_ok else "(not pushed)"

    body = f"""Day {day}/365 build {status_word}.

App: {idea['name']}
Type: {idea['type']}
Stack: {', '.join(idea['stack'])}
Description: {idea['description']}

{"GitHub: " + github_url if push_ok else "Build failed — check logs for details."}
"""

    prompt = (
        f"Send an email using Gmail MCP to {NOTIFY_EMAIL} "
        f"with subject: {subject!r} "
        f"and body:\n\n{body}"
    )
    code, _ = run_claude(prompt, allow_tools=True)
    if code != 0:
        print("  Email: failed to send (Gmail MCP may not be configured)")
    else:
        print(f"  Email: sent to {NOTIFY_EMAIL}")


# ── Logging / summary ─────────────────────────────────────────────────────────

def next_day_number() -> int:
    if not LOG_FILE.exists():
        return 1
    return sum(1 for l in LOG_FILE.read_text().splitlines() if l.strip()) + 1


def load_records() -> list:
    if not LOG_FILE.exists():
        return []
    return [json.loads(l) for l in LOG_FILE.read_text().splitlines() if l.strip()]


def log_result(record: dict) -> None:
    LOG_FILE.parent.mkdir(parents=True, exist_ok=True)
    with LOG_FILE.open("a") as f:
        f.write(json.dumps(record) + "\n")


def print_summary(records: list) -> None:
    if not records:
        print("No builds yet.")
        return
    total = len(records)
    successes = sum(1 for r in records if r.get("success"))
    print(f"\n{'='*52}")
    print(f"  Progress: {total}/365  |  {successes} ok  |  {total - successes} failed")
    print(f"{'='*52}")
    for r in records[-10:]:
        status = "✓" if r.get("success") else "✗"
        print(f"  Day {r['day']:3d}  {status}  [{r['type']:8s}]  {r['name']}")
    if total > 10:
        print(f"  ... and {total - 10} earlier builds")


# ── Main ──────────────────────────────────────────────────────────────────────

def main():
    parser = argparse.ArgumentParser(description="Build one app per day with Claude Code")
    parser.add_argument("--day", type=int, help="Override day number")
    parser.add_argument("--dry-run", action="store_true", help="Generate idea only, skip build")
    parser.add_argument("--no-push", action="store_true", help="Skip GitHub push")
    parser.add_argument("--no-email", action="store_true", help="Skip email notification")
    parser.add_argument("--summary", action="store_true", help="Show build history and exit")
    args = parser.parse_args()

    if args.summary:
        print_summary(load_records())
        return

    if subprocess.run(["which", CLAUDE], capture_output=True).returncode != 0:
        sys.exit(f"Error: '{CLAUDE}' not found. Install Claude Code first.")

    today = datetime.date.today().isoformat()
    day = args.day or next_day_number()

    print(f"=== Day {day}/365  ({today}) ===\n")
    print("Generating app idea...")

    try:
        idea = generate_idea(day, past_ideas())
    except Exception as e:
        sys.exit(f"Failed to generate idea: {e}")

    print(f"  Name:  {idea['name']}")
    print(f"  Type:  {idea['type']}")
    print(f"  Stack: {', '.join(idea['stack'])}")
    print(f"  Desc:  {idea['description']}")

    if args.dry_run:
        print("\n[dry-run] Skipping build. Build prompt:\n")
        print(idea["prompt"])
        return

    slug = idea["name"].lower().replace(" ", "-").replace("/", "-").replace("\\", "-")[:50]
    dest = APPS_DIR / f"day{day:03d}-{today}-{slug}"

    print(f"\nBuilding → {dest.name}")
    print("(Claude Code running — may take several minutes)\n")

    LOGS_DIR.mkdir(exist_ok=True)
    build_ok = build_app(idea, dest)

    record = {
        "day": day,
        "date": today,
        "name": idea["name"],
        "type": idea["type"],
        "stack": idea["stack"],
        "description": idea["description"],
        "dir": dest.name,
        "success": build_ok,
    }
    log_result(record)
    records = load_records()

    status = "Done" if build_ok else "Failed"
    print(f"\n{status}: {idea['name']} → {dest}")

    # Publish
    push_ok = False
    if not args.no_push:
        if github_available():
            print("\nPublishing to GitHub...")
            regenerate_index(records)
            push_ok = publish_to_github(dest, idea, day)
        else:
            print("\nGitHub: skipped (run 'gh auth login' to enable)")

    # Notify
    if not args.no_email:
        print("Sending email report...")
        send_email(day, idea, build_ok, push_ok)

    print_summary(records)


if __name__ == "__main__":
    main()
