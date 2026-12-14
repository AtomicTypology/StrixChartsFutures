"""Optional integration dependency, run as described in docs/rithmic-l2.md."""
import unittest
from unittest.mock import Mock, patch

from tools.rithmic_access import query
from tools.rithmic_l2 import Book, DepthCheck, TYPES, stream, send


def message(t, kind=Book.SOLO, **fields):
    return Book(template_id=156, symbol="ESZ6", exchange="CME", ssboe=t,
                update_type=kind, **fields)


class TestDepth(unittest.TestCase):
    def setUp(self):
        self.check = DepthCheck("ESZ6")
        self.image = message(100, Book.SNAPSHOT_IMAGE, bid_price=[6000, 5999.75],
                             bid_size=[5, 4], ask_price=[6000.25, 6000.5], ask_size=[6, 2])
        self.assertFalse(self.check.accept(self.image, 100))

    def change(self, t, size, price=6000):
        return self.check.accept(message(t, bid_price=[price], bid_size=[size]), t)

    def test_fresh_changes(self):
        self.assertFalse(self.change(101, 6))
        self.assertFalse(self.change(102, 6))
        self.assertTrue(self.change(103, 7))

    def test_top_only(self):
        self.image.bid_size[1] = self.image.ask_size[1] = 0
        self.check.accept(self.image, 100)
        self.assertFalse(self.change(101, 6))
        self.assertFalse(self.change(102, 7))

    def test_delete(self):
        self.change(101, 6)
        self.assertFalse(self.change(102, 0))
        self.assertTrue(self.change(103, 3))

    def test_invalid_book_requires_new_image(self):
        for bad in (message(101, Book.CLEAR_ORDER_BOOK), message(101, Book.NO_BOOK),
                    message(101, bid_price=[6001], bid_size=[1]),
                    message(101, ask_price=[6000.3], ask_size=[1]),
                    message(101, bid_price=[6000]), message(50)):
            self.check.accept(self.image, 100)
            self.assertFalse(self.check.accept(bad, 101))
            self.assertFalse(self.change(102, 7))
            self.assertFalse(self.change(103, 8))

    def test_complete_batch(self):
        self.change(101, 6)
        start = message(102, Book.BEGIN, bid_price=[6000], bid_size=[9])
        self.assertFalse(self.check.accept(start, 102))
        self.assertTrue(self.check.accept(message(102, Book.END), 102))

    def test_other_contract(self):
        self.change(101, 6)
        other = message(102, bid_price=[6000], bid_size=[8])
        other.symbol = "NQZ6"
        self.assertFalse(self.check.accept(other, 102))
        self.assertEqual(self.check.sides[0][6000], 6)



class TestSession(unittest.TestCase):
    def test_entitlement_terminal_response(self):
        ws = Mock()
        server = Mock()
        send(server, 343, exchange="CME", level_2_market_data="enabled")
        send(server, 343, rp_code=["0"])
        ws.recv.side_effect = [call.args[0] for call in server.send.call_args_list]
        with patch("builtins.print") as output:
            self.assertTrue(query(ws, 342, user="test"))
        output.assert_called_with("Response", 343, "code", "0", "rows", 1)

    def test_denied_subscription_hides_response_text(self):
        ws = Mock()
        server = Mock()
        send(server, 156, update_type=Book.NO_BOOK)
        send(server, 101, rp_code=["13", "sensitive response"])
        ws.recv.side_effect = [call.args[0] for call in server.send.call_args_list]
        with patch("builtins.print") as output:
            self.assertFalse(query(ws, 100, symbol="ESH7", exchange="CME",
                                   request=TYPES[100].SUBSCRIBE, update_bits=4))
        output.assert_called_once_with("Response", 101, "code", "13", "rows", 0)

    def test_ticker_only(self):
        ws = Mock()
        server = Mock()
        send(server, 11, rp_code=["0"], heartbeat_interval=30)
        send(server, 114, rp_code=["0"], trading_symbol="ESZ6")
        send(server, 101, rp_code=["0"])
        send(server, 156, symbol="ESZ6", exchange="CME", ssboe=100,
             update_type=Book.SNAPSHOT_IMAGE, bid_price=[6000, 5999.75],
             bid_size_64=[2**33, 4], ask_price=[6000.25, 6000.5], ask_size_64=[6, 2])
        for t in (101, 102):
            send(server, 156, symbol="ESZ6", exchange="CME", ssboe=t,
                 update_type=Book.SOLO, bid_price=[6000], bid_size_64=[2**33+t])
        ws.recv.side_effect = [call.args[0] for call in server.send.call_args_list]
        with patch("time.time", return_value=102), patch("builtins.print") as output:
            stream(ws, "test", "dummy", "Rook")
        self.assertIn("PASS ESZ6", output.call_args.args[0])
        frames = [call.args[0][4:] for call in ws.send.call_args_list]
        self.assertEqual([TYPES[0].FromString(f).template_id for f in frames],
                         [10, 18, 113, 100, 18, 12])
        login = TYPES[10].FromString(frames[0])
        self.assertEqual(login.infra_type, TYPES[10].TICKER_PLANT)
        self.assertEqual(login.template_version, "5.55")
        self.assertEqual(TYPES[100].FromString(frames[3]).update_bits, TYPES[100].ORDER_BOOK)

    def test_denied_login_stops(self):
        ws = Mock()
        send(ws, 11, rp_code=["13", "denied"])
        ws.recv.return_value = ws.send.call_args.args[0]
        ws.send.reset_mock()
        with self.assertRaisesRegex(SystemExit, "code 13"):
            stream(ws, "test", "dummy", "Rook")
        ws.send.assert_called_once()


if __name__ == "__main__":
    unittest.main()
