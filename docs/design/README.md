# Strix compact design reference

[Open the standalone HTML](Strix-Compact.html) locally to inspect the approved layout. [Preview image](Strix-Compact.png). Both files are exact copies of the design reviewed with Archer. This is a static simulation excerpt with five August 12 decision times and a separate December 23 market comparison. No credentials, live requests or orders are involved.

## Continue the existing implementation

- For the live chart and seven-step panel, start from [tools/live_replay.html](../../tools/live_replay.html) on current main. The compact panel was introduced in bc83459. Keep the chart on the left and decisions on the right without a large introductory heading.
- Reuse the existing read-only GETs to /api/live/bars and /api/live/rook. [private_replay.py](../../tools/private_replay.py) serves the authenticated routes. [rook_view.py](../../tools/rook_view.py) projects Rook records. The active step is a display interpretation of reported activity. Preserve stale, disconnected and unknown states.
- Keep /live, original replay at / and optional /sessions separate. See [session comparison](../rook-session-comparison.md). Do not replace the live template with this HTML or introduce another polling loop.
- The example's estimated volume profile, POC, VWAP, simulated position metrics and authored commentary are illustrative. Confirm availability and timestamp alignment before showing any of them in the connected UI. Keep strategy and execution in Shell.
