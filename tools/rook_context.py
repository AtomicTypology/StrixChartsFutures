"""Read-only gate for Strix research using Shell's canonical decision brief."""
from __future__ import annotations

import os
from pathlib import Path
import re
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]
SUCCESS = "ROOK DECISION HANDOFF · ROOK_MASTER_STATUS.md · sources verified"
STOP = "STOP ROOK RESEARCH"
SHELL_ORIGIN = re.compile(
    r"(?:https://github\.com/|git@github\.com:|ssh://git@github\.com/)"
    r"promptcreative/atomicautomatic-shell(?:\.git)?/?", re.I
)


class ContextError(Exception):
    pass


def locate_shell() -> Path:
    override = os.environ.get("ROOK_SHELL_PATH")
    if override:
        return Path(override).expanduser().resolve()
    for name in ("atomicautomatic-shell", "AtomicAutomatic-Shell", "Automatic_Shell"):
        candidate = ROOT.parent / name
        if candidate.is_dir():
            return candidate.resolve()
    raise ContextError("Canonical Shell checkout not found; set ROOK_SHELL_PATH or use the verified connector-only procedure in AGENTS.md.")


def git(repo: Path, *args: str) -> str:
    try:
        result = subprocess.run(
            ["git", "-C", str(repo), *args], capture_output=True, text=True,
            encoding="utf-8", errors="replace", timeout=15,
            env={**os.environ, "GIT_TERMINAL_PROMPT": "0"},
        )
    except (OSError, subprocess.TimeoutExpired):
        raise ContextError("Cannot verify Shell Git revision; check Git and connectivity.") from None
    if result.returncode:
        raise ContextError("Cannot verify Shell Git revision; check checkout, authentication and connectivity.")
    return result.stdout.strip()


def verify_checkout(repo: Path) -> str:
    if not repo.is_dir() or Path(git(repo, "rev-parse", "--show-toplevel")).resolve() != repo.resolve():
        raise ContextError("ROOK_SHELL_PATH must point to the canonical repository root.")
    if not SHELL_ORIGIN.fullmatch(git(repo, "remote", "get-url", "origin")):
        raise ContextError("Shell origin is not promptcreative/atomicautomatic-shell.")
    if git(repo, "rev-parse", "--abbrev-ref", "HEAD") != "main":
        raise ContextError("Shell must be on main.")
    if git(repo, "status", "--porcelain", "--untracked-files=no"):
        raise ContextError("Shell has uncommitted tracked changes; reconcile before research.")
    head = git(repo, "rev-parse", "HEAD")
    remote = git(repo, "ls-remote", "--heads", "origin", "refs/heads/main").split()
    if not re.fullmatch(r"[0-9a-f]{40}", head) or remote != [head, "refs/heads/main"]:
        raise ContextError("Shell checkout differs from current origin/main; sync and retry. No automatic pull.")
    return head


def read_brief(repo: Path) -> str:
    script = repo / "scripts/session_brief.py"
    if not script.is_file():
        raise ContextError("Canonical session_brief.py is missing.")
    try:
        result = subprocess.run(
            [sys.executable, "-I", str(script), str(repo)], cwd=repo,
            capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=20,
        )
    except (OSError, subprocess.TimeoutExpired):
        raise ContextError("Canonical session brief failed to start.") from None
    # The upstream script can return exit 0 even for a STOP diagnostic.
    if result.returncode or result.stdout.splitlines()[:1] != [SUCCESS]:
        reason = result.stdout.splitlines()[0] if result.stdout.startswith(STOP) else "Canonical brief did not verify its sources."
        raise ContextError(reason.removeprefix(STOP + " · "))
    return result.stdout.rstrip()


def main() -> int:
    try:
        repo = locate_shell()
        revision = verify_checkout(repo)
        brief = read_brief(repo)
    except ContextError as exc:
        print(f"{STOP} · {exc}")
        print("Reconcile the canonical sources in Shell; no research fallback. See Strix AGENTS.md.")
        return 1
    print(f"Shell origin/main verified · {revision}")
    print(brief)
    print("\nBefore research: follow Shell AGENTS.md, GOAL.md, linked evidence, auditor, ledger and experiment register. Check for superseding decisions. Strix stays read-only.")
    return 0


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    raise SystemExit(main())
