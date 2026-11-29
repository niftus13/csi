#!/usr/bin/env python3
"""Unity 대신 UDP 6000을 듣고, rx별 JSON 수와 motion true/false 구간을 출력한다.

예) python3 pc/tools/unity_listen.py --duration 65
구간 시각은 첫 메시지 기준이 아니라 --t0(Unix 초, 기본은 시작 시각) 기준 초.
"""
import argparse
import json
import socket
import time


def segments(events):
    """[(t, motion), ...] -> [(start, end, motion), ...] 같은 값이 이어지는 구간."""
    out = []
    for t, m in events:
        if out and out[-1][2] == m:
            out[-1][1] = t
        else:
            out.append([t, t, m])
    return [tuple(s) for s in out]


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("--host", default="127.0.0.1")
    p.add_argument("--port", type=int, default=6000)
    p.add_argument("--duration", type=float, default=60.0)
    p.add_argument("--t0", type=float, help="구간 시각의 기준 (Unix 초)")
    args = p.parse_args(argv)

    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    s.bind((args.host, args.port))
    s.settimeout(0.5)
    t0 = args.t0 or time.time()
    end = time.time() + args.duration
    ev = {}
    bad = 0
    while time.time() < end:
        try:
            m = json.loads(s.recv(4096))
            ev.setdefault(m["rx"], []).append((m["t"] - t0, bool(m["motion"])))
        except socket.timeout:
            continue
        except (ValueError, KeyError):
            bad += 1
    s.close()
    print(f"bad={bad}")
    for rx in sorted(ev):
        msgs = ev[rx]
        print(f"rx{rx}: {len(msgs)} msgs, motion=true {sum(m for _, m in msgs)}")
        for a, b, m in segments(msgs):
            print(f"  {a:6.2f}-{b:6.2f} s  {'MOTION' if m else 'idle'}")


if __name__ == "__main__":
    main()
