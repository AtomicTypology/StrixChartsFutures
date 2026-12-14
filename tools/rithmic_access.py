"""Read-only Rithmic Test diagnostics. Run as python -m tools.rithmic_access."""
import argparse
import getpass
import logging
import os
import re
import ssl
import sys
import time

from tools.rithmic_l2 import CERT, SYSTEM, TEST_APP, TYPES, URL, connect, discover, receive, send


def query(ws, key, **fields):
    """Count rows until the terminal response. Never print raw account messages."""
    send(ws, key, **fields)
    deadline = time.monotonic() + 8
    count = 0
    delayed = 0
    while True:
        msg = receive(ws, deadline)
        if msg.template_id != key + 1:
            continue
        if key in (342, 3516) and msg.exchange:
            count += 1
            if msg.exchange in ("CME", "CME-Delayed"):
                print(msg.exchange, "L1", msg.level_1_market_data, "L2", msg.level_2_market_data)
        elif key == 500 and (msg.agreement_id or msg.agreement_title):
            count += 1
        elif key == 109 and msg.symbol:
            count += 1
            delayed += int(msg.exchange == "CME-Delayed")
        if msg.rp_code:
            code = msg.rp_code[0]
            print("Response", key + 1, "code", code if code.isdecimal() else "unknown", "rows", count)
            if key == 109:
                print("CME-Delayed matches", delayed)
            return list(msg.rp_code) == ["0"]


def check_ticker(ws, user, symbols):
    query(ws, 342, user=user)
    query(ws, 109, search_text="ES", product_code="ES", instrument_type=1, pattern=2)
    market = TYPES[100]
    for exchange in ("CME", "CME-Delayed"):
        print(exchange, "ES front month")
        query(ws, 113, exchange=exchange, symbol="ES", need_updates=False)
        for symbol in symbols:
            for label, bits in (("quotes", market.BBO), ("depth", market.ORDER_BOOK)):
                print(exchange, symbol, label, flush=True)
                args = dict(exchange=exchange, symbol=symbol, update_bits=bits)
                send(ws, 18)
                if query(ws, 100, request=market.SUBSCRIBE, **args):
                    query(ws, 100, request=market.UNSUBSCRIBE, **args)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--symbols", nargs="+", required=True, help="ES or NQ contracts")
    parser.add_argument("--from-env", action="store_true", help="use injected credentials")
    args = parser.parse_args()
    if any(not re.fullmatch(r"(ES|NQ)[HMUZ][0-9]", s) for s in args.symbols):
        parser.error("Use Rithmic ES or NQ quarterly contract codes")
    context = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
    context.load_verify_locations(cadata=CERT)
    options = dict(ssl=context, open_timeout=8, close_timeout=3)
    with connect(URL, **options) as ws:
        discover(ws)
    if args.from_env:
        user, password = os.environ["RITHMIC_USER"], os.environ["RITHMIC_PASSWORD"]
    elif sys.stdin.isatty():
        user, password = input("Rithmic user: ").strip(), getpass.getpass()
    else:
        parser.error("Use an interactive terminal or --from-env")
    login = TYPES[10]
    for plant in (login.TICKER_PLANT, login.REPOSITORY_PLANT, login.ORDER_PLANT):
        print("Checking", login.SysInfraType.Name(plant))
        with connect(URL, **options) as ws:
            if not query(ws, 10, template_version="5.55", system_name=SYSTEM,
                         user=user, password=password, app_name=TEST_APP,
                         app_version="1.0", infra_type=plant):
                raise SystemExit("Login rejected")
            try:
                send(ws, 18)
                if plant == login.TICKER_PLANT:
                    check_ticker(ws, user, args.symbols)
                elif plant == login.REPOSITORY_PLANT:
                    query(ws, 500)
                else:
                    query(ws, 342, user=user)
                    query(ws, 3516, user=user, entitlements="exchange")
            finally:
                send(ws, 12)


if __name__ == "__main__":
    logging.disable(logging.CRITICAL)
    try:
        main()
    except Exception as exc:
        sys.exit(f"Diagnostic interrupted ({type(exc).__name__})")
