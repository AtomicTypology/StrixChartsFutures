# VIX expected move in the private live view

The live page calculates prior ES daily close × prior VIX close / 1600.
Cboe supplies VIX daily history; Yahoo Finance ES=F supplies the continuous futures daily close.
The dates must match and precede the displayed session. Current-session values are excluded.
This is an approximate ES range; the feed daily close can be settlement and continuous-contract rolls can differ from the recorder contract.
It is a daily range available overnight, not a separately calibrated overnight range.

Levels freeze after a successful calculation for the session. A source failure shows pending and retries after five minutes, without blocking recorder bars. Old-session levels are never reused for a new session.
The side panel shows the source date, closing VIX, distance in points and percent, boundaries, and current displacement from the prior close.
The chart-fit checkbox defaults on and remembers the browser preference.

Validation: five unit tests covering prior-only data, weekend dating, source date mismatches, stale/nonfinite data, and session rollover; Python compilation and JavaScript syntax checks.

Hosting: the service runtime was still Free when inspected on December 11, despite its build plan being Starter. A runtime instance upgrade is required to eliminate Free-plan idle spin-down. Changing application code alone does not upgrade it. Recorder service configuration is untouched.
