"""Read-only, single-session projection. Never forward raw account or order records."""
from datetime import datetime, UTC
import json
import math
from threading import Lock, Event
from urllib.parse import urljoin
from zoneinfo import ZoneInfo

ET = ZoneInfo("America/New_York")


def fields(row, names):
    return {key: value for key in names.split()
            if isinstance(value := row.get(key), (str, int, float))
            and (not isinstance(value, float) or math.isfinite(value))}


def stamp(day, value):
    value = str(value)
    dt = datetime.fromisoformat(value if len(value) > 8 else day + "T" + value)
    return (dt if dt.tzinfo else dt.replace(tzinfo=ET)).astimezone(ET).isoformat()


class Timeline:
    def __init__(self):
        self.day = None
        self.events = {}
        self.gap = False

    def merge(self, data):
        day = data["day"]
        if day is None and not any(data.get(k) for k in ("open", "calls", "notes", "taken")):
            if self.day:
                raise ValueError("lost session")
            return fields(data, "plan mode")
        datetime.strptime(day, "%Y-%m-%d")
        if self.day and day < self.day:
            raise ValueError("older session")
        same = self.day == day
        events = self.events.copy() if same else {}
        gap = same and self.gap
        calls = data.get("calls") or []
        if len(calls) >= 30 and not any(("call", c["key"]) in events for c in calls):
            gap = True
        for c in calls:
            event = fields(c, "decision price setup side name reason profile_context")
            events["call", c["key"]] = dict(event, time=stamp(day, c["time"]), source="call")
        for n in data.get("notes") or []:
            key = tuple(n.get(k) for k in ("time", "what", "side", "name"))
            events["note", key] = dict(fields(n, "price side name text"), time=stamp(day, n["time"]),
                                       source="note", decision=str(n.get("what", "note")).upper())
        for t in data.get("taken") or []:
            key = tuple(t.get(k) for k in ("time", "setup", "side"))
            row = fields(t, "setup side price shadow profile_context")
            lean = (t.get("review") or {}).get("shape_lean") or {}
            row.setdefault("profile_context", lean.get("at_entry") or "unavailable")
            events["trade", key] = dict(row, time=stamp(day, t["time"]), source="trade", decision="ENTRY")
            if t.get("exit_time"):
                events["exit", key] = dict(fields(t, "setup side pts shadow exit_reason"),
                                           price=t.get("exit"), time=stamp(day, t["exit_time"]),
                                           source="trade", decision="EXIT")
        profile = (data.get("v10") or {}).get("profile_context") or {}
        result = fields(data, "day plan mode")
        result.update(profile=fields(profile, "long short"), gap=gap,
                      position=fields(data.get("open") or {}, "setup entry side entry_time") or None,
                      fed=(data.get("engine") or {}).get("fed_through"),
                      events=sorted(events.values(), key=lambda x: x["time"]))
        self.day, self.events, self.gap = day, events, gap
        return result


class RookReader:
    def __init__(self, feed, opener):
        self.url = urljoin(feed, "/live/rook")
        self.opener = opener
        self.timeline = Timeline()
        self.lock = Lock()
        self.stop = Event()
        self.value = {"state": "waiting"}

    def poll(self):
        try:
            with self.opener.open(self.url, timeout=5) as response:
                raw = json.loads(response.read(2_000_001))
            result = self.timeline.merge(raw)
            result.update(state="ok" if result.get("day") else "waiting", fetched=datetime.now(UTC).isoformat())
            with self.lock:
                self.value = result
            return True
        except Exception:
            with self.lock:
                self.value = dict(self.value, state="stale")
            self.timeline.gap = True
            return False

    def run(self):
        delay = 15
        while not self.stop.is_set():
            delay = 15 if self.poll() else min(120, delay * 2)
            self.stop.wait(delay)

    def read(self):
        with self.lock:
            return self.value
