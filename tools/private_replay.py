"""Single-user private replay server. Put it behind HTTPS for remote use."""
import argparse
import base64
import csv
import gzip
import io
import json
import math
import hashlib
import hmac
import os
from datetime import UTC, datetime, timedelta
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
import secrets
import time
from threading import Lock, Thread
from zoneinfo import ZoneInfo
from urllib.parse import parse_qs, urljoin, urlsplit
from urllib.request import HTTPRedirectHandler, Request, build_opener

if __package__:
    from .rook_view import RookReader
else:
    from rook_view import RookReader

LOGIN = b"""<!doctype html><html lang="en"><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Rook replay sign in</title><h1>Rook replay</h1>
<form method="post" action="/login">
<label>Access key <input name="key" type="password" required autocomplete="current-password"></label>
<button>Sign in</button></form></html>"""
COOKIE = "rook_replay"
MAX_AGE = 3600
MAX_REPLAY_BYTES = 25 * 1024 * 1024


MODE_NAV = b"""<nav aria-label="Mode" style="display:flex;gap:12px;margin:0 0 12px">
<a href="/live" style="color:#a6b4c9">Live</a><a href="/" aria-current="page" style="color:#70ddd1">Original replay - rules unverified</a></nav>"""
LIVE_FIELDS = ("open", "high", "low", "close")


def recorder_bars(payload, now):
    """Return only current ET-day market bars. Never relay events or account fields."""
    eastern = ZoneInfo("America/New_York")
    def session_day(stamp):
        local = stamp.astimezone(eastern)
        return local.date() + timedelta(days=local.hour >= 18)

    day = session_day(now)
    by_time = {}
    for row in payload.get("bars", []):
        try:
            dt = datetime.fromisoformat(str(row["time"]))
            prices = {key: float(row[key]) for key in LIVE_FIELDS}
        except (KeyError, TypeError, ValueError):
            continue
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=eastern)  # SessionTape serializes Eastern wall time.
        if dt > now or session_day(dt) != day:
            continue
        if not all(math.isfinite(value) and value > 0 for value in prices.values()):
            continue
        if not prices["low"] <= min(prices["open"], prices["close"]) <= max(prices["open"], prices["close"]) <= prices["high"]:
            continue
        by_time[dt] = {"time": dt.astimezone(UTC).isoformat(), **prices}
    all_times = sorted(by_time)
    overnight = [by_time[t] for t in all_times if
                 (t.astimezone(eastern).date() < day or
                  (t.astimezone(eastern).hour, t.astimezone(eastern).minute) < (9, 30))]
    levels = []
    if overnight:
        levels = [{"name": "Overnight high", "price": max(b["high"] for b in overnight)},
                  {"name": "Overnight low", "price": min(b["low"] for b in overnight)}]
    opening = next((by_time[t] for t in all_times if t.astimezone(eastern).strftime("%H:%M") == "09:30"), None)
    if opening:
        levels.append({"name": "NY open", "price": opening["open"]})
    commentary = []
    for item in payload.get("events", [])[-100:]:
        if not isinstance(item, dict) or item.get("kind") not in {"agent", "plan_engine", "flow", "jev", "lean_engine"}:
            continue
        try:
            stamp = datetime.fromisoformat(str(item["time"]))
        except (KeyError, ValueError):
            continue
        if stamp.tzinfo is None:
            stamp = stamp.replace(tzinfo=eastern)
        note = item.get("text")
        if isinstance(note, str) and note.strip() and stamp <= now and session_day(stamp) == day:
            commentary.append({"time": stamp.isoformat(), "kind": item["kind"], "text": note[:300]})
    times = all_times[-180:]
    state = "waiting" if not times else ("current" if (now - times[-1]).total_seconds() <= 180 else "stale")
    return {"state": state, "day": str(day), "bars": [by_time[stamp] for stamp in times],
            "levels": levels, "commentary": commentary[-7:]}


VIX_HISTORY_URL = "https://cdn.cboe.com/api/global/us_indices/daily_prices/VIX_History.csv"
ES_HISTORY_URL = "https://query1.finance.yahoo.com/v8/finance/chart/ES%3DF?interval=1d&range=1mo"


def expected_move(vix_csv, es_chart, day):
    """Match completed VIX and ES daily closes by date, never current-session data."""
    target = datetime.fromisoformat(day).date()
    closes = {}
    for row in csv.DictReader(io.StringIO(vix_csv)):
        try:
            date = datetime.strptime(row["DATE"], "%m/%d/%Y").date()
            value = float(row["CLOSE"])
        except (KeyError, TypeError, ValueError):
            continue
        if date < target and math.isfinite(value) and value > 0:
            closes[date] = value
    if not closes:
        raise ValueError("Prior VIX close unavailable")
    prior = max(closes)
    if (target - prior).days > 7:
        raise ValueError("Prior VIX close is stale")
    result = es_chart["chart"]["result"][0]
    es_close = None
    latest_es_day = None
    for stamp, value in zip(result["timestamp"], result["indicators"]["quote"][0]["close"]):
        date = datetime.fromtimestamp(stamp, UTC).astimezone(ZoneInfo("America/New_York")).date()
        if isinstance(value, (int, float)) and math.isfinite(value) and value > 0 and date < target:
            latest_es_day = max(latest_es_day, date) if latest_es_day else date
            if date == prior:
                es_close = float(value)
    if latest_es_day != prior:
        raise ValueError("Waiting for matching latest completed daily closes")
    if es_close is None:
        raise ValueError("Matching prior ES close unavailable")
    distance = es_close * closes[prior] / 1600
    return {"state": "ready", "day": day, "prior_day": str(prior), "vix": closes[prior],
            "prior_close": es_close, "percent": closes[prior] / 16, "points": distance,
            "upper": es_close + distance, "lower": es_close - distance,
            "source": "Cboe VIX close / Yahoo ES=F daily close",
            "basis": "ES continuous daily close (may be settlement); approximate ES range"}


class ExpectedMoveView:
    """Independent refresh: a slow reference source must never stop live bars."""
    def __init__(self):
        self.lock = Lock()
        self.checked = -300
        self.result = None
        self.pending = False
        self.day = None

    def read(self, day):
        with self.lock:
            if day != self.day:
                self.day, self.result, self.checked = day, None, -300
            if not self.pending and self.result is None and time.monotonic() - self.checked >= 300:
                self.pending = True
                self.checked = time.monotonic()
                Thread(target=self.refresh, args=(day,), daemon=True).start()
            return self.result or {"state": "pending", "day": day}

    def refresh(self, day):
        result = None
        try:
            opener = build_opener()  # Public reference sources can redirect to their CDN.
            with opener.open(Request(VIX_HISTORY_URL, headers={"User-Agent": "StrixRook/1.0"}), timeout=30) as response:
                vix = response.read(2 * 1024 * 1024).decode("utf-8-sig")
            with opener.open(Request(ES_HISTORY_URL, headers={"User-Agent": "StrixRook/1.0"}), timeout=30) as response:
                es = json.loads(response.read(1024 * 1024))
            result = expected_move(vix, es, day)
            print("VIX expected move ready:", day, "prior:", result["prior_day"],
                  "VIX:", result["vix"], "ES close:", result["prior_close"], flush=True)
        except (OSError, ValueError, TypeError, KeyError, IndexError):
            pass
        with self.lock:
            if self.day == day and result:
                self.result = result
            self.pending = False


class RecorderView:
    def __init__(self, url):
        self.rook = RookReader(url, build_opener(NoRedirect()))
        self.url = url
        self.lock = Lock()
        self.checked = -60
        self.result = None
        self.open_card = None
        self.card_checked = -60
        self.expected = ExpectedMoveView()

    def read(self):
        with self.lock:
            if time.monotonic() - self.checked < 15:
                return self.result
            try:
                with build_opener(NoRedirect()).open(self.url, timeout=5) as response:
                    payload = json.loads(response.read(4 * 1024 * 1024 + 1))
                self.result = recorder_bars(payload, datetime.now(UTC))
                move = self.expected.read(self.result["day"])
                self.result["expected_move"] = move
                if move["state"] == "ready":
                    self.result["levels"].extend([
                        {"name": "SMB upper", "price": move["upper"], "kind": "expected"},
                        {"name": "Prior ES close", "price": move["prior_close"], "kind": "expected"},
                        {"name": "SMB lower", "price": move["lower"], "kind": "expected"},
                    ])
                if time.monotonic() - self.card_checked >= 60 and (
                    not self.open_card or self.open_card.get("day") != self.result["day"]
                    or not self.open_card.get("written") or not self.open_card.get("gex")
                ):
                    self.card_checked = time.monotonic()
                    try:
                        with build_opener(NoRedirect()).open(urljoin(self.url, "/live/open_card"), timeout=3) as response:
                            card = json.loads(response.read(65536))
                        if isinstance(card, dict):
                            self.open_card = card
                    except (OSError, ValueError):
                        pass
                if isinstance(self.open_card, dict) and self.open_card.get("day") == self.result["day"] and self.open_card.get("written"):
                    for level in self.open_card.get("levels", []):
                        if (isinstance(level, dict) and level.get("name") in
                            {"prior POC", "prior VAH", "prior VAL", "overnight VWAP", "6:00-9:30 high", "6:00-9:30 low", "call wall", "put wall", "flip"}
                            and isinstance(level.get("price"), (float, int)) and 0 < level["price"] < 1e7):
                            self.result["levels"].append({"name": level["name"], "price": level["price"]})
                    self.result["open_card"] = True
                if isinstance(self.open_card, dict) and self.open_card.get("day") == self.result["day"]:
                    gex = self.open_card.get("gex")
                    if isinstance(gex, dict) and gex.get("type") in {"fast", "normal", "slow"}:
                        net = gex.get("net_gex_bn")
                        self.result["gex"] = {"type": gex["type"], "net_gex_bn":
                            net if isinstance(net, (int, float)) and math.isfinite(net) else None}
            except (OSError, ValueError, TypeError, AttributeError):
                self.result = None
            self.checked = time.monotonic()
            return self.result

    def probe(self):
        result = self.read()
        bars = result["bars"] if result else []
        print("Rook live feed:", (result or {}).get("state", "unavailable"),
              "current-day bars:", len(bars), "last:", bars[-1]["time"] if bars else "none",
              "levels:", len((result or {}).get("levels", [])), flush=True)


def create_handler(replay, access_key, secure, recorder=None):
    sessions_file = os.getenv("ROOK_SESSIONS_HTML")
    sessions = Path(sessions_file).read_bytes() if sessions_file else None
    replay = replay.replace(b"<h1>", MODE_NAV+b"<h1>", 1) if recorder else replay
    live_page = Path(__file__).with_name("live_replay.html").read_bytes() if recorder else b""
    secret = secrets.token_bytes(32)
    cookie_flags = "; Path=/; HttpOnly; SameSite=Strict" + ("; Secure" if secure else "")

    if sessions:
        link = b'<a href="/sessions">Session comparison</a>'
        live_page = live_page.replace(b"</nav>", link+b"</nav>", 1)
        replay = replay.replace(b"</nav>", link+b"</nav>", 1)
        sessions = sessions.replace(b"<header>", MODE_NAV+b"<header>", 1)

    def signature(value):
        return hmac.digest(secret, value.encode("ascii"), "sha256").hex()

    class Handler(BaseHTTPRequestHandler):
        def authenticated(self):
            for cookie in self.headers.get("Cookie", "").split(";"):
                name, _, value = cookie.strip().partition("=")
                if name != COOKIE:
                    continue
                expiry, _, digest = value.partition(".")
                return (expiry.isascii() and expiry.isdigit() and len(expiry) == 10
                        and digest.isascii() and len(digest) == 64
                        and int(expiry) > time.time()
                        and hmac.compare_digest(digest, signature(expiry)))
            return False

        def reply(self, code, body=b"", *, redirect=None, cookie=None, html=False, as_json=False):
            self.send_response(code)
            self.send_header("Cache-Control", "no-store")
            self.send_header("Content-Type", "text/html; charset=utf-8" if html else ("application/json" if as_json else "text/plain; charset=utf-8"))
            self.send_header("Content-Length", str(len(body)))
            self.send_header("X-Content-Type-Options", "nosniff")
            self.send_header("X-Frame-Options", "DENY")
            self.send_header("Referrer-Policy", "no-referrer")
            self.send_header("Content-Security-Policy",
                             "default-src 'none'; script-src 'unsafe-inline'; style-src 'unsafe-inline'; form-action 'self'; frame-ancestors 'none'; base-uri 'none'; connect-src 'self'")
            if redirect:
                self.send_header("Location", redirect)
            if cookie:
                self.send_header("Set-Cookie", cookie)
            self.end_headers()
            if self.command != "HEAD":
                self.wfile.write(body)

        def do_GET(self):
            if self.path == "/healthz":
                self.reply(200, b"ok")
            elif self.path == "/login":
                self.reply(200, LOGIN, html=True)
            elif self.path in ("/", "/live", "/sessions", "/api/live/rook", "/api/live/bars"):
                if not self.authenticated():
                    if self.path.startswith("/api/"):
                        self.reply(401, b'{"state":"unauthorized"}', as_json=True)
                    else:
                        self.reply(303, redirect="/login")
                elif self.path == "/sessions" and sessions:
                    self.reply(200, sessions, html=True)
                elif self.path == "/api/live/rook" and recorder:
                    self.reply(200, json.dumps(recorder.rook.read()).encode(), as_json=True)
                elif self.path == "/":
                    self.reply(200, replay, html=True)
                elif self.path == "/live" and recorder:
                    self.reply(200, live_page, html=True)
                elif self.path == "/api/live/bars" and recorder:
                    result = recorder.read()
                    if result is None:
                        self.reply(503, b'{"state":"unavailable"}', as_json=True)
                    else:
                        self.reply(200, json.dumps(result).encode(), as_json=True)
                else:
                    self.reply(404, b"Live view unavailable")
            else:
                self.reply(404, b"Not found")

        do_HEAD = do_GET

        def do_POST(self):
            if self.path == "/logout":
                self.reply(303, redirect="/login", cookie=f"{COOKIE}=; Max-Age=0{cookie_flags}")
                return
            if self.path != "/login":
                self.reply(404, b"Not found")
                return
            length = self.headers.get("Content-Length", "")
            if not length.isascii() or not length.isdigit() or len(length) > 4 or int(length) > 1024:
                self.reply(400, b"Invalid form")
                return
            try:
                form = parse_qs(self.rfile.read(int(length)).decode("utf-8"), max_num_fields=4)
            except (UnicodeError, ValueError):
                self.reply(400, b"Invalid form")
                return
            key = form.get("key", [""])[0].encode("utf-8")
            if not hmac.compare_digest(key, access_key):
                self.reply(403, b"Access denied")
                return
            expiry = str(int(time.time()) + MAX_AGE)
            self.reply(303, redirect="/",
                       cookie=f"{COOKIE}={expiry}.{signature(expiry)}; Max-Age={MAX_AGE}{cookie_flags}")

    return Handler


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def load_replay(path, url, expected_hash):
    if path is not None:
        return path.read_bytes()
    chunks = sorted(key for key in os.environ if key.startswith("ROOK_REPLAY_PART_"))
    if chunks:
        if chunks != [f"ROOK_REPLAY_PART_{i:03d}" for i in range(len(chunks))] or not expected_hash:
            raise ValueError("Private replay parts or SHA-256 are incomplete")
        try:
            compressed = base64.b64decode("".join(os.environ[key] for key in chunks), validate=True)
            with gzip.GzipFile(fileobj=io.BytesIO(compressed)) as stream:
                replay = stream.read(MAX_REPLAY_BYTES + 1)
        except (OSError, EOFError, ValueError):
            raise ValueError("Private replay parts could not be decoded") from None
        return verify_replay(replay, expected_hash)
    if not url or urlsplit(url).scheme != "https" or not expected_hash:
        raise ValueError("Configure an HTTPS ROOK_REPLAY_URL and ROOK_REPLAY_SHA256")
    try:
        with build_opener(NoRedirect()).open(url, timeout=45) as response:
            replay = response.read(MAX_REPLAY_BYTES + 1)
    except (OSError, ValueError):
        raise ValueError("Private replay download failed. Check the URL and its expiration.") from None
    return verify_replay(replay, expected_hash)


def verify_replay(replay, expected_hash):
    if not replay or len(replay) > MAX_REPLAY_BYTES:
        raise ValueError("Private replay is empty or exceeds 25 MiB")
    if not hmac.compare_digest(hashlib.sha256(replay).hexdigest(), expected_hash.lower()):
        raise ValueError("Private replay failed its SHA-256 check")
    return replay


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("replay", type=Path, nargs="?")
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=os.environ.get("PORT", "8080"))
    parser.add_argument("--localhost-http", action="store_true", help="Allow a non-Secure cookie for loopback testing")
    args = parser.parse_args()
    access_key = os.environ.get("ROOK_REPLAY_ACCESS_KEY", "").encode()
    if len(access_key) < 24:
        parser.error("ROOK_REPLAY_ACCESS_KEY must contain at least 24 bytes of a generated access key")
    if args.localhost_http and args.host != "127.0.0.1":
        parser.error("--localhost-http requires loopback binding")
    try:
        replay = load_replay(args.replay, os.environ.get("ROOK_REPLAY_URL"), os.environ.get("ROOK_REPLAY_SHA256"))
    except ValueError as error:
        parser.error(str(error))
    live_url = os.environ.get("ROOK_LIVE_FEED_URL")
    if live_url and urlsplit(live_url).scheme != "https":
        parser.error("ROOK_LIVE_FEED_URL must use HTTPS")
    recorder = RecorderView(live_url) if live_url else None
    server = ThreadingHTTPServer((args.host, args.port),
                                 create_handler(replay, access_key, not args.localhost_http, recorder))
    if recorder:
        Thread(target=recorder.rook.run, daemon=True).start()
        Thread(target=recorder.probe, daemon=True).start()
    print(f"Rook replay listening on port {server.server_port}", flush=True)
    with server:
        server.serve_forever()


if __name__ == "__main__":
    main()
