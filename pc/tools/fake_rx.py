#!/usr/bin/env python3
"""가짜 RX: 보드 없이 DESIGN.md §6.1 형식의 CSI 패킷을 UDP로 보낸다.

예) python3 pc/tools/fake_rx.py --rx 3 --rate 100 --duration 60 --motion 20-30:0 --motion 40-50 --loss 0.02
--motion "a-b[:rx]" 구간(초)에는 진폭 변화를 크게 해서 사람이 움직이는 것처럼 만든다. rx를 빼면 전체.
"""
import argparse
import math
import os
import random
import socket
import sys
import time

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
from csi_receiver import make_line  # noqa: E402


def base_csi(rnd):
    """buf 순서 [0..31, -32..-1]의 서브캐리어 64개. DC와 ±27~±32 가드는 0 (PIPELINE.md §2.3)."""
    vals = []
    for i in range(64):
        sc = i if i < 32 else i - 64
        if sc == 0 or abs(sc) > 26:
            vals += [0, 0]
        else:
            a, ph = rnd.uniform(15, 35), rnd.uniform(0, 2 * math.pi)
            vals += [round(a * math.sin(ph)), round(a * math.cos(ph))]
    return vals


def parse_motion(spec):
    """'20-30:0' -> (20.0, 30.0, 0), '40-50' -> (40.0, 50.0, None)"""
    span, _, rx = spec.partition(":")
    a, b = span.split("-")
    return float(a), float(b), int(rx) if rx else None


def frame(rnd, base, moving, el=0.0, phase=None):
    # 움직임: 서브캐리어마다 1 Hz로 천천히 바뀌는 배율 0.6~1.4. 실제 움직임처럼 패킷끼리 이어져야
    # 자기상관 점수(csi_receiver Detector "autocorr")가 잡는다. 정지: ±1 양자화 노이즈만
    vals = []
    for i in range(0, 128, 2):
        g = 1 + 0.4 * math.sin(2 * math.pi * el + phase[i // 2]) if moving else 1.0
        for v in base[i:i + 2]:
            x = v * g + (rnd.randint(-1, 1) if v else 0)
            vals.append(max(-128, min(127, round(x))))
    return vals


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("--host", default="127.0.0.1")
    p.add_argument("--port", type=int, default=5005)
    p.add_argument("--rx", type=int, default=3, help="RX 개수 (id 0..N-1)")
    p.add_argument("--rate", type=float, default=100.0, help="RX당 Hz")
    p.add_argument("--duration", type=float, default=30.0)
    p.add_argument("--motion", action="append", default=[], help='"a-b[:rx]" (초), 여러 번 가능')
    p.add_argument("--loss", type=float, default=0.0, help="무작위로 건너뛸 seq 비율")
    p.add_argument("--seed", type=int, default=0)
    args = p.parse_args(argv)

    rnd = random.Random(args.seed)
    motion = [parse_motion(m) for m in args.motion]
    rxs = range(args.rx)
    base = {rx: base_csi(rnd) for rx in rxs}
    phase = {rx: [rnd.uniform(0, 2 * math.pi) for _ in range(64)] for rx in rxs}
    seq = dict.fromkeys(rxs, 0)
    sent = dict.fromkeys(rxs, 0)
    last = dict.fromkeys(rxs, -1)
    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    dst = (args.host, args.port)
    t0 = time.time()
    n = 0
    while (el := time.time() - t0) < args.duration:
        for rx in rxs:
            moving = any(a <= el < b and r in (None, rx) for a, b, r in motion)
            s = seq[rx]
            seq[rx] += 1
            if rnd.random() < args.loss:
                continue
            line = make_line(rx, s, frame(rnd, base[rx], moving, el, phase[rx]), ts=int(el * 1e6) & 0xFFFFFFFF, rssi=-40 - rx)
            sock.sendto(line.encode(), dst)
            sent[rx] += 1
            last[rx] = s
        n += 1
        time.sleep(max(0.0, t0 + n / args.rate - time.time()))
    sock.close()
    for rx in rxs:
        # 마지막으로 보낸 seq 뒤의 건너뜀은 받는 쪽에서 볼 수 없으므로 뺀다
        print(f"rx{rx} sent={sent[rx]} skipped={last[rx] + 1 - sent[rx]}")


if __name__ == "__main__":
    main()
