"""Build a private offline replay from an existing AtomicAutomatic checkout. No network."""
import argparse
from datetime import datetime, timedelta
import json
from pathlib import Path
import sys
import re
from rook_view import Timeline


def levels(root, day):
    from zoneinfo import ZoneInfo
    path = root / f"data/zerogex/{day}.json"
    if not path.exists():
        return []
    source = json.loads(path.read_text())
    if source.get("day") != day or source.get("projection", {}).get("symbol") != "ES":
        return []
    result = []
    for row in source["rows"]:
        stamp = datetime.fromisoformat(row["ts"])
        if stamp.tzinfo is None:
            continue
        stamp = stamp.astimezone(ZoneInfo("America/New_York"))
        if stamp.date().isoformat() == day:
            result.append([stamp.strftime("%H:%M:%S"), row.get("call_wall"),
                           row.get("put_wall"), row.get("gamma_flip")])
    return sorted(result, key=lambda row: row[0])


def build(root, day, recorded_only=False):
    from scripts.daily_v10_replay import load_saved_2m_bars, load_gex_series, replay_v10_day, V10_CFG
    raw = json.loads((root / f"docs/replays/snapshots/rook_state_{day}.json").read_text())
    rook, prior = raw["rook"], raw["day_shape"]["prior"]
    eng = rook["engine"]
    bars = load_saved_2m_bars(day)
    def close(t):
        return (datetime.fromisoformat(t) + timedelta(minutes=2)).strftime("%H:%M:%S")
    if not bars or rook["day"] != day:
        raise ValueError(f"Missing or mismatched session for {day}")
    simulated = None
    if not recorded_only:
        gamma = load_gex_series(day, {})
        if not gamma or not V10_CFG.get("profile_advisory"):
            raise ValueError(f"Missing or mismatched replay inputs for {day}")
        trades, notes = replay_v10_day(day, bars, gamma, (eng["prior_vah"], eng["prior_val"], prior["poc"]), prior)
        simulated = []
        for number, t in enumerate(trades, 1):
            moves = []
            for move in t["stops"]:
                match = re.fullmatch(r"(\d\d:\d\d) -> ([-\d.]+) \((.*)\)", move)
                if not match:
                    raise ValueError("Unexpected replay stop format")
                at, value, why = match.groups()
                moves.append(dict(time=close(day+"T"+at), price=float(value), reason=why))
            for action, time, price in [("ENTRY", t["time"], t["price"]), ("EXIT", t["exit_time"], t["exit"])]:
                simulated.append(dict(time=close(time), decision=action, setup=t["kind"], number=number, side=t["side"],
                                      price=price, reason=t["name"] if action == "ENTRY" else t["why"],
                                      profile_context=t.get("profile_context") if action == "ENTRY" else None))
            simulated[-2].update(stop=t["stop"], moves=moves)
            simulated[-1].update(pts=t["pts"])
        for n in notes:
            simulated.append(dict(time=close(n["time"]), decision=n["what"].upper(), reason=n.get("text"), side=n.get("side")))
    recorded = Timeline().merge(rook)["events"]
    for e in recorded:
        e["time"] = e["time"][11:19]
        if e["decision"] == "ENTRY":
            call = next((c for c in rook.get("calls", []) if c.get("setup")==e["setup"]
                         and c.get("time")==e["time"] and c.get("decision")=="TAKE"), {})
            e.update(reason=call.get("reason"), planned_distance=call.get("stop_pts"))
    rows = [[close(b["t"]), b["o"], b["h"], b["l"], b["c"], b["delta"], b["v"]] for b in bars
            if day+"T09:30" <= b["t"] < day+"T16:00"]
    if not rows:
        raise ValueError(f"No regular session bars for {day}")
    # Order metadata identifies the execution contract only. Never infer a bar symbol.
    contracts = set()
    for call in rook.get("calls") or []:
        result = (call.get("order") or {}).get("result") or {}
        identifier = (result.get("contract") or {}).get("id", "")
        match = re.fullmatch(r"CON\.F\.US\.EP\.([HMUZ]\d{2})", identifier or "")
        if match:
            contracts.add("ES" + match[1])
    return dict(order_contracts=sorted(contracts), gamma=levels(root, day), prior_poc=prior.get("poc"), bars=rows, recorded=recorded, through=eng["fed_through"][11:16],
                simulated=simulated and sorted(simulated, key=lambda e:e["time"]))


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("root", type=Path)
    parser.add_argument("days", nargs="+")
    parser.add_argument("-o", type=Path, required=True)
    parser.add_argument("--flow", type=Path, help="Private ProjectX archive directory containing day folders")
    parser.add_argument("--contract", help="Exact ProjectX ES contract for these sessions")
    parser.add_argument("--recorded-only", action="store_true", help="Render saved observations without running the simulation")
    args = parser.parse_args()
    if bool(args.flow) != bool(args.contract):
        parser.error("--flow and --contract go together")
    sys.path.insert(0, str(args.root.resolve()))
    data = {d:build(args.root, d, args.recorded_only) for d in args.days}
    if args.flow:
        from depth_samples import sample
        for day, session in data.items():
            session["depth"] = sample(args.flow, args.contract, day, session["bars"])
            session["contract"] = args.contract
            print(day, len(session["depth"]), "verified multi-level samples")
    page = Path(__file__).with_name("sessions.html").read_text()
    live = Path(__file__).with_name("live_replay.html").read_text()
    tree = live[live.index("const steps="):live.index("function showActivity")]
    styles = live[live.index("#tree{"):live.index("#decisions,#commentary{", live.index("#tree{"))]
    page = page.replace("/*TREE*/", tree).replace("/*TREE_STYLE*/", styles)
    args.o.write_text(page.replace("/*DATA*/{}", json.dumps(data, allow_nan=False).replace("<", r"\u003c")))
