"""Read-only Rithmic Test ES depth smoke test. See docs/rithmic-l2.md."""
import argparse
import getpass
import logging
import ssl
import math
import sys
import time

from websockets.sync.client import connect

if __package__:
    from .rithmic_kit import CERT, TYPES
else:
    from rithmic_kit import CERT, TYPES

Book = TYPES[156]
SYSTEM = "Rithmic Test"
TEST_APP = "PromptCreative:Rook"
URL = "wss://rituz00100.rithmic.com:443"


class DepthCheck:
    def __init__(self, symbol):
        self.symbol = symbol
        self.reset()

    def reset(self):
        self.sides = [{}, {}]
        self.image = False
        self.changes = 0
        self.dirty = False
        self.last = self.completed = 0
        self.partial = False

    def accept(self, msg, now):
        if msg.symbol != self.symbol or msg.exchange != "CME":
            return False
        kind = msg.update_type
        stamp = msg.ssboe + msg.usecs / 1e6
        if kind in (Book.CLEAR_ORDER_BOOK, Book.NO_BOOK) or abs(now - stamp) > 10:
            self.reset()
            return False
        if kind == Book.SNAPSHOT_IMAGE:
            self.reset()
            self.image = True
        elif not self.image or kind not in (Book.BEGIN, Book.MIDDLE, Book.END, Book.SOLO):
            return False
        if stamp < self.last:
            self.reset()
            return False
        if self.partial != (kind in (Book.MIDDLE, Book.END)):
            self.reset()
            return False
        self.partial = kind in (Book.BEGIN, Book.MIDDLE)
        self.last = stamp
        for side, prices, sizes in zip(self.sides, (msg.bid_price, msg.ask_price),
                                      (msg.bid_size_64 or msg.bid_size, msg.ask_size_64 or msg.ask_size)):
            if len(prices) != len(sizes):
                self.reset()
                return False
            for price, size in zip(prices, sizes):
                if not math.isfinite(price) or price <= 0 or price % 0.25 or size < 0:
                    self.reset()
                    return False
                self.dirty |= side.get(price, 0) != size
                if size:
                    side[price] = size
                else:
                    side.pop(price, None)
        if kind in (Book.BEGIN, Book.MIDDLE):
            return False
        bids, asks = self.sides
        if bids and asks and max(bids) >= min(asks):
            self.reset()
            return False
        if kind != Book.SNAPSHOT_IMAGE and self.dirty and stamp > self.completed:
            self.changes += 1
        self.completed = stamp
        self.dirty = False
        return self.changes >= 2 and min(len(bids), len(asks)) >= 2


def send(ws, template, **fields):
    data = TYPES[template](template_id=template, **fields).SerializeToString()
    ws.send(len(data).to_bytes(4, "big") + data)


def receive(ws, deadline):
    while True:
        remaining = deadline - time.monotonic()
        if remaining <= 0:
            raise TimeoutError
        raw = ws.recv(timeout=remaining)
        if not isinstance(raw, bytes) or len(raw) <= 4 or int.from_bytes(raw[:4], "big") != len(raw)-4:
            raise ValueError("Invalid Rithmic frame")
        data = raw[4:]
        # Read the common template_id with a minimal message before decoding.
        key = TYPES[0].FromString(data).template_id
        if key in (13, 75, 77):
            raise ConnectionError("Session ended or request rejected")
        if key in TYPES:
            return TYPES[key].FromString(data)


def expect(ws, key):
    msg = receive(ws, time.monotonic() + 10)
    if msg.template_id != key:
        raise ValueError("Unexpected template")
    if list(msg.rp_code) != ["0"]:
        code = msg.rp_code[0] if msg.rp_code else ""
        raise SystemExit(f"Template {key} failed, code {code if code.isdecimal() else 'unknown'}")
    return msg


def discover(ws):
    send(ws, 16)
    if SYSTEM not in expect(ws, 17).system_name:
        raise SystemExit("Rithmic Test unavailable")
    print("Gateway advertises Rithmic Test", flush=True)


def stream(ws, user, password, app):
    send(ws, 10, template_version="5.55", system_name=SYSTEM, user=user,
         password=password, app_name=app, app_version="1.0", infra_type=TYPES[10].TICKER_PLANT)
    login = expect(ws, 11)
    try:
        print("Ticker login succeeded", flush=True)
        send(ws, 18)
        send(ws, 113, exchange="CME", symbol="ES", need_updates=False)
        contract = expect(ws, 114)
        symbol = contract.trading_symbol
        if not symbol or contract.trading_exchange not in ("", "CME"):
            raise ValueError("Missing CME contract")
        check = DepthCheck(symbol)
        send(ws, 100, exchange="CME", symbol=symbol, request=TYPES[100].SUBSCRIBE,
             update_bits=TYPES[100].ORDER_BOOK)
        expect(ws, 101)
        print(f"Subscribed to {symbol} depth", flush=True)
        interval = min(10, (login.heartbeat_interval or 20) / 2)
        start = time.monotonic()
        beat, report = start, start + 10
        while time.monotonic() < start + 60:
            now = time.monotonic()
            if now >= beat:
                send(ws, 18)
                beat = now + interval
            if now >= report:
                print(f"{symbol} snapshot={check.image} levels={list(map(len, check.sides))} "
                      f"changes={check.changes}", flush=True)
                report = now + 10
            try:
                msg = receive(ws, min(beat, report, start + 60))
            except TimeoutError:
                continue
            if msg.template_id == 156 and check.accept(msg, time.time()):
                bids, asks = map(len, check.sides)
                print(f"PASS {symbol} levels: {bids} bid, {asks} ask, two fresh changes")
                return
        raise TimeoutError
    finally:
        send(ws, 12)


def main():
    parser = argparse.ArgumentParser()
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--public-proxy", action="store_true", help="system trust, discovery only")
    mode.add_argument("--live", action="store_true", help="ticker only, kit TLS required")
    args = parser.parse_args()
    if args.public_proxy:
        context = ssl.create_default_context()
    else:
        context = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
        context.load_verify_locations(cadata=CERT)
    options = dict(ssl=context, open_timeout=8, close_timeout=3)
    with connect(URL, **options) as ws:
        discover(ws)
    if args.live:
        if not sys.stdin.isatty():
            raise SystemExit("Interactive terminal required")
        user = input("Rithmic user: ").strip()
        app = input(f"Test application [{TEST_APP}]: ").strip() or TEST_APP
        password = getpass.getpass()
        with connect(URL, **options) as ws:
            stream(ws, user, password, app)


if __name__ == "__main__":
    logging.disable(logging.CRITICAL)
    try:
        main()
    except ssl.SSLCertVerificationError as exc:
        sys.exit(f"TLS verification failed ({exc.verify_message})")
    except Exception as exc:
        sys.exit(f"INCONCLUSIVE ({type(exc).__name__})")
