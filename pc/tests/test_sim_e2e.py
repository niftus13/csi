"""시뮬레이터 E2E: fake_rx(RX 2대, 손실, RX0만 움직임) -> 수신기 -> Unity 포트 + CSV.

수신기가 출력한 손실 카운트(PC-04)가 주입한 값과 같은지, CSV 줄 수(PC-05), RX별 정지/움직임 판정(PC-06/07),
Unity JSON 도착(PC-12)을 한 번에 본다. 약 11초.
calibration은 CLI 기본값 5 s. 1 s면 기준값이 시드에 따라 흔들려 정지 오탐이 났다 (2026-12-07).
"""
import json
import os
import re
import socket
import subprocess
import sys
import tempfile
import time
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
PC = os.path.join(HERE, "..")


def free_udp_port():
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    s.bind(("127.0.0.1", 0))
    port = s.getsockname()[1]
    s.close()
    return port


class SimE2ETest(unittest.TestCase):
    def test_scenario(self):
        csi_port, unity_port = free_udp_port(), free_udp_port()
        unity = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        unity.bind(("127.0.0.1", unity_port))
        unity.settimeout(0.2)
        log = os.path.join(tempfile.mkdtemp(), "sim.csv")
        recv = subprocess.Popen(
            [sys.executable, os.path.join(PC, "csi_receiver.py"), "--host", "127.0.0.1",
             "--port", str(csi_port), "--unity-port", str(unity_port), "--calib", "5", "--log", log],
            stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
        try:
            recv.stdout.readline()  # bind 완료
            t0 = time.time()
            fake = subprocess.Popen(
                [sys.executable, os.path.join(PC, "tools", "fake_rx.py"), "--port", str(csi_port),
                 "--rx", "2", "--duration", "10", "--motion", "8-10:0", "--loss", "0.05", "--seed", "3"],
                stdout=subprocess.PIPE, text=True)
            msgs = []
            while fake.poll() is None or time.time() - t0 < 10.5:
                try:
                    msgs.append(json.loads(unity.recv(4096)))
                except socket.timeout:
                    pass
            out = fake.communicate()[0]
            fake_stats = {int(rx): (int(s), int(k))
                          for rx, s, k in re.findall(r"rx(\d) sent=(\d+) skipped=(\d+)", out)}
            # 수신기의 1초 상태 줄 중 모든 패킷이 반영된 줄에서 lost를 읽는다 (PC-04)
            recv_lost = {}
            deadline = time.time() + 3
            while not recv_lost and time.time() < deadline:
                st = {int(r): (int(p), int(n))
                      for r, p, n in re.findall(r"rx(\d) pkts=(\d+) lost=(\d+)", recv.stdout.readline())}
                if fake_stats and all(st.get(rx, (0, 0))[0] == sent for rx, (sent, _) in fake_stats.items()):
                    recv_lost = {rx: n for rx, (_, n) in st.items()}
        finally:
            recv.terminate()
            recv.wait(5)
            recv.stdout.close()
            unity.close()

        self.assertEqual(set(fake_stats), {0, 1})
        self.assertEqual(recv_lost, {rx: k for rx, (_, k) in fake_stats.items()}, "수신기 lost = 주입한 건너뜀")

        with open(log) as f:
            rows = [r.split(",") for r in f.read().splitlines()]
        self.assertEqual(len(rows), sum(s for s, _ in fake_stats.values()))
        self.assertTrue(all(len(r) == 68 for r in rows))
        for rx, (sent, skipped) in fake_stats.items():
            seqs = [int(r[2]) for r in rows if r[1] == str(rx)]
            self.assertEqual(len(seqs), sent)
            self.assertEqual(seqs[-1] + 1 - len(seqs), skipped, f"rx{rx} 손실 수")  # 수신기와 같은 셈법

        def rate(rx, a, b):
            sel = [m["motion"] for m in msgs if m["rx"] == rx and a <= m["t"] - t0 < b]
            self.assertTrue(sel, f"rx{rx} {a}-{b}s 메시지 없음")
            return sum(sel) / len(sel)

        self.assertLess(rate(0, 6.0, 8.0), 0.05, "rx0 정지 구간 오탐")
        self.assertGreater(rate(0, 8.6, 10.0), 0.9, "rx0 움직임 감지")
        self.assertLess(rate(1, 6.0, 10.0), 0.05, "rx1은 계속 정지")


if __name__ == "__main__":
    unittest.main()
