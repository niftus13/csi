"""pose_format 순수 함수 테스트. mediapipe/cv2 없이 WSL에서 돈다."""
import unittest

from pose_format import N_JOINTS, SeqGap, csv_header, csv_row, make_msg, parse_addr, parse_source


def joints(vis):
    world = [[0.1, 0.2, 0.3, vis]] * N_JOINTS
    image = [[0.5, 0.6, vis]] * N_JOINTS
    return world, image


class PoseFormatTest(unittest.TestCase):
    def test_parse_source_digit_is_device_index_else_url(self):
        self.assertEqual(parse_source("0"), 0)
        self.assertEqual(parse_source(" 2 "), 2)
        self.assertEqual(parse_source("http://127.0.0.1:4747/video"), "http://127.0.0.1:4747/video")

    def test_parse_addr_splits_host_and_port(self):
        self.assertEqual(parse_addr("127.0.0.1:5006"), ("127.0.0.1", 5006))

    def test_msg_ok_follows_visibility_threshold(self):
        self.assertTrue(make_msg(1, 1.0, 1.0, *joints(0.9), threshold=0.5)["ok"])
        self.assertFalse(make_msg(1, 1.0, 1.0, *joints(0.2), threshold=0.5)["ok"])

    def test_msg_without_person_is_not_ok_and_empty(self):
        m = make_msg(1, 1.0, 1.0, [], [], threshold=0.5)
        self.assertEqual((m["ok"], m["world"], m["image"]), (False, [], []))

    def test_msg_with_missing_image_is_not_present(self):
        world, _ = joints(0.9)
        m = make_msg(1, 1.0, 1.0, world, [], threshold=0.5)
        self.assertEqual((m["ok"], m["world"]), (False, []))
        self.assertEqual(len(csv_row(m)), len(csv_header()))

    def test_csv_row_length_matches_header_with_and_without_person(self):
        n = len(csv_header())
        self.assertEqual(n, 4 + 6 * N_JOINTS)
        self.assertEqual(len(csv_row(make_msg(1, 1.0, 1.0, *joints(0.9), threshold=0.5))), n)
        self.assertEqual(len(csv_row(make_msg(1, 1.0, 1.0, [], [], threshold=0.5))), n)

    def test_seq_gap_counts_skips_and_restarts_on_backward_seq(self):
        g = SeqGap()
        for s in (0, 1, 4, 5):
            g.update(s)
        self.assertEqual(g.lost, 2)
        g.update(0)  # 트래커 재시작
        g.update(1)
        self.assertEqual(g.lost, 2)


if __name__ == "__main__":
    unittest.main()
