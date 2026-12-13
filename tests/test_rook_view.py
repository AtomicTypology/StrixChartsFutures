import io
import json
from pathlib import Path
import sys
import unittest
from unittest.mock import Mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
from rook_view import RookReader, Timeline


class RookTest(unittest.TestCase):
    def setUp(self):
        self.feed = Timeline()
        self.row = dict(day="2026-12-11", plan="v10", mode="on", account="private",
                        engine=dict(fed_through="2026-12-11T09:42"),
                        v10=dict(profile_context=dict(long="opposes", short="supports")),
                        notes=[dict(time="2026-12-11T09:32", what="wait", text="pending")],
                        calls=[dict(time="09:44:00", decision="TAKE", key="a", setup="VT-L", order="private")],
                        taken=[dict(time="09:44:01", setup="VT-L", side="long", price=101, shadow=True,
                                    profile_context="supports")])

    def test_update(self):
        self.feed.merge(self.row)
        self.row["taken"][0].update(exit_time="09:49:03", exit=103)
        out = self.feed.merge(self.row)
        self.assertEqual([e["decision"] for e in out["events"]], ["WAIT","TAKE","ENTRY","EXIT"])
        self.assertEqual(out["events"][2]["profile_context"], "supports")
        self.assertTrue(out["events"][-1]["shadow"])
        self.assertNotIn("private", json.dumps(out))
        self.assertNotIn("profile_context", out["events"][0])

    def test_missing_fields_failed_attempt(self):
        self.row["calls"][0]["decision"] = "TAKE_FAILED"
        self.row["taken"] = []
        self.row.pop("v10")
        out = self.feed.merge(self.row)
        self.assertEqual(out["events"][-1]["decision"], "TAKE_FAILED")
        self.assertEqual(out["profile"], {})

    def test_gap_and_reset(self):
        self.feed.merge(self.row)
        self.row["calls"] = [dict(time="10:00:00",key=str(i)) for i in range(30)]
        out = self.feed.merge(self.row)
        self.assertTrue(out["gap"])
        self.assertEqual(len(out["events"]), 33)
        self.assertEqual(self.feed.merge(dict(day="2026-12-14"))["events"], [])

    def test_wait_and_disconnect(self):
        opener = Mock()
        self.row["open"] = dict(setup="RSI-S", side="short", entry=99)
        opener.open.side_effect = [io.BytesIO(b'{"day":null,"plan":"v10"}'),
                                   io.BytesIO(json.dumps(self.row).encode()), TimeoutError()]
        reader = RookReader("https://example.org/live/feed?key=private", opener)
        self.assertTrue(reader.poll())
        self.assertEqual(reader.read()["state"], "waiting")
        self.assertTrue(reader.poll())
        self.assertFalse(reader.poll())
        self.assertEqual(reader.read()["position"]["setup"], "RSI-S")
        self.assertEqual(reader.read()["state"], "stale")
        opener.open.assert_called_with("https://example.org/live/rook", timeout=5)


class DepthTest(unittest.TestCase):
    def test_reset_quotes_no_lookahead_and_gap(self):
        import gzip
        from tempfile import TemporaryDirectory
        from depth_samples import sample
        with TemporaryDirectory() as temp:
            folder = Path(temp)/"2026-12-10"
            folder.mkdir()
            def write(name, rows):
                with gzip.open(folder/(name+".jsonl.gz"), "wt") as stream:
                    for minute, data in rows:
                        stream.write(json.dumps(dict(received_at_utc="2026-12-10T14:"+minute+"Z",
                                                     data=data,contract_id="ES"))+"\n")
            write("quotes",[("31:59", dict(bestBid=100,bestAsk=100.25))])
            levels = [("31:59", dict(type=k,price=p,volume=4)) for k,p in
                      [(2,100),(2,99.75),(1,100.25),(1,100.50)]]
            bars = [["09:32:00"],["09:34:00"]]
            write("depth",levels)
            self.assertFalse(sample(Path(temp),"ES",folder.name,bars))
            write("depth",[("31:58",dict(type=6))]+levels+[("32:01",dict(type=2,price=100,volume=10))])
            result=sample(Path(temp),"ES",folder.name,bars)
            self.assertEqual(list(result),["09:32:00"])
            self.assertEqual(result["09:32:00"]["bids"][0],(100,4))
