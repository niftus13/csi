"""TEST-04: seq 건너뜀으로 손실을 센다 (PC-04)."""
import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from csi_receiver import LossCounter  # noqa: E402


class LossTest(unittest.TestCase):
    def feed(self, seqs):
        c = LossCounter()
        for s in seqs:
            c.update(s)
        return c.pkts, c.lost

    def test_no_loss(self):
        self.assertEqual(self.feed(range(100)), (100, 0))

    def test_gaps(self):
        self.assertEqual(self.feed([0, 1, 4, 5, 10]), (5, 6))

    def test_reboot_resets(self):
        # 보드가 재부팅하면 seq가 0부터 다시 시작: 손실로 세지 않는다
        self.assertEqual(self.feed([100, 101, 0, 1, 3]), (5, 1))

    def test_reorder_not_double_counted(self):
        self.assertEqual(self.feed([0, 1, 3, 2, 4]), (5, 0))

    def test_duplicate_not_counted(self):
        self.assertEqual(self.feed([0, 1, 1, 2]), (4, 0))


if __name__ == "__main__":
    unittest.main()
