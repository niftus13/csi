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

    def test_early_reboot_keeps_previous_loss(self):
        # seq가 REORDER(32)보다 작을 때 재부팅해도 앞의 손실 3(2, 3, 4)이 줄면 안 된다.
        # 재부팅 뒤 seq가 2~4에 닿으면 늦게 온 패킷과 구분할 수 없다 (LossCounter shortcut)
        self.assertEqual(self.feed([0, 1, 5, 6, 7, 8, 9, 10, 0, 1]), (10, 3))

    def test_old_duplicate_does_not_cancel_real_loss(self):
        # 1은 늦게 온 것(손실 4 -> 3), 두 번째 1은 중복이라 손실 3 유지
        self.assertEqual(self.feed([0, 5, 1, 1]), (4, 3))


if __name__ == "__main__":
    unittest.main()
