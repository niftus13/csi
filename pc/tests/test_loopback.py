"""TEST-03: 가짜 RX -> 수신기(UDP) -> Unity 포트 + CSV 로그 (PC-01, PC-05, PC-12)."""
import json
import os
import random
import socket
import subprocess
import sys
import tempfile
import time
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, ".."))
from csi_receiver import make_line  # noqa: E402


def free_udp_port():
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    s.bind(("127.0.0.1", 0))
    port = s.getsockname()[1]
    s.close()
    return port


class LoopbackTest(unittest.TestCase):
    def test_fake_rx_to_unity(self):
        csi_port, unity_port = free_udp_port(), free_udp_port()
        unity = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        unity.bind(("127.0.0.1", unity_port))
        unity.settimeout(0.05)
        log = os.path.join(tempfile.mkdtemp(), "log.csv")
        proc = subprocess.Popen(
            [sys.executable, os.path.join(HERE, "..", "csi_receiver.py"),
             "--host", "127.0.0.1", "--port", str(csi_port), "--unity-port", str(unity_port),
             "--window", "10", "--calib", "0.3", "--log", log],
            stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
        tx = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        try:
            proc.stdout.readline()  # "listening ..." = 소켓 bind 완료
            rnd = random.Random(1)
            base = [rnd.randint(-30, 30) for _ in range(128)]
            msgs, sent = [], 0
            deadline = time.time() + 5
            while time.time() < deadline and not {m["rx"] for m in msgs} >= {0, 1}:
                for rx in (0, 1):  # RX 2대가 같은 포트로 (PC-01)
                    vals = [v + rnd.randint(-2, 2) for v in base]
                    tx.sendto(make_line(rx, sent, vals).encode(), ("127.0.0.1", csi_port))
                tx.sendto(b"garbage", ("127.0.0.1", csi_port))
                sent += 1
                try:
                    while True:
                        msgs.append(json.loads(unity.recv(4096)))
                except socket.timeout:
                    pass
            self.assertEqual({m["rx"] for m in msgs}, {0, 1})
            for m in msgs:
                self.assertEqual(set(m), {"rx", "t", "score", "motion"})
                self.assertIsInstance(m["motion"], bool)
        finally:
            proc.terminate()
            proc.wait(5)
            proc.stdout.close()
            tx.close()
            unity.close()
        with open(log) as f:
            rows = [r.split(",") for r in f.read().splitlines()]
        self.assertEqual(len(rows), 2 * sent)  # garbage는 기록되지 않음
        self.assertEqual(len(rows[0]), 4 + 64)


if __name__ == "__main__":
    unittest.main()
