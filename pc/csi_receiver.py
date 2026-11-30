#!/usr/bin/env python3
"""CSI 수신기: UDP로 ESP32 RX의 CSI를 받아 움직임을 판정하고 Unity로 보낸다.

표준 라이브러리만 사용 (NF-09). Windows Python에서 실행 (NF-10).
형식은 docs/DESIGN.md §6.1~§6.5.
"""
import argparse
import json
import math
import socket
import statistics
import sys
import time
from collections import deque

CSI_LEN = 128


def parse_line(text):
    """'CSI,rx,seq,ts,rssi,ch,len,b0 b1 ...' -> dict. 형식이 틀리면 None (PC-02)."""
    parts = text.strip().split(",")
    if len(parts) != 8 or parts[0] != "CSI":
        return None
    try:
        rx, seq, ts, rssi, ch, n = (int(p) for p in parts[1:7])
        vals = [int(v) for v in parts[7].split()]
    except ValueError:
        return None
    if n != len(vals) or n != CSI_LEN or any(v < -128 or v > 127 for v in vals):
        return None
    return {"rx": rx, "seq": seq, "ts_us": ts, "rssi": rssi, "channel": ch, "vals": vals}


def amplitudes(vals):
    """[허수, 실수] 쌍 -> 서브캐리어 64개 진폭 (buf 순서 그대로)."""
    return [math.hypot(vals[i], vals[i + 1]) for i in range(0, len(vals), 2)]


REORDER = 32  # seq가 이만큼 안쪽으로 줄면 늦게 온 패킷, 더 줄면 재부팅


class LossCounter:
    """RX별 seq 간격으로 손실을 센다 (PC-04). 손실로 센 seq가 늦게 오면 되돌리고, 크게 줄면 재부팅으로 보고 다시 시작."""

    def __init__(self):
        self.pkts = 0
        self.lost = 0
        self.last = None
        self.missing = set()  # 최근 REORDER 안에서 손실로 센 seq

    def update(self, seq):
        self.pkts += 1
        last = self.last
        if last is not None and seq <= last:
            if seq in self.missing:  # 앞에서 손실로 센 패킷이 늦게 옴
                self.missing.discard(seq)
                self.lost -= 1
                return
            if seq > last - REORDER:
                # 중복. shortcut: last < REORDER일 때의 재부팅도 여기로 와서 seq가 last를 넘을 때까지 손실을 안 세고,
                # 재부팅 seq가 missing에 닿으면 늦게 온 것으로 본다. 접속 0.3 s 안에 끊겨야 생긴다.
                # 잦아지면 재부팅 표시(예: ts_us 감소)로 구분
                return
            self.missing.clear()  # 재부팅: seq가 0부터 다시
        elif last is not None and seq > last + 1:
            self.lost += seq - last - 1
            self.missing = {s for s in self.missing if s > seq - REORDER}
            self.missing.update(range(max(last + 1, seq - REORDER), seq))
        self.last = seq


class Detector:
    """진폭 변동계수 기반 움직임 점수 + RX별 calibration (PC-06, PC-07)."""

    def __init__(self, window=50, k=3.0, calib_s=5.0):
        self.window = window
        self.k = k
        self.calib_s = calib_s
        self.amps = deque(maxlen=window)
        self.calib_scores = []
        self.t0 = None
        self.threshold = None

    def score(self):
        if len(self.amps) < self.window:
            return None
        # statistics.pstdev는 패킷당 ~5 ms라 RX 3대 × 100 Hz를 못 따라간다. 합으로 직접 계산
        n = self.window
        cvs = []
        # 쌍 0, 1(서브캐리어 0, +1)은 first_word_invalid로 깨질 수 있어 뺀다 (PIPELINE.md §2.3)
        for col in list(zip(*self.amps))[2:]:
            m = sum(col) / n
            # shortcut: 평균 진폭 < 1인 서브캐리어를 널로 본다. PC-18 고정 마스크로 교체 예정
            if m >= 1.0:
                var = max(0.0, sum(x * x for x in col) / n - m * m)
                cvs.append(math.sqrt(var) / m)
        return sum(cvs) / len(cvs) if cvs else 0.0

    def update(self, t, amps):
        """진폭 벡터 하나를 넣고 (score, motion) 반환. calibration 중이면 motion=None."""
        self.amps.append(amps)
        s = self.score()
        if s is None:
            return None, None
        if self.threshold is None:
            if self.t0 is None:
                self.t0 = t
            self.calib_scores.append(s)
            if t - self.t0 >= self.calib_s and len(self.calib_scores) >= 2 * self.window:
                mu = statistics.fmean(self.calib_scores)
                self.threshold = mu + self.k * statistics.pstdev(self.calib_scores)
            return s, None
        return s, s > self.threshold


def make_line(rx, seq, vals, ts=0, rssi=-40, ch=6):
    return f"CSI,{rx},{seq},{ts},{rssi},{ch},{len(vals)}," + " ".join(map(str, vals))


def run(args):
    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    sock.setsockopt(socket.SOL_SOCKET, socket.SO_RCVBUF, 1 << 20)
    sock.bind((args.host, args.port))
    sock.settimeout(1.0)
    out = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    unity = (args.unity_host, args.unity_port)
    log = open(args.log, "a", buffering=1, newline="") if args.log else None  # 줄 단위 (PC-05)

    loss, det = {}, {}
    bad = 0
    last_print = time.time()
    print(f"listening udp {args.host}:{args.port} -> unity {unity}", flush=True)
    try:
        while True:
            try:
                data, _ = sock.recvfrom(4096)
            except socket.timeout:
                data = None
            now = time.time()  # PC-03
            if data:
                f = parse_line(data.decode("ascii", "replace"))
                if f is None:
                    bad += 1
                else:
                    rx = f["rx"]
                    loss.setdefault(rx, LossCounter()).update(f["seq"])
                    amps = amplitudes(f["vals"])
                    if log:
                        log.write(f"{now:.6f},{rx},{f['seq']},{f['rssi']},"
                                  + ",".join(f"{a:.2f}" for a in amps) + "\n")
                    d = det.setdefault(rx, Detector(args.window, args.k, args.calib))
                    score, motion = d.update(now, amps)
                    if motion is not None:  # PC-12
                        msg = {"rx": rx, "t": round(now, 3), "score": round(score, 5), "motion": motion}
                        out.sendto(json.dumps(msg).encode(), unity)
            if now - last_print >= 1.0:
                rows = [f"rx{rx} pkts={c.pkts} lost={c.lost}"
                        + (" calib" if det[rx].threshold is None else f" thr={det[rx].threshold:.4f}")
                        for rx, c in sorted(loss.items())]
                print(" | ".join(rows) or "waiting...", f"bad={bad}", flush=True)
                last_print = now
    except KeyboardInterrupt:
        pass
    finally:
        if log:
            log.close()


def selftest():
    import random
    rnd = random.Random(0)
    base = [rnd.randint(-30, 30) for _ in range(CSI_LEN)]

    # TEST-01 파서
    f = parse_line(make_line(1, 7, base))
    assert f and f["rx"] == 1 and f["seq"] == 7 and f["vals"] == base
    assert parse_line(make_line(1, 7, base[:-2])) is None                       # len 128 아님
    assert parse_line(make_line(1, 7, base).replace(",128,", ",126,")) is None  # len 불일치
    assert parse_line("CSX" + make_line(1, 7, base)[3:]) is None
    assert parse_line("CSI,1,2,3") is None
    assert parse_line(make_line(1, 7, base[:-1] + [200])) is None               # int8 범위 밖
    assert len(amplitudes(base)) == 64 and amplitudes([3, 4] * 64)[0] == 5.0

    # TEST-02 감지기: 정지(작은 노이즈)로 calibration -> 정지 오탐 없음, 큰 변화는 감지
    def frame(noise):
        return amplitudes([max(-128, min(127, v + rnd.randint(-noise, noise))) for v in base])

    d = Detector(window=50, k=3.0, calib_s=1.0)
    t = 0.0
    while d.threshold is None:
        d.update(t, frame(1))
        t += 0.01
    still = [d.update(t + i * 0.01, frame(1))[1] for i in range(300)]
    t += 3.0
    moving = [d.update(t + i * 0.01, frame(15))[1] for i in range(300)]
    fp = sum(still) / len(still)
    hit = sum(moving[50:]) / len(moving[50:])
    assert fp < 0.05, f"false positive {fp:.2%}"
    assert hit > 0.9, f"detection {hit:.2%}"

    lc = LossCounter()
    for s in (0, 1, 2, 5, 6):
        lc.update(s)
    assert (lc.pkts, lc.lost) == (5, 2)
    d = Detector(window=2)
    d.amps.extend([[0.0, 99.0] + [10.0] * 62, [50.0, 1.0] + [10.0] * 62])
    assert d.score() == 0.0  # 깨질 수 있는 쌍 0, 1은 점수에 안 들어감
    print(f"selftest ok (still fp={fp:.1%}, motion hit={hit:.1%})")


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("--host", default="0.0.0.0")
    p.add_argument("--port", type=int, default=5005)
    p.add_argument("--unity-host", default="127.0.0.1")
    p.add_argument("--unity-port", type=int, default=6000)
    p.add_argument("--window", type=int, default=50, help="점수 창 크기(패킷 수)")
    p.add_argument("--k", type=float, default=3.0, help="기준값 = 평균 + k*표준편차")
    p.add_argument("--calib", type=float, default=5.0, help="calibration 시간(초)")
    p.add_argument("--log", help="CSV 저장 경로")
    p.add_argument("--selftest", action="store_true", help="하드웨어 없이 파서·감지기 검증")
    args = p.parse_args(argv)
    if args.selftest:
        selftest()
        return 0
    run(args)
    return 0


if __name__ == "__main__":
    sys.exit(main())
