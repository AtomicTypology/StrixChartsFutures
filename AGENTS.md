# Strix / Rook session instructions

Read this on every new session, including resumed chats and context resets.

## Ownership

- StrixChartsFutures owns read-only charting, replay, DOM, heatmaps and overlays. It does not define trading rules or execute orders.
- [AtomicAutomatic-Shell](https://github.com/promptcreative/atomicautomatic-shell) owns the Rook method, approved decisions, strategy research, testing, management and execution. Its current main branch is the authority, not a Strix recap, historical P&L, the running engine or chat memory.
- See [the integration boundary](docs/rook-session-comparison.md). Define and test rules in Shell; document shared fields, timestamps and units in both repos. Do not change order paths from Strix.

## Required research startup

Before proposing, running, reviewing or interpreting any Rook strategy test, including a replay with strategy implications:

1. From the Strix root run `python tools/rook_context.py` (or `python3`). If Shell is not in a recognized sibling directory, set `ROOK_SHELL_PATH` to its synced local checkout. This reads the current Shell main revision, confirms freshness and invokes Shell's existing decision brief with its source-integrity check. It does not clone, pull, install, download market data or run strategy tests.
2. In connector-only sessions without a local checkout, resolve Shell main to its current commit and read the canonical files from that same revision. Follow Shell's AGENTS.md connector-only procedure. Verify the master handoff's 13 source paths and hashes (UTF-8 LF) and the complete D1–D6 / management grid. If unable to verify, stop research; do not substitute chat memory or a recap.
3. Read Shell's AGENTS.md, GOAL.md, ROOK_MASTER_STATUS.md, the linked evidence and grid, `.claude/skills/rook-strategy-auditor/SKILL.md`, `docs/knowledge/ROOK_WALK_RESEARCH_LEDGER.md` and `docs/knowledge/EXPERIMENT_REGISTER.md`. Check newer decisions and commits; reconcile conflicts before testing.
4. State the verified revision, current approved baseline, closed decisions, open question and next approved step before suggesting a test. Preserve the whole-session sequence: context/first trade, entry decision, management and exit/next opportunity; do not reopen closed decisions or replace the method with an isolated signal. Use only evidence observable at the decision timestamp. Separate hand-walk intentions, simulated results and execution history.
5. Follow Shell's approval and evidence rules. Stop before any unapproved new test, code change, data download, deployment or strategy optimization. Update Shell's handoff and ledger together when decisions change; never maintain a second strategy authority in Strix.

A failed startup or a conflicting/missing source means **STOP ROOK RESEARCH** until reconciled. Purely visual/platform work may continue within its approved scope; do not infer trading decisions from it. Never ask Archer to reconstruct prior work without first checking canonical evidence. Re-run the brief after context loss or a change to Shell main.

This is a session/research guard, not a broker or trading-runtime gate.
