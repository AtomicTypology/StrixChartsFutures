# Standalone Rook replay build plan

Build in StrixChartsFutures on main. The first milestone is one offline ES replay that lets Archer inspect a level, see the depth and trade response, and understand what Rook saw at a recorded entry. The app gets its own private URL and login after the offline workflow passes. The existing recorder and Render board stay outside the build.

## Feedback checkpoints

At the end of each numbered phase, stop and show Archer the working result or verification evidence, along with any open decisions. Wait for feedback and explicit approval before starting the next phase. If feedback calls for changes, make them within the current phase and show the revised result for review.

## Build order

- [ ] **1. Validate one replay package.** Use the uploaded Nov 10 ESZ26 price-level arrays for the first real heatmap and DOM, and the saved ProjectX seconds for time alignment. Verify quarter-point ticks, UTC origin, source and contract metadata, best bid/ask agreement, and gap handling. The current alignment is inferred from matching price changes. Record that provenance in the fixture. Keep raw archives private and outside Git. Dec 7 ProjectX provides a separate trades-and-top-of-book test case.
- [ ] **2. Add a read-only replay input.** Make the cursor the shared clock for candles, heatmap, DOM, and overlays. Support play, pause, step, and seek. Start with the uploaded one-second snapshots. Test that a seek gives the same view as playing to that timestamp and that the app uses only data available at that point.
- [ ] **3. Build the clean default Strix view.** Put the fixed prior-session volume profile and its D, P, b, double-distribution, or unclear label on the left. Draw prior POC, VAH, and VAL, plus the chosen day levels. Keep the DOM on the right. Clicking a level gives the nearby liquidity bands full contrast and dims the rest, while prominent distant depth remains visible. Keep color scaling stable during playback. Show today's developing profile and shape as an optional overlay. Prior profiles require a verified previous-session volume-at-price file for the same contract and explicit session boundaries. Leave them unavailable until sourced. Keep footprint, trade bubbles, VWAP, volume, delta, CVD, moving averages, and drawings accessible where supported.
- [ ] **4. Add the Rook review layer.** Match an entry and exit to the same recording by contract and timestamp. Plot Rook entries and exits on the chart at their recorded timestamps and prices. Show a saved Caster exhaustion marker when present. Add optional Possible Exhaustion, Possible Absorption, and Potential Trap markers tied to the active price level and the evidence available at the replay cursor. Show the supporting trades, depth, and price response on selection. If later action confirms or invalidates a candidate, show that change when it becomes observable in replay. Keep recorded trade and Caster events visibly distinct from inferred candidates. The Nov 10 visual proves recorded depth. The matching Rook and Caster events still need verification. If they are unavailable, use another session for the first complete review.
- [ ] **5. Host privately, then add product login.** Publish the standalone app with private access and read-only replay retrieval. Add the app's own login and authorize replay-file access server-side. Keep archive credentials out of the browser. Verify a signed-out request cannot fetch a recording.

- [ ] **6. Add live mode to the same workspace.** Start with read-only ProjectX trades and best bid/ask once live access is approved. Add live DOM and the liquidity heatmap after a multi-level feed is verified. Reuse the chart, profile references, and click-to-focus controls. Label Live and Replay clearly, show connection and stale-data state, and rebuild the book after a disconnect before showing depth again.

## Space for Level 2 and MBO

Keep three capabilities in the replay input contract so the chart can use better data without replacing the view:

| Capability | Data supplied to the app | What it can display |
|---|---|---|
| Trades plus top of book | Trades, best bid and ask | Candles, tape, and best quotes |
| Level 2 / market by price | Recorded snapshots or ordered updates keyed by price and side | Multi-level DOM and liquidity heatmap |
| MBO / market by order | Order IDs, event order, order actions and sizes, and starting state | The same aggregated views, plus order-level analysis where supported |

The uploaded Nov 10 arrays go through the price-level snapshot path. A future raw MBO adapter, from Databento or Rithmic, should preserve order events and derive price-level snapshots for the same renderer. Before calling a raw feed usable, check initial book state, sequence continuity, resets, and gaps. Resume a reconstructed book only when there is a valid starting state. A one-second snapshot supports the visual prototype and sets the time resolution for what we can claim about the book.

## First acceptance check

Open the replay and pause before a verified Rook entry. Identify the prior profile shape and reference levels, click the active level, see recorded trades and liquidity around it, and confirm the DOM agrees with the cursor. Step forward to the recorded decision. Verify that missing inputs are visible as unavailable and that optional Strix tools remain reachable.

The first implementation task is the Nov 10 fixture and replay clock. No feed connection or dependency installation is part of this draft.
