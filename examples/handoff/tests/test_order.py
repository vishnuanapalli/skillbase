"""Run from this folder's parent: python3 -m unittest discover -s tests"""
import datetime
import os
import sys
import unittest

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, HERE)

from larder import order, pantry  # noqa: E402

ROWS = pantry.read(os.path.join(HERE, "data", "pantry.csv"))


class OrderTest(unittest.TestCase):
    def test_reads_every_row(self):
        self.assertEqual(len(ROWS), 4)

    def test_soonest_first(self):
        self.assertEqual(order.use_first(ROWS)[0][0], "spinach")

    def test_undated_last(self):
        self.assertEqual(order.use_first(ROWS)[-1][0], "rice")

    def test_use_soon(self):
        self.assertEqual(order.use_soon(ROWS, datetime.date(2026, 12, 23)), ["spinach", "oat milk"])


if __name__ == "__main__":
    unittest.main()
