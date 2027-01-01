import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'tools'))
from build_sessions import add_archive


class ArchiveTest(unittest.TestCase):
    def setUp(self):
        self.data = {'day': {'baseline': []}}
        self.daily = {'day': {'D+A': '12.5', 'D+A_fills': '1'}}
        self.fill = dict(day='day', time='09:36', family='continuation', side=1,
                         quantity=5, entry=100, stop=95, prior='D', partial=0,
                         runner=1, main_exit='09:41', main_price=110,
                         exit_time='10:12', exit_price=101, why='limit', net=12.5)
        self.signal = dict(time='09:36', side=1, entry=100, stop=95,
                           overnight=96, prior_edge=94, closes=[97, 99],
                           ny_vwap=96.1, cvd=150)

    def load(self):
        add_archive(self.data, dict(fills=[self.fill], decisions=[]), self.daily,
                    'D+A', {'day': [self.signal]})
        return self.data['day']['D+A']

    def test_breakout_and_runner(self):
        entry, scale, exit_event = self.load()
        self.assertEqual(self.data['day']['baseline'], [])
        self.assertIn('CVD +150', entry['reason'])
        self.assertEqual((scale['time'], scale['remaining']), ('09:41:00', 1))
        self.assertNotIn('net', scale)
        self.assertEqual(exit_event['net'], 12.5)

    def test_extended_confirmation(self):
        self.signal = dict(time='09:36', side=1, entry=100, stop=95, edge=98, first=97)
        self.assertIn('first close 97.00', self.load()[0]['reason'])

    def test_inconsistent_archive(self):
        self.signal['stop'] = 99
        with self.assertRaisesRegex(ValueError, 'Signal mismatch'):
            self.load()
        self.fill['net'] = 100
        with self.assertRaisesRegex(ValueError, 'Archive mismatch'):
            self.load()
