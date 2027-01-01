# Rook session comparison

## Where changes belong

- [StrixChartsFutures](https://github.com/AtomicTypology/StrixChartsFutures/blob/main/docs/rook-session-comparison.md) owns the charting package, new liquidity heatmaps, DOM, replay controls and visual overlays. Its Render service, `strix-rook-replay`, serves the read-only chart and replay.
- [AtomicAutomatic-Shell](https://github.com/promptcreative/atomicautomatic-shell/blob/main/docs/knowledge/STRIX_ROOK_LIVE_HANDOFF.md) owns trading methodology, signal definitions, strategy tests, trade management and execution. Its Render service, `atomicautomatic`, provides Rook status at `/live/rook` and the separate `/today` board.

For a feature that spans both repositories, define and test the rule in AtomicAutomatic-Shell. Document the shared fields, timestamps and units in both places. Strix displays the result and labels simulations separately. For example, Rook determines when an exhaustion condition fires and Strix marks it on the heatmap. Strix must remain read-only and independent of the order path.

The private server reads the existing feed origin's /live/rook endpoint by GET every 15 seconds, backing off on errors. Only the projected session is held in memory. A restart loses earlier observations beyond Rook's rolling window. The events are recorded decisions and trades. The view cannot infer every unreported VT or RSI candidate or confirm broker fills.

Build a private file outside both repositories using a local Rook checkout with its saved session inputs.

    python tools/build_sessions.py /path/to/rook YYYY-MM-DD YYYY-MM-DD -o /private/review.html

Supply --flow /private/projectx_flow and --contract CONTRACT_ID for days on the same verified ES contract. Each day directory needs depth.jsonl.gz and quotes.jsonl.gz in recorder format. Verify that the contract matches the bar source before building. Only type 1/2 multi-level data after a reset is used. A gap over three seconds requires a new reset. Each displayed sample needs fresh best-quote agreement. This is a two-minute close sample, not a tick-by-tick reconstruction. Top-of-book data alone cannot qualify. Other archive formats require separate adapters.

The offline page includes private session data. Keep it outside Git. Open the file directly or configure ROOK_SESSIONS_HTML to its trusted server-side path for the authenticated /sessions route. The original replay remains at /. The comparison uses the local daily replay engine with profile_advisory enabled and no fill synchronization to recorded trades. Historical snapshots are limited to the events available when captured. The simulation uses the saved bars and gamma. Depth is observational only.

## Reviewing a trade

The comparison opens in Review, fitted to the trades. Select a card to focus the chart or select Full day for all bars. The left list and right detail panel scroll independently. Wheel zooms the time axis, dragging pans the chart, and dragging the price scale changes the vertical zoom. Follow resumes automatic scrolling.

Replay from 3 bars before entry sets the clock six minutes before entry on a continuous two-minute tape. Press Play to advance. Walk forward starts from the first close. Only events at or before the displayed close are visible in playback. Review restores completed outcomes. Open P&L uses bar closes. Best and worst excursions exclude the entry and exit bars' extremes because the sequence of executions within those bars is unknown. The historical snapshot can include a planned stop distance without actual stop changes. The simulation displays initial and adjusted stops from the engine. All time labels use New York time.

## Compact live view

The authenticated `/live` page keeps the chart and seven-step guide together. The Replay link opens the original separate `/` route. The optional private comparison remains at `/sessions`. No replay data is bundled with the live view.

The highlight describes available records. A reported position opens management, otherwise the last non-shadow call opens entry review and a recorded exit opens exit review. The guide leaves the highlight unset on missing, stale, disconnected or incomplete activity. Manual expansion only changes the view. No step number, prospective branch, fill confirmation or strategy decision is generated for Rook.

The current bar projection contains two-minute OHLC only. Keep the simulated volume profile, developing POC and hypothetical watch commentary out of the live page unless supplied by verified data. Maintain distinct feed and Rook timestamps.

### Compact recorded replay

From the Strix root, with the private Shell checkout beside it, run

```sh
python tools/build_sessions.py ../atomicautomatic-shell 2026-12-16 2026-12-23 --recorded-only -o ../Strix-Replay.html
```

Keep the generated HTML private. This example uses Shell 72b9720 and embeds two-minute ES candles aggregated from data/ticks_1m, the prior POC and recorded events from docs/replays/snapshots, and projected ES levels from data/zerogex. No strategy is run in recorded-only mode. The seven prompts come from the live template at build time. Walk forward restarts at the first close. Review reveals the day. The tree tracks the latest non-shadow event independent of trade filters. A recorded event does not verify a broker fill.

Gamma is aligned by saved observation time in New York, at or before each close, with a two-minute age limit. Missing levels show a dash. Timing of actual delivery and historical projection basis availability are unverified. The rail follows the playback cursor. Off-scale levels remain in the rail. Rook coverage can end before price coverage.

### December 30 combined reconstruction

Run `python tools/build_sessions.py ../atomicautomatic-shell 2026-12-23 2026-12-16 --combined -o ../Strix-Replay.html` to open December 23 in Review. This reads saved fills and decisions from Shell 72b9720 under docs/replays/results/2026-12-30/round3/combined.json and checks count and net against daily.csv. No strategy runs. Recorded events remain a separate selection. Archived times appear on the first two-minute close at or after the event. A trade contributes net after its final exit. The gold marker shows the main exit before the runner.

Prior value uses day_shape.prior. Overnight VWAP uses volume-weighted two-minute typical prices before 09:30. Opening range covers 09:30–10:00 ET. Day high and low follow the replay cursor. Select a level to include it on the price scale.

### Compact D+A replay

Build the private file with `python tools/profile_replay.py ../atomicautomatic-shell ../Strix-Live-Replay.html`. The builder uses Shell c20d9a6, under `docs/replays/results/2026-12-31/d35`. Keep the generated page outside git. The plan selector switches between four saved timelines at the same ET minute. The default is November 5 at 09:36 in D+A. August 12 remains a separate walkthrough.

Each plan's JSON supplies decisions and simulated fills. The builder checks daily and overall USD net and counts. Signal annotations match the saved day, time, side, entry and stop. D shows both closes, the overnight and prior value boundaries, two-minute NY VWAP and cumulative delta. A identifies the pullback extreme and missed first close. The one-minute chart VWAP can differ from signal VWAP. Entry and exit prices are ES points, size is MES contracts, and net posts when the last contract exits. No rule runs and no live feed is connected.
