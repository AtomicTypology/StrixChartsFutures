"""Sample ProjectX incremental depth only after reset and two-sided quote agreement."""
from datetime import datetime, timedelta
import gzip
import json
from zoneinfo import ZoneInfo


def records(path, contract):
    with gzip.open(path, 'rt', encoding='utf-8') as stream:
        last = None
        for line in stream:
            row = json.loads(line)
            if row["contract_id"] != contract:
                continue
            at = datetime.fromisoformat(row["received_at_utc"])
            if at.tzinfo is None or (last and at < last):
                raise ValueError("Ambiguous or unordered receive times")
            last = at
            yield at, row["data"]


def sample(directory, contract, day, rows):
    depth = records(directory / day / "depth.jsonl.gz", contract)
    quotes = records(directory / day / "quotes.jsonl.gz", contract)
    d, q = next(depth, None), next(quotes, None)
    bids, asks, result = {}, {}, {}
    ready, last, quote_time = False, None, None
    ttl = timedelta(seconds=3)
    for row in rows:
        at = datetime.fromisoformat(day+"T"+row[0]).replace(tzinfo=ZoneInfo("America/New_York"))
        while q and q[0] <= at:
            quote_time, quote = q
            q = next(quotes, None)
        while d and d[0] <= at:
            ts, event = d
            d = next(depth, None)
            kind = event.get("type")
            if kind not in (1, 2, 6):
                continue
            if kind == 6 or (last and ts-last > ttl):
                bids.clear()
                asks.clear()
                ready = kind == 6
            last = ts
            if kind == 6 or not ready:
                continue
            price = float(event["price"])
            size = float(event.get("currentVolume") or event.get("volume") or 0)
            if price <= 0 or price % .25 or size < 0 or not size.is_integer():
                raise ValueError("Invalid ES depth update")
            book = bids if kind == 2 else asks
            if size:
                book[price] = int(size)
            else:
                book.pop(price, None)
        if not (ready and len(bids)>=2 and len(asks)>=2 and quote_time and
                at-last <= ttl and at-quote_time <= ttl):
            continue
        if max(bids) == quote.get("bestBid") and min(asks) == quote.get("bestAsk") and max(bids)<min(asks):
            result[row[0]] = dict(bids=sorted(bids.items(),reverse=True)[:5], asks=sorted(asks.items())[:5])
    return result
