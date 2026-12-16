#!/usr/bin/env bash
# Read-only: surface the approved Rook handoff or the STOP reason.
# Exit zero to deliver the diagnostic as session context; the helper itself
# returns nonzero on STOP. No strategy work may proceed after a failed check.
cd "${CLAUDE_PROJECT_DIR:-$(cd "$(dirname "$0")/../.." && pwd)}" || exit 1
if command -v python3 >/dev/null 2>&1; then
  python3 tools/rook_context.py || true
elif command -v python >/dev/null 2>&1; then
  python tools/rook_context.py || true
else
  echo "STOP ROOK RESEARCH · Python unavailable. Follow AGENTS.md; no fallback to historical research."
fi
